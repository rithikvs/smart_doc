from typing import Any, Dict, Tuple
from fastapi import APIRouter, Depends

from app.core.auth import AuthenticatedUser, get_current_user, get_current_user_with_claims
from app.repositories.firestore_repo import firestore_repo
from app.schemas.auth import (
    UserProfileResponse,
    UserSettingsResponse,
    UserSettingsUpdateRequest,
)

router = APIRouter()


@router.get("/me", response_model=UserProfileResponse)
def get_authenticated_user(
    auth_result: Tuple[AuthenticatedUser, Dict[str, Any]] = Depends(get_current_user_with_claims),
):
    """Synchronize and return the authenticated user's profile from Firebase + Firestore."""
    current_user, decoded = auth_result
    sign_in_provider = (decoded.get("firebase") or {}).get("sign_in_provider")
    usage = firestore_repo.get_user_usage(current_user.firebase_uid)
    return UserProfileResponse(
        id=current_user.id,
        firebase_uid=current_user.firebase_uid,
        email=current_user.email,
        display_name=current_user.display_name,
        photo_url=current_user.photo_url,
        email_verified=bool(decoded.get("email_verified", False)),
        sign_in_provider=sign_in_provider,
        created_at=current_user.created_at,
        usage=usage,
    )


@router.get("/settings", response_model=UserSettingsResponse)
def get_settings(current_user: AuthenticatedUser = Depends(get_current_user)):
    prefs = firestore_repo.get_user_settings(current_user.firebase_uid)
    return UserSettingsResponse(**prefs)


@router.patch("/settings", response_model=UserSettingsResponse)
def update_settings(
    payload: UserSettingsUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    updated = firestore_repo.update_user_settings(
        current_user.firebase_uid,
        payload.model_dump(exclude_none=True),
    )
    return UserSettingsResponse(**updated)


@router.get("/activity")
def get_activity(current_user: AuthenticatedUser = Depends(get_current_user)):
    items = firestore_repo.list_activity(current_user.firebase_uid, limit=30)
    return {"activity": items}
