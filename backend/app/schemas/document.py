from pydantic import BaseModel, Field
from typing import Optional


class DocumentInfo(BaseModel):
    document_id: Optional[str] = None
    filename: str
    document_type: str = "pdf"
    content_type: Optional[str] = None
    size: Optional[int] = None
    total_pages: Optional[int] = None
    upload_date: str
    status: str
    extraction_status: str = "completed"
    indexing_status: str = "completed"
    processing_error: Optional[str] = None
    storage_bucket: Optional[str] = None


class UploadResponse(BaseModel):
    message: str
    document_id: str
    filename: str
    document_type: str = "pdf"
    status: str = "Ready"
    total_pages: Optional[int] = None


class AuthorizeUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=512)
    content_type: Optional[str] = None
    file_size: int = Field(..., gt=0)


class AuthorizeUploadResponse(BaseModel):
    document_id: str
    filename: str
    object_key: str
    storage_bucket: str
    content_type: str
    document_type: str
    upload_url: str
    expires_in: int


class CompleteUploadRequest(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=64)


class AbortUploadRequest(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=64)


class RenameDocumentRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=512)


class DownloadUrlResponse(BaseModel):
    url: str
    filename: str
    content_type: Optional[str] = None
    expires_in: int
