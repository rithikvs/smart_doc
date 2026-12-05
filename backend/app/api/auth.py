from typing import Any, Dict, Tuple
from fastapi import APIRouter, Depends

from app.core.auth import get_current_user_with_claims
from app.models.db_models import User
from app.schemas.auth import UserProfileResponse

router = APIRouter()


@router.get("/me", response_model=UserProfileResponse)
def get_authenticated_user(
    auth_result: Tuple[User, Dict[str, Any]] = Depends(get_current_user_with_claims),
):
    """Synchronize and return the authenticated user's profile from verified Firebase claims."""
    current_user, decoded = auth_result
    sign_in_provider = (decoded.get("firebase") or {}).get("sign_in_provider")
    return UserProfileResponse(
        id=current_user.id,
        firebase_uid=current_user.firebase_uid,
        email=current_user.email,
        display_name=current_user.display_name,
        photo_url=current_user.photo_url,
        email_verified=bool(decoded.get("email_verified", False)),
        sign_in_provider=sign_in_provider,
        created_at=current_user.created_at,
    )
