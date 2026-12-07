from datetime import datetime
import logging
import os
from pathlib import Path
import tempfile
from typing import Any, Dict, Optional
from urllib.parse import quote
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import settings
from app.repositories.firestore_repo import VectorIndexMissingError, firestore_repo
from app.schemas.document import RenameDocumentRequest, UploadResponse
from app.services.document_processor import get_document_processor
from app.services.storage_service import (
    AppwriteStorageError,
    StorageConnectionError,
    StorageNotFoundError,
    StoragePermissionError,
    StorageQuotaError,
    storage_service,
)
from app.utils.file_utils import (
    canonical_mime_for_extension,
    detect_media_type,
    infer_extension,
    is_allowed_file,
    is_csv_file,
    is_docx_file,
    is_image_file,
    is_pdf_file,
    is_txt_file,
    max_size_for_filename,
    sanitize_filename,
    validate_and_normalize_image_bytes,
    validate_docx_path,
    validate_pdf_path,
    validate_text_path,
)
from app.utils.rate_limit import upload_auth_limiter

logger = logging.getLogger(__name__)
router = APIRouter()


def _format_upload_date(created_at: Any) -> str:
    if isinstance(created_at, datetime):
        return created_at.strftime("%b %d, %Y")
    return "Recent"


def _infer_doc_type(filename: str, explicit_type: Optional[str] = None) -> str:
    if explicit_type:
        return explicit_type
    if is_image_file(filename):
        return "image"
    if is_docx_file(filename):
        return "docx"
    if is_csv_file(filename):
        return "csv"
    if is_txt_file(filename):
        return "txt"
    return "pdf"


def _serialize_doc_info(d: Dict[str, Any]) -> Dict[str, Any]:
    filename = d.get("filename") or "document"
    doc_type = _infer_doc_type(filename, d.get("document_type"))
    pages = d.get("page_count") or d.get("total_pages")
    err_msg = d.get("error_message") or d.get("processing_error")
    status_val = d.get("status") or "ready"

    return {
        "document_id": d.get("id"),
        "filename": filename,
        "original_filename": d.get("original_filename") or filename,
        "document_type": doc_type,
        "content_type": d.get("content_type"),
        "size": d.get("file_size"),
        "total_pages": pages,
        "page_count": pages,
        "upload_date": _format_upload_date(d.get("created_at")),
        "status": status_val,
        "processing_progress": int(d.get("processing_progress", 100 if status_val == "ready" else 0) or 0),
        "extraction_status": d.get("extraction_status") or "completed",
        "indexing_status": d.get("indexing_status") or "completed",
        "processing_error": err_msg,
        "error_message": err_msg,
        "summary": d.get("summary"),
        "category": d.get("category"),
        "storage_provider": d.get("storage_provider") or "appwrite",
        "appwrite_bucket_id": d.get("appwrite_bucket_id"),
    }


def _unique_filename_for_user(uid: str, desired_name: str, exclude_doc_id: Optional[str] = None) -> str:
    stem = Path(desired_name).stem
    suffix = Path(desired_name).suffix
    candidate = desired_name
    counter = 2
    while firestore_repo.find_document_by_filename(uid, candidate, exclude_doc_id=exclude_doc_id):
        candidate = f"{stem} ({counter}){suffix}"
        counter += 1
    return candidate


def _build_content_disposition(filename: str, download: bool = False) -> str:
    ascii_name = filename.encode("ascii", "ignore").decode("ascii").replace('"', "_") or "document"
    utf8_name = quote(filename, safe="")
    disp_type = "attachment" if download else "inline"
    return f'{disp_type}; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}'


def _raise_for_storage_error(exc: AppwriteStorageError) -> None:
    if isinstance(exc, StorageQuotaError):
        raise HTTPException(status_code=507, detail=str(exc))
    if isinstance(exc, StoragePermissionError):
        raise HTTPException(status_code=502, detail=str(exc))
    if isinstance(exc, StorageNotFoundError):
        raise HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, StorageConnectionError):
        raise HTTPException(status_code=503, detail=str(exc))
    raise HTTPException(status_code=502, detail=str(exc))


