from datetime import datetime, timezone
import shutil
import uuid
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.config import settings
from app.db.database import get_db
from app.models.db_models import Document, User
from app.schemas.document import UploadResponse
from app.services.document_processor import get_document_processor
from app.utils.file_utils import (
    detect_media_type,
    get_user_upload_dir,
    is_allowed_file,
    resolve_user_upload_path,
    sanitize_filename,
)

router = APIRouter()


def _find_owned_document(db: Session, user_id: str, file_ref: str) -> Document | None:
    """Resolve a document by ID or filename strictly within user_id ownership."""
    doc = (
        db.query(Document)
        .filter(Document.user_id == user_id, Document.id == file_ref)
        .first()
    )
    if doc:
        return doc

    safe_name = sanitize_filename(file_ref)
    return (
        db.query(Document)
        .filter(Document.user_id == user_id, Document.filename == safe_name)
        .first()
    )


_MIME_EXT_MAP = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
    "image/svg+xml": ".svg",
    "image/tiff": ".tiff",
    "image/heic": ".heic",
    "image/heif": ".heif",
    "image/avif": ".avif",
}


def _normalize_upload_filename(raw_name: str, content_type: str | None) -> str:
    safe_filename = sanitize_filename(raw_name or "")
    ctype = (content_type or "").split(";")[0].strip().lower()
    if safe_filename and not Path(safe_filename).suffix and ctype.startswith("image/"):
        ext = _MIME_EXT_MAP.get(ctype, ".png")
        safe_filename = f"{safe_filename}{ext}"
    elif not safe_filename and ctype.startswith("image/"):
        ext = _MIME_EXT_MAP.get(ctype, ".png")
        safe_filename = f"uploaded_image_{uuid.uuid4().hex[:8]}{ext}"
    return safe_filename


@router.post("/upload", response_model=UploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload, index in ChromaDB, and save metadata in PostgreSQL for the authenticated user."""
    safe_filename = _normalize_upload_filename(file.filename or "", file.content_type)
    if not safe_filename or not is_allowed_file(safe_filename):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: {', '.join(sorted(settings.ALLOWED_EXTENSIONS))}",
        )

    upload_path = None
    try:
        upload_path = resolve_user_upload_path(current_user.firebase_uid, safe_filename)
        upload_path.parent.mkdir(exist_ok=True, parents=True)

        with open(upload_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        file_size = upload_path.stat().st_size
        processor = get_document_processor()

        existing_doc = (
            db.query(Document)
            .filter(Document.user_id == current_user.id, Document.filename == safe_filename)
            .first()
        )
        if existing_doc:
            processor.delete_document_vectors(
                user_id=current_user.id,
                document_id=existing_doc.id,
                filename=existing_doc.filename,
            )
            doc_id = existing_doc.id
        else:
            doc_id = str(uuid.uuid4())

        document_id, total_pages = processor.process_document(
            file_path=upload_path,
            filename=safe_filename,
            user_id=current_user.id,
            firebase_uid=current_user.firebase_uid,
            document_id=doc_id,
        )

        now = datetime.now(timezone.utc)
        if existing_doc:
            existing_doc.storage_path = str(upload_path)
            existing_doc.file_size = file_size
            existing_doc.content_type = file.content_type
            existing_doc.total_pages = total_pages
            existing_doc.status = "Ready"
            existing_doc.created_at = now
        else:
            db.add(
                Document(
                    id=document_id,
                    user_id=current_user.id,
                    filename=safe_filename,
                    storage_path=str(upload_path),
                    file_size=file_size,
                    content_type=file.content_type,
                    total_pages=total_pages,
                    status="Ready",
                    created_at=now,
                )
            )
        db.commit()

        return UploadResponse(
            message="Document uploaded and processed successfully",
            document_id=document_id,
            filename=safe_filename,
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        if upload_path and upload_path.exists():
            try:
                upload_path.unlink()
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=f"Error processing document: {str(e)}")


@router.get("/file/{file_ref}")
async def get_document_file(
    file_ref: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Serve an uploaded document file strictly owned by the authenticated user."""
    doc = _find_owned_document(db, current_user.id, file_ref)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    user_dir = get_user_upload_dir(current_user.firebase_uid).resolve()
    file_path = Path(doc.storage_path).resolve()
    if user_dir not in file_path.parents or not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found")

    media_type = detect_media_type(file_path, file_path.name)
    ascii_name = file_path.name.encode("ascii", "ignore").decode("ascii").replace('"', "_") or "document"
    utf8_name = quote(file_path.name, safe="")
    return FileResponse(
        path=file_path,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}',
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, max-age=300",
        },
    )


@router.get("/list")
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List only the authenticated user's uploaded documents."""
    try:
        user_docs = (
            db.query(Document)
            .filter(Document.user_id == current_user.id)
            .order_by(Document.created_at.desc())
            .all()
        )

        docs = []
        for d in user_docs:
            file_exists = Path(d.storage_path).exists()
            docs.append({
                "document_id": d.id,
                "filename": d.filename,
                "size": d.file_size,
                "total_pages": d.total_pages,
                "upload_date": d.created_at.strftime("%b %d, %Y") if d.created_at else "Recent",
                "status": d.status if file_exists else "Missing File",
            })
        return {"documents": docs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error listing documents: {str(e)}")


@router.delete("/all")
async def delete_all_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete only the authenticated user's uploaded documents and ChromaDB vectors."""
    try:
        user_docs = db.query(Document).filter(Document.user_id == current_user.id).all()
        doc_ids = [d.id for d in user_docs]

        for d in user_docs:
            p = Path(d.storage_path)
            if p.exists() and p.is_file():
                try:
                    p.unlink()
                except Exception:
                    pass

        user_dir = get_user_upload_dir(current_user.firebase_uid)
        if user_dir.exists():
            for f in user_dir.iterdir():
                if f.is_file():
                    try:
                        f.unlink()
                    except Exception:
                        pass

        processor = get_document_processor()
        processor.delete_user_vectors(current_user.id, document_ids=doc_ids)

        db.query(Document).filter(Document.user_id == current_user.id).delete()
        db.commit()

        return {"message": "All user documents deleted and index cleared successfully"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to delete all documents: {str(e)}")


@router.delete("/file/{file_ref}")
async def delete_document_file(
    file_ref: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a single owned document and remove its embeddings from ChromaDB."""
    doc = _find_owned_document(db, current_user.id, file_ref)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        file_path = Path(doc.storage_path)
        if file_path.exists() and file_path.is_file():
            file_path.unlink()

        processor = get_document_processor()
        processor.delete_document_vectors(
            user_id=current_user.id,
            document_id=doc.id,
            filename=doc.filename,
        )

        filename = doc.filename
        db.delete(doc)
        db.commit()

        return {"message": f"Document {filename} deleted successfully"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to delete file: {str(e)}")
