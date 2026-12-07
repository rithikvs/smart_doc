from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class UserProfileResponse(BaseModel):
    id: str
    firebase_uid: str
    email: str
    display_name: Optional[str] = None
    photo_url: Optional[str] = None
    email_verified: bool = False
    sign_in_provider: Optional[str] = None
    created_at: Optional[datetime] = None
    usage: Optional[Dict[str, Any]] = None


class UserSettingsResponse(BaseModel):
    theme: str = "dark"
    default_document_scope: str = "active"


class UserSettingsUpdateRequest(BaseModel):
    theme: Optional[str] = Field(default=None, pattern="^(dark|light)$")
    default_document_scope: Optional[str] = Field(default=None, pattern="^(active|all)$")
