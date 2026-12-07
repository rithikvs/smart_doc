from typing import Optional
from pydantic import BaseModel, Field


class DocumentInfo(BaseModel):
    document_id: Optional[str] = None
    filename: str
    original_filename: Optional[str] = None
    document_type: str = "pdf"
    content_type: Optional[str] = None
    size: Optional[int] = None
    total_pages: Optional[int] = None
    page_count: Optional[int] = None
    upload_date: str
    status: str
    processing_progress: int = 0
    extraction_status: str = "pending"
    indexing_status: str = "pending"
    processing_error: Optional[str] = None
    error_message: Optional[str] = None
    summary: Optional[str] = None
    category: Optional[str] = None
    storage_provider: str = "appwrite"
    appwrite_bucket_id: Optional[str] = None


class UploadResponse(BaseModel):
    message: str
    document_id: str
    filename: str
    document_type: str = "pdf"
    status: str = "queued"
    processing_progress: int = 10
    total_pages: Optional[int] = None


class RenameDocumentRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=240)