@router.post("/upload", response_model=UploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Stream upload to a secure temporary file, validate real binary/text content,
    upload privately to Appwrite Storage, store metadata in Cloud Firestore,
    and enqueue idempotent AI extraction + Gemini embedding indexing.
    """
    uid = current_user.firebase_uid
    upload_auth_limiter.check_and_record(uid)

    if not storage_service.is_configured():
        raise HTTPException(
            status_code=503,
            detail="Appwrite Cloud Storage is not configured on the backend.",
        )

    raw_name = file.filename or ""
    safe_filename = sanitize_filename(raw_name)
    ext = infer_extension(safe_filename, file.content_type)
    if safe_filename and not Path(safe_filename).suffix and ext:
        safe_filename = f"{safe_filename}{ext}"
    elif not safe_filename and ext:
        safe_filename = f"upload_{uuid.uuid4().hex[:8]}{ext}"

    if not safe_filename or not is_allowed_file(safe_filename):
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Allowed formats: PDF, DOCX, TXT, CSV, JPG, JPEG, PNG, WEBP.",
        )

    max_bytes = max_size_for_filename(safe_filename)
    doc_type = _infer_doc_type(safe_filename)

    tmp_path: Optional[Path] = None
    try:
        suffix = Path(safe_filename).suffix.lower() or f".{doc_type}"
        fd, tmp_name = tempfile.mkstemp(prefix="aazhi_upload_", suffix=suffix)
        os.close(fd)
        tmp_path = Path(tmp_name)

        total_read = 0
        with tmp_path.open("wb") as out_fh:
            while True:
                chunk = await file.read(1024 * 256)
                if not chunk:
                    break
                total_read += len(chunk)
                if total_read > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB upload limit.",
                    )
                out_fh.write(chunk)

        if total_read <= 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty (0 bytes).")

        try:
            if doc_type == "pdf":
                page_count, valid_mime = validate_pdf_path(tmp_path)
                canonical_ext = "pdf"
                final_size = total_read
            elif doc_type == "docx":
                page_count, valid_mime = validate_docx_path(tmp_path)
                canonical_ext = "docx"
                final_size = total_read
            elif doc_type in ("txt", "csv"):
                page_count, valid_mime = validate_text_path(tmp_path, ext=f".{doc_type}")
                canonical_ext = doc_type
                final_size = total_read
            else:
                raw_img = tmp_path.read_bytes()
                final_bytes, valid_mime, canonical_ext, reencoded = validate_and_normalize_image_bytes(raw_img)
                if reencoded:
                    tmp_path.write_bytes(final_bytes)
                final_size = len(final_bytes)
                page_count = 1
        except ValueError as val_err:
            raise HTTPException(status_code=400, detail=str(val_err))

        doc_id = str(uuid.uuid4())
        unique_name = _unique_filename_for_user(uid, safe_filename)
        appwrite_file_id = storage_service.new_file_id()

        try:
            upload_meta = storage_service.upload_from_path(
                local_path=tmp_path,
                storage_filename=unique_name,
                mime_type=valid_mime or canonical_mime_for_extension(f".{canonical_ext}"),
                file_id=appwrite_file_id,
            )
        except AppwriteStorageError as st_err:
            _raise_for_storage_error(st_err)

        try:
            firestore_repo.create_document(
                uid,
                {
                    "id": doc_id,
                    "filename": unique_name,
                    "original_filename": safe_filename,
                    "storage_provider": "appwrite",
                    "appwrite_file_id": upload_meta["appwrite_file_id"],
                    "appwrite_bucket_id": upload_meta["appwrite_bucket_id"],
                    "storage_path": f"appwrite://{upload_meta['appwrite_bucket_id']}/{upload_meta['appwrite_file_id']}",
                    "content_type": valid_mime,
                    "file_size": final_size,
                    "page_count": page_count,
                    "document_type": doc_type,
                    "status": "queued",
                    "processing_progress": 10,
                    "extraction_status": "pending",
                    "indexing_status": "pending",
                    "error_message": None,
                    "processing_error": None,
                    "summary": None,
                    "category": doc_type,
                    "attempt_count": 0,
                },
            )
        except Exception as fs_exc:
            try:
                storage_service.delete_file(upload_meta["appwrite_file_id"])
            except Exception as cleanup_exc:
                logger.warning("Rollback cleanup failed for appwrite_file_id=%s: %s", upload_meta["appwrite_file_id"], cleanup_exc)
            logger.exception("Failed saving document metadata in Firestore for doc_id=%s", doc_id)
            detail = "Failed to save document metadata in Cloud Firestore."
            if not settings.IS_PRODUCTION:
                detail = f"{detail} ({fs_exc})"
            raise HTTPException(status_code=503, detail=detail)

        get_document_processor().enqueue_document(uid, doc_id)

        return UploadResponse(
            message="File stored privately in Appwrite. AI extraction and indexing started.",
            document_id=doc_id,
            filename=unique_name,
            document_type=doc_type,
            status="queued",
            processing_progress=10,
            total_pages=page_count,
        )
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass


@router.get("/list")
def list_documents(
    limit: int = Query(default=100, ge=1, le=200),
    cursor: Optional[str] = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """List paginated documents strictly owned by the authenticated Firebase user."""
    user_docs = firestore_repo.list_documents(
        current_user.firebase_uid,
        limit=limit,
        start_after_id=cursor,
    )
    return {"documents": [_serialize_doc_info(d) for d in user_docs]}


@router.get("/search")
def search_documents(
    q: str = Query(..., min_length=1, max_length=500),
    document_id: Optional[str] = Query(default=None),
    limit: int = Query(default=8, ge=1, le=25),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Search authenticated user's indexed document chunks via Firestore native vector search."""
    uid = current_user.firebase_uid
    if document_id:
        doc = firestore_repo.get_document(uid, document_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")

    try:
        matches = get_document_processor().search_documents(
            query=q.strip(),
            user_id=uid,
            n_results=limit,
            document_id=document_id,
        )
        return {
            "query": q.strip(),
            "results": [{"text": text, "distance": dist} for text, dist in matches],
        }
    except VectorIndexMissingError as idx_err:
        raise HTTPException(
            status_code=503,
            detail={
                "message": str(idx_err),
                "gcloud_command": idx_err.gcloud_command,
            },
        )


@router.delete("/all")
def delete_all_documents(current_user: AuthenticatedUser = Depends(get_current_user)):
    """Delete all authenticated user's Appwrite files, Firestore vectors, and doc records."""
    uid = current_user.firebase_uid
    try:
        user_docs = firestore_repo.list_documents(uid, limit=200)
        for d in user_docs:
            doc_id = d["id"]
            appwrite_id = d.get("appwrite_file_id")
            if appwrite_id and storage_service.is_configured():
                try:
                    storage_service.delete_file(appwrite_id)
                except AppwriteStorageError as st_err:
                    logger.warning("Bulk cleanup Appwrite warning (%s): %s", appwrite_id, st_err)
            firestore_repo.delete_document_record(uid, doc_id, file_size=int(d.get("file_size") or 0))

        firestore_repo.delete_document_chunks(uid=uid)
        firestore_repo.clear_user_document_references_in_chats(uid=uid)
        firestore_repo.record_activity(
            uid,
            action="documents_cleared",
            resource_type="document",
            details={"deleted_count": len(user_docs)},
        )
        return {"message": "All user documents deleted and Firestore vector index cleared."}
    except Exception as exc:
        logger.exception("Delete all documents failed for uid=%s", uid)
        raise HTTPException(status_code=500, detail="Failed to delete all documents.")


@router.get("/file/{file_ref}")
def get_document_file(
    file_ref: str,
    download: bool = Query(default=False),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Stream a private uploaded document from Appwrite Storage strictly to its verified owner."""
    uid = current_user.firebase_uid
    doc = firestore_repo.find_document_by_ref(uid, file_ref)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    appwrite_file_id = doc.get("appwrite_file_id")
    if not appwrite_file_id or not storage_service.is_configured():
        raise HTTPException(status_code=404, detail="Document file is not available in Appwrite Storage.")

    try:
        if not storage_service.file_exists(appwrite_file_id):
            raise HTTPException(status_code=404, detail="Document file not found in Appwrite Storage.")
        chunks_iter = storage_service.iter_download_chunks(appwrite_file_id)
    except AppwriteStorageError as st_err:
        _raise_for_storage_error(st_err)

    filename = doc["filename"]
    disp = _build_content_disposition(filename, download=download)
    media_type = doc.get("content_type") or detect_media_type(filename)

    headers = {
        "Content-Disposition": disp,
        "Cache-Control": "private, max-age=300",
        "X-Content-Type-Options": "nosniff",
    }
    if doc.get("file_size"):
        headers["Content-Length"] = str(doc["file_size"])

    return StreamingResponse(chunks_iter, media_type=media_type, headers=headers)


@router.patch("/file/{file_ref}")
def rename_document(
    file_ref: str,
    payload: RenameDocumentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Rename an owned document while preserving its extension and updating chunk metadata."""
    uid = current_user.firebase_uid
    doc = firestore_repo.find_document_by_ref(uid, file_ref)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    new_name = sanitize_filename(payload.filename)
    if not new_name:
        raise HTTPException(status_code=400, detail="Document name cannot be empty")

    orig_ext = Path(doc["filename"]).suffix.lower()
    if orig_ext and Path(new_name).suffix.lower() != orig_ext:
        new_name = f"{Path(new_name).stem}{orig_ext}"

    duplicate = firestore_repo.find_document_by_filename(uid, new_name, exclude_doc_id=doc["id"])
    if duplicate:
        raise HTTPException(status_code=409, detail=f'A document named "{new_name}" already exists.')

    updated = firestore_repo.update_document(uid, doc["id"], {"filename": new_name})
    firestore_repo.rename_document_chunks(uid, doc["id"], new_name)
    return _serialize_doc_info(updated or {**doc, "filename": new_name})


@router.delete("/file/{file_ref}")
def delete_document_file(
    file_ref: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Delete an owned document from Appwrite Storage, Firestore chunks, and Firestore metadata."""
    uid = current_user.firebase_uid
    doc = firestore_repo.find_document_by_ref(uid, file_ref)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    doc_id = doc["id"]
    filename = doc["filename"]
    appwrite_file_id = doc.get("appwrite_file_id")

    try:
        firestore_repo.update_document(uid, doc_id, {"status": "deleting"})
        if appwrite_file_id and storage_service.is_configured():
            storage_service.delete_file(appwrite_file_id)
        firestore_repo.delete_document_chunks(uid=uid, document_id=doc_id, filename=filename)
        firestore_repo.clear_user_document_references_in_chats(uid, doc_id=doc_id)
        firestore_repo.delete_document_record(uid, doc_id, file_size=int(doc.get("file_size") or 0))
        firestore_repo.record_activity(
            uid,
            action="document_deleted",
            resource_type="document",
            resource_id=doc_id,
            details={"filename": filename},
        )
        return {"message": f"Document {filename} deleted successfully"}
    except AppwriteStorageError as st_err:
        try:
            firestore_repo.update_document(
                uid,
                doc_id,
                {"status": "failed", "error_message": f"Storage deletion pending retry: {st_err}"},
            )
        except Exception:
            pass
        _raise_for_storage_error(st_err)
    except Exception as exc:
        logger.exception("Delete document failed for uid=%s doc_id=%s", uid, doc_id)
        raise HTTPException(status_code=500, detail="Failed to delete document.")


@router.post("/{document_id}/retry", response_model=UploadResponse)
def retry_document_processing(
    document_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Idempotently retry processing for a queued, interrupted, or failed document."""
    uid = current_user.firebase_uid
    doc = firestore_repo.get_document(uid, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.get("status") == "deleting":
        raise HTTPException(status_code=409, detail="Document is currently being deleted.")

    firestore_repo.update_document(
        uid,
        document_id,
        {
            "status": "queued",
            "processing_progress": 10,
            "error_message": None,
            "processing_error": None,
            "attempt_count": 0,
        },
    )
    get_document_processor().enqueue_document(uid, document_id)

    return UploadResponse(
        message="Document reprocessing queued.",
        document_id=document_id,
        filename=doc["filename"],
        document_type=doc.get("document_type") or "pdf",
        status="queued",
        processing_progress=10,
        total_pages=doc.get("page_count"),
    )


@router.get("/{document_id}")
def get_document_status(
    document_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Fetch processing status, progress, summary, and metadata for an owned document."""
    doc = firestore_repo.get_document(current_user.firebase_uid, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return _serialize_doc_info(doc)
