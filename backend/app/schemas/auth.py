from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class UserProfileResponse(BaseModel):
    id: str
    firebase_uid: str
    email: str
    display_name: Optional[str] = None
    photo_url: Optional[str] = None
    email_verified: bool = False
    sign_in_provider: Optional[str] = None
    created_at: Optional[datetime] = None
