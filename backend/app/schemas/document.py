from pydantic import BaseModel
from typing import Optional


class DocumentInfo(BaseModel):
    document_id: Optional[str] = None
    filename: str
    size: Optional[int] = None
    total_pages: Optional[int] = None
    upload_date: str
    status: str


class UploadResponse(BaseModel):
    message: str
    document_id: str
    filename: str
