from datetime import datetime
import shutil
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse

from app.core.config import settings
from app.schemas.document import UploadResponse
from app.services.document_processor import get_document_processor
from app.utils.file_utils import is_allowed_file, resolve_upload_path, sanitize_filename

router = APIRouter()


@router.post("/upload", response_model=UploadResponse)
async def upload_document(file: UploadFile = File(...)):
    """Upload and process a document."""
    safe_filename = sanitize_filename(file.filename or "")
    if not safe_filename or not is_allowed_file(safe_filename):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: {', '.join(sorted(settings.ALLOWED_EXTENSIONS))}",
        )

    upload_path = None
    try:
        upload_path = resolve_upload_path(safe_filename)
        upload_path.parent.mkdir(exist_ok=True, parents=True)

        with open(upload_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        processor = get_document_processor()
        document_id = processor.process_document(upload_path, safe_filename)

        return UploadResponse(
            message="Document uploaded and processed successfully",
            document_id=document_id,
            filename=safe_filename,
        )
    except Exception as e:
        if upload_path and upload_path.exists():
            try:
                upload_path.unlink()
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=f"Error processing document: {str(e)}")


@router.get("/file/{filename}")
async def get_document_file(filename: str):
    """Serve uploaded document file for inline browser viewing."""
    file_path = resolve_upload_path(filename)
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found")

    media_type = "application/pdf" if file_path.name.lower().endswith(".pdf") else "application/octet-stream"
    return FileResponse(
        path=file_path,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="{file_path.name}"',
            "Accept-Ranges": "bytes",
            "Access-Control-Allow-Origin": "*",
            "Cache-Control": "public, max-age=3600",
        },
    )


@router.get("/list")
async def list_documents():
    """List all processed documents in uploads with persisted ChromaDB metadata."""
    try:
        uploads_dir = settings.UPLOAD_DIR
        docs = []

        meta_by_filename = {}
        try:
            processor = get_document_processor()
            collection_data = processor.collection.get(include=["metadatas"])
            for meta in (collection_data.get("metadatas") or []):
                if not meta:
                    continue
                fname = meta.get("filename")
                doc_id = meta.get("document_id")
                if not fname or not doc_id:
                    continue
                existing = meta_by_filename.get(fname)
                if not existing or (meta.get("upload_date", "") > existing.get("upload_date", "")):
                    meta_by_filename[fname] = {
                        "document_id": doc_id,
                        "total_pages": meta.get("total_pages"),
                        "upload_date": meta.get("upload_date", ""),
                    }
        except Exception as e:
            print(f"ChromaDB metadata lookup warning: {e}")

        if uploads_dir.exists():
            for f in sorted(uploads_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                if f.is_file() and is_allowed_file(f.name):
                    stat = f.stat()
                    indexed = meta_by_filename.get(f.name, {})
                    docs.append({
                        "document_id": indexed.get("document_id"),
                        "filename": f.name,
                        "size": stat.st_size,
                        "total_pages": indexed.get("total_pages"),
                        "upload_date": datetime.fromtimestamp(stat.st_mtime).strftime("%b %d, %Y"),
                        "status": "Ready" if indexed.get("document_id") else "Unindexed",
                    })
        return {"documents": docs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error listing documents: {str(e)}")


@router.delete("/all")
async def delete_all_documents():
    """Delete all uploaded documents and reset ChromaDB collection."""
    try:
        uploads_dir = settings.UPLOAD_DIR
        if uploads_dir.exists():
            for f in uploads_dir.iterdir():
                if f.is_file() and f.name != ".gitkeep":
                    try:
                        f.unlink()
                    except Exception:
                        pass

        processor = get_document_processor()
        try:
            processor.client.delete_collection(name="documents")
            processor.collection = processor.client.get_or_create_collection(name="documents")
        except Exception as e:
            print(f"ChromaDB collection reset error: {e}")

        processor._document_pages = {}
        return {"message": "All documents deleted and index cleared successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete all documents: {str(e)}")


@router.delete("/file/{filename}")
async def delete_document_file(filename: str):
    """Delete a single document and remove its embeddings from ChromaDB."""
    safe_name = sanitize_filename(filename)
    file_path = resolve_upload_path(safe_name)
    if file_path.exists() and file_path.is_file():
        try:
            file_path.unlink()

            processor = get_document_processor()
            try:
                processor.collection.delete(where={"filename": safe_name})
            except Exception as e:
                print(f"ChromaDB delete error: {e}")

            return {"message": f"Document {safe_name} deleted successfully"}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to delete file: {str(e)}")
    raise HTTPException(status_code=404, detail="File not found")
