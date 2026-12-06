from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Optional
from urllib.parse import quote
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.config import settings
from app.db.database import SessionLocal, get_db
from app.models.db_models import Document, DocumentChunk, User
from app.schemas.document import (
    AbortUploadRequest,
    AuthorizeUploadRequest,
    AuthorizeUploadResponse,
    CompleteUploadRequest,
    DownloadUrlResponse,
    RenameDocumentRequest,
    UploadResponse,
)
from app.services.document_processor import get_document_processor
from app.services.storage_service import storage_service
from app.utils.file_utils import (
    detect_media_type,
    get_user_upload_dir,
    is_allowed_file,
    is_image_file,
    is_pdf_file,
    max_size_for_filename,
    resolve_user_upload_path,
    sanitize_filename,
    validate_and_normalize_image_bytes,
    validate_pdf_bytes,
)
from app.utils.rate_limit import upload_auth_limiter

logger = logging.getLogger(__name__)
router = APIRouter()

_CANONICAL_MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

_EXT_FROM_MIME = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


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


def _serialize_doc_info(d: Document, file_available: bool = True) -> dict:
    doc_type = d.document_type or ("image" if is_image_file(d.filename) else "pdf")
    return {
        "document_id": d.id,
        "filename": d.filename,
        "document_type": doc_type,
        "content_type": d.content_type,
        "size": d.file_size,
        "total_pages": d.total_pages,
        "upload_date": d.created_at.strftime("%b %d, %Y") if d.created_at else "Recent",
        "status": d.status if file_available else "Missing File",
        "extraction_status": d.extraction_status or "completed",
        "indexing_status": d.indexing_status or "completed",
        "processing_error": d.processing_error,
        "storage_bucket": d.storage_bucket,
    }


def _unique_filename_for_user(db: Session, user_id: str, desired_name: str, exclude_doc_id: Optional[str] = None) -> str:
    stem = Path(desired_name).stem
    suffix = Path(desired_name).suffix
    candidate = desired_name
    counter = 2
    while True:
        q = db.query(Document).filter(Document.user_id == user_id, Document.filename == candidate)
        if exclude_doc_id:
            q = q.filter(Document.id != exclude_doc_id)
        if not q.first():
            return candidate
        candidate = f"{stem} ({counter}){suffix}"
        counter += 1


def _build_content_disposition(filename: str, download: bool = False) -> str:
    ascii_name = filename.encode("ascii", "ignore").decode("ascii").replace('"', "_") or "document"
    utf8_name = quote(filename, safe="")
    disp_type = "attachment" if download else "inline"
    return f'{disp_type}; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}'


def _process_and_index_document_task(doc_id: str, raw_bytes: Optional[bytes] = None) -> None:
    """Background extraction, OCR/vision analysis, and persistent pgvector indexing."""
    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            return
        owner = db.query(User).filter(User.id == doc.user_id).first()
        if not owner:
            return

        doc.status = "Processing"
        doc.extraction_status = "extracting"
        doc.indexing_status = "indexing"
        doc.processing_error = None
        db.add(doc)
        db.commit()

        payload = raw_bytes
        if payload is None:
            if doc.object_key and storage_service.is_configured():
                payload = storage_service.get_object_bytes(doc.object_key)
            elif doc.storage_path and Path(doc.storage_path).exists():
                payload = Path(doc.storage_path).read_bytes()
            else:
                raise FileNotFoundError("Document file missing in storage.")

        processor = get_document_processor()
        _, total_pages, _ = processor.index_document_bytes(
            raw_bytes=payload,
            filename=doc.filename,
            user_id=doc.user_id,
            firebase_uid=owner.firebase_uid,
            document_id=doc.id,
            document_type=doc.document_type or ("image" if is_image_file(doc.filename) else "pdf"),
            content_type=doc.content_type or "application/octet-stream",
            db=db,
        )

        doc.total_pages = total_pages
        doc.status = "Ready"
        doc.extraction_status = "completed"
        doc.indexing_status = "completed"
        doc.processing_error = None
        doc.updated_at = datetime.now(timezone.utc)
        db.add(doc)
        db.commit()
    except Exception as exc:
        logger.exception("Document background indexing failed for doc_id=%s", doc_id)
        db.rollback()
        try:
            doc = db.query(Document).filter(Document.id == doc_id).first()
            if doc:
                doc.status = "Failed"
                doc.extraction_status = "failed"
                doc.indexing_status = "failed"
                doc.processing_error = str(exc)[:500]
                doc.updated_at = datetime.now(timezone.utc)
                db.add(doc)
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()


def _cleanup_doc_storage(doc: Document, firebase_uid: str) -> None:
    if doc.object_key and storage_service.is_configured():
        storage_service.delete_object(doc.object_key)
        derived_prefix = f"users/{firebase_uid}/derived/{doc.id}/"
        storage_service.delete_prefix(derived_prefix)
    elif doc.storage_path:
        p = Path(doc.storage_path)
        if p.exists() and p.is_file():
            try:
                p.unlink()
            except Exception:
                pass


@router.post("/upload/authorize", response_model=AuthorizeUploadResponse)
def authorize_direct_upload(
    payload: AuthorizeUploadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Authorize a direct-to-Neon Object Storage presigned PUT upload for the authenticated user."""
    upload_auth_limiter.check_and_record(current_user.id)

    if not storage_service.is_configured():
        raise HTTPException(
            status_code=503,
            detail="Neon Object Storage is not configured on the backend.",
        )

    safe_filename = sanitize_filename(payload.filename)
    if not safe_filename or not is_allowed_file(safe_filename):
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Allowed formats: PDF, JPG, JPEG, PNG, WEBP.",
        )

    max_bytes = max_size_for_filename(safe_filename)
    if payload.file_size > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=400,
            detail=f"File size exceeds the {limit_mb} MB limit for this file type.",
        )

    ext = Path(safe_filename).suffix.lower()
    canonical_mime = _CANONICAL_MIME_BY_EXT.get(ext, payload.content_type or "application/octet-stream")
    doc_type = "pdf" if is_pdf_file(safe_filename) else "image"

    doc_id = str(uuid.uuid4())
    object_key = storage_service.build_object_key(
        firebase_uid=current_user.firebase_uid,
        doc_id=doc_id,
        document_type=doc_type,
        extension=ext.lstrip("."),
    )

    unique_name = _unique_filename_for_user(db, current_user.id, safe_filename)
    now = datetime.now(timezone.utc)
    pending_doc = Document(
        id=doc_id,
        user_id=current_user.id,
        filename=unique_name,
        storage_path=object_key,
        object_key=object_key,
        storage_bucket=storage_service.bucket,
        file_size=payload.file_size,
        content_type=canonical_mime,
        total_pages=1 if doc_type == "image" else None,
        document_type=doc_type,
        status="Uploading",
        extraction_status="pending",
        indexing_status="pending",
        processing_error=None,
        created_at=now,
        updated_at=now,
    )
    db.add(pending_doc)
    db.commit()

    upload_url = storage_service.generate_presigned_upload(
        object_key=object_key,
        content_type=canonical_mime,
    )
    return AuthorizeUploadResponse(
        document_id=doc_id,
        filename=unique_name,
        object_key=object_key,
        storage_bucket=storage_service.bucket,
        content_type=canonical_mime,
        document_type=doc_type,
        upload_url=upload_url,
        expires_in=settings.PRESIGNED_URL_TTL_SECONDS,
    )


@router.post("/upload/complete", response_model=UploadResponse)
def complete_direct_upload(
    payload: CompleteUploadRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verify uploaded object in Neon S3 (size, magic bytes, PDF readability, EXIF orientation) and start indexing."""
    doc = (
        db.query(Document)
        .filter(Document.id == payload.document_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc or not doc.object_key:
        raise HTTPException(status_code=404, detail="Upload authorization record not found.")

    head = storage_service.head_object(doc.object_key)
    if not head:
        storage_service.delete_object(doc.object_key)
        db.delete(doc)
        db.commit()
        raise HTTPException(status_code=400, detail="Uploaded file was not found in cloud storage.")

    actual_size = int(head.get("ContentLength", 0) or 0)
    max_bytes = max_size_for_filename(doc.filename)
    if actual_size <= 0 or actual_size > max_bytes:
        storage_service.delete_object(doc.object_key)
        db.delete(doc)
        db.commit()
        raise HTTPException(
            status_code=400,
            detail=f"Uploaded file size ({actual_size} bytes) is invalid or exceeds allowed limits.",
        )

    raw_bytes = storage_service.get_object_bytes(doc.object_key)
    try:
        if doc.document_type == "pdf":
            page_count, valid_mime = validate_pdf_bytes(raw_bytes)
            final_bytes = raw_bytes
            doc.total_pages = page_count
            doc.content_type = valid_mime
            doc.file_size = len(final_bytes)
        else:
            final_bytes, valid_mime, _ext, reencoded = validate_and_normalize_image_bytes(raw_bytes)
            if reencoded:
                storage_service.put_object_bytes(doc.object_key, final_bytes, valid_mime)
            doc.total_pages = 1
            doc.content_type = valid_mime
            doc.file_size = len(final_bytes)
    except ValueError as val_err:
        storage_service.delete_object(doc.object_key)
        db.delete(doc)
        db.commit()
        raise HTTPException(status_code=400, detail=str(val_err))

    doc.status = "Processing"
    doc.extraction_status = "extracting"
    doc.indexing_status = "indexing"
    doc.processing_error = None
    doc.updated_at = datetime.now(timezone.utc)
    db.add(doc)
    db.commit()

    background_tasks.add_task(_process_and_index_document_task, doc.id, final_bytes)

    return UploadResponse(
        message="File verified in cloud storage. AI extraction and indexing started.",
        document_id=doc.id,
        filename=doc.filename,
        document_type=doc.document_type,
        status=doc.status,
        total_pages=doc.total_pages,
    )


@router.post("/upload/abort")
def abort_direct_upload(
    payload: AbortUploadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Clean up an aborted or incomplete upload from Neon Object Storage and Postgres."""
    doc = (
        db.query(Document)
        .filter(Document.id == payload.document_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        return {"message": "Already cleaned up"}

    if doc.status not in ("Uploading", "Failed"):
        raise HTTPException(status_code=409, detail="Cannot abort a completed document via upload abort.")

    _cleanup_doc_storage(doc, current_user.firebase_uid)
    db.delete(doc)
    db.commit()
    return {"message": "Incomplete upload cleaned up successfully"}


@router.post("/upload", response_model=UploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Direct multipart upload fallback: validates content, persists to Neon S3 + Postgres, and indexes."""
    upload_auth_limiter.check_and_record(current_user.id)

    raw_name = file.filename or ""
    safe_filename = sanitize_filename(raw_name)
    ctype = (file.content_type or "").split(";")[0].strip().lower()
    if safe_filename and not Path(safe_filename).suffix and ctype in _EXT_FROM_MIME:
        safe_filename = f"{safe_filename}{_EXT_FROM_MIME[ctype]}"
    elif not safe_filename and ctype in _EXT_FROM_MIME:
        safe_filename = f"upload_{uuid.uuid4().hex[:8]}{_EXT_FROM_MIME[ctype]}"

    if not safe_filename or not is_allowed_file(safe_filename):
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Allowed formats: PDF, JPG, JPEG, PNG, WEBP.",
        )

    raw_bytes = await file.read()
    doc_type = "pdf" if is_pdf_file(safe_filename) else "image"

    try:
        if doc_type == "pdf":
            total_pages, valid_mime = validate_pdf_bytes(raw_bytes)
            final_bytes = raw_bytes
            ext = "pdf"
        else:
            final_bytes, valid_mime, ext, _ = validate_and_normalize_image_bytes(raw_bytes)
            total_pages = 1
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))

    doc_id = str(uuid.uuid4())
    unique_name = _unique_filename_for_user(db, current_user.id, safe_filename)
    object_key: Optional[str] = None
    storage_bucket: Optional[str] = None
    storage_path_str: str

    if storage_service.is_configured():
        object_key = storage_service.build_object_key(
            firebase_uid=current_user.firebase_uid,
            doc_id=doc_id,
            document_type=doc_type,
            extension=ext,
        )
        storage_bucket = storage_service.bucket
        storage_service.put_object_bytes(object_key, final_bytes, valid_mime)
        storage_path_str = object_key
    else:
        local_path = resolve_user_upload_path(current_user.firebase_uid, f"{doc_id}_{unique_name}")
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(final_bytes)
        storage_path_str = str(local_path)

    now = datetime.now(timezone.utc)
    doc = Document(
        id=doc_id,
        user_id=current_user.id,
        filename=unique_name,
        storage_path=storage_path_str,
        object_key=object_key,
        storage_bucket=storage_bucket,
        file_size=len(final_bytes),
        content_type=valid_mime,
        total_pages=total_pages,
        document_type=doc_type,
        status="Processing",
        extraction_status="extracting",
        indexing_status="indexing",
        processing_error=None,
        created_at=now,
        updated_at=now,
    )
    db.add(doc)
    db.commit()

    try:
        processor = get_document_processor()
        _, total_pages, _ = processor.index_document_bytes(
            raw_bytes=final_bytes,
            filename=unique_name,
            user_id=current_user.id,
            firebase_uid=current_user.firebase_uid,
            document_id=doc_id,
            document_type=doc_type,
            content_type=valid_mime,
            db=db,
        )
        doc.total_pages = total_pages
        doc.status = "Ready"
        doc.extraction_status = "completed"
        doc.indexing_status = "completed"
        doc.processing_error = None
        doc.updated_at = datetime.now(timezone.utc)
        db.add(doc)
        db.commit()
    except Exception as exc:
        doc.status = "Failed"
        doc.extraction_status = "failed"
        doc.indexing_status = "failed"
        doc.processing_error = str(exc)[:500]
        db.add(doc)
        db.commit()
        raise HTTPException(status_code=500, detail=f"Error processing document: {exc}")

    return UploadResponse(
        message="Document uploaded and processed successfully",
        document_id=doc.id,
        filename=doc.filename,
        document_type=doc.document_type,
        status=doc.status,
        total_pages=doc.total_pages,
    )


@router.get("/list")
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List only the authenticated user's uploaded documents."""
    user_docs = (
        db.query(Document)
        .filter(Document.user_id == current_user.id, Document.status != "Uploading")
        .order_by(Document.created_at.desc())
        .all()
    )

    docs = []
    for d in user_docs:
        if d.object_key:
            file_exists = True
        else:
            file_exists = bool(d.storage_path and Path(d.storage_path).exists())
        docs.append(_serialize_doc_info(d, file_available=file_exists))
    return {"documents": docs}


@router.delete("/all")
def delete_all_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete all authenticated user's cloud objects, local files, vector chunks, and DB records."""
    try:
        user_docs = db.query(Document).filter(Document.user_id == current_user.id).all()
        doc_ids = [d.id for d in user_docs]

        for d in user_docs:
            _cleanup_doc_storage(d, current_user.firebase_uid)

        user_dir = get_user_upload_dir(current_user.firebase_uid)
        if user_dir.exists():
            for f in user_dir.iterdir():
                if f.is_file():
                    try:
                        f.unlink()
                    except Exception:
                        pass

        processor = get_document_processor()
        processor.delete_user_vectors(current_user.id, document_ids=doc_ids, db=db)

        db.query(Document).filter(Document.user_id == current_user.id).delete()
        db.commit()
        return {"message": "All user documents deleted and index cleared successfully"}
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to delete all documents: {exc}")


@router.get("/file/{file_ref}/url", response_model=DownloadUrlResponse)
def get_presigned_download_url(
    file_ref: str,
    download: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a short-lived authorized SigV4 presigned GET URL strictly for the file owner."""
    doc = _find_owned_document(db, current_user.id, file_ref)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not doc.object_key or not storage_service.is_configured():
        raise HTTPException(status_code=404, detail="Cloud storage object not available for this document.")

    url = storage_service.generate_presigned_download(
        object_key=doc.object_key,
        filename=doc.filename,
        content_type=doc.content_type,
        download=download,
    )
    return DownloadUrlResponse(
        url=url,
        filename=doc.filename,
        content_type=doc.content_type,
        expires_in=settings.PRESIGNED_URL_TTL_SECONDS,
    )


@router.get("/file/{file_ref}")
def get_document_file(
    file_ref: str,
    download: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stream a private uploaded document strictly owned by the authenticated user."""
    doc = _find_owned_document(db, current_user.id, file_ref)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    disp = _build_content_disposition(doc.filename, download=download)
    if doc.object_key and storage_service.is_configured():
        head = storage_service.head_object(doc.object_key)
        if not head:
            raise HTTPException(status_code=404, detail="Document file not found in cloud storage")
        data = storage_service.get_object_bytes(doc.object_key)
        media_type = doc.content_type or detect_media_type(Path(doc.filename), doc.filename)
        return Response(
            content=data,
            media_type=media_type,
            headers={
                "Content-Disposition": disp,
                "Cache-Control": "private, max-age=300",
                "Content-Length": str(len(data)),
            },
        )

    user_dir = get_user_upload_dir(current_user.firebase_uid).resolve()
    file_path = Path(doc.storage_path).resolve()
    if user_dir not in file_path.parents or not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found")

    media_type = doc.content_type or detect_media_type(file_path, doc.filename)
    return FileResponse(
        path=file_path,
        media_type=media_type,
        headers={
            "Content-Disposition": disp,
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, max-age=300",
        },
    )


@router.patch("/file/{file_ref}")
def rename_document(
    file_ref: str,
    payload: RenameDocumentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rename an owned document cleanly while preserving its extension and updating vector chunk metadata."""
    doc = _find_owned_document(db, current_user.id, file_ref)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    new_name = sanitize_filename(payload.filename)
    if not new_name:
        raise HTTPException(status_code=400, detail="Document name cannot be empty")

    orig_ext = Path(doc.filename).suffix.lower()
    if orig_ext and Path(new_name).suffix.lower() != orig_ext:
        new_name = f"{Path(new_name).stem}{orig_ext}"

    duplicate = (
        db.query(Document)
        .filter(Document.user_id == current_user.id, Document.filename == new_name, Document.id != doc.id)
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=409, detail=f'A document named "{new_name}" already exists.')

    doc.filename = new_name
    doc.updated_at = datetime.now(timezone.utc)
    db.add(doc)
    db.query(DocumentChunk).filter(
        DocumentChunk.user_id == current_user.id,
        DocumentChunk.document_id == doc.id,
    ).update({"filename": new_name})
    db.commit()
    db.refresh(doc)
    return _serialize_doc_info(doc)


@router.delete("/file/{file_ref}")
def delete_document_file(
    file_ref: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a single owned document from Neon S3, Postgres, and vector indexes."""
    doc = _find_owned_document(db, current_user.id, file_ref)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        _cleanup_doc_storage(doc, current_user.firebase_uid)
        processor = get_document_processor()
        processor.delete_document_vectors(
            user_id=current_user.id,
            document_id=doc.id,
            filename=doc.filename,
            db=db,
        )
        filename = doc.filename
        db.delete(doc)
        db.commit()
        return {"message": f"Document {filename} deleted successfully"}
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to delete file: {exc}")


@router.get("/{document_id}")
def get_document_status(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get processing, extraction, and indexing status for a single owned document."""
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return _serialize_doc_info(doc)
