from dataclasses import dataclass
from datetime import datetime
import logging
import os
from typing import Any, Dict, Optional, Tuple

from firebase_admin import auth as firebase_auth
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from app.core.config import settings
from app.core.firebase import (
    has_admin_credentials,
    init_firebase,
    is_auth_configured,
    is_firestore_configured,
)
from app.repositories.firestore_repo import firestore_repo

logger = logging.getLogger(__name__)
_bearer_scheme = HTTPBearer(auto_error=False)
_google_request = google_requests.Request()


@dataclass
class AuthenticatedUser:
    """Authenticated Firebase user backed by Cloud Firestore."""

    id: str
    firebase_uid: str
    email: str
    display_name: Optional[str] = None
    photo_url: Optional[str] = None
    email_verified: bool = False
    sign_in_provider: Optional[str] = None
    created_at: Optional[datetime] = None


def is_firebase_configured() -> bool:
    return is_auth_configured()


def verify_firebase_token(id_token: str) -> Dict[str, Any]:
    """Verify Firebase ID token signature, expiry, audience, and claims."""
    if not init_firebase():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured.",
        )

    using_auth_emulator = bool(settings.FIREBASE_AUTH_EMULATOR_HOST or os.getenv("FIREBASE_AUTH_EMULATOR_HOST"))
    if has_admin_credentials() or using_auth_emulator:
        try:
            decoded = firebase_auth.verify_id_token(
                id_token,
                check_revoked=not using_auth_emulator,
            )
            if not decoded or not decoded.get("uid"):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid authentication token: missing user identifier.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            return decoded
        except firebase_auth.ExpiredIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token has expired. Please sign in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except firebase_auth.RevokedIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication session has been revoked. Please sign in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except firebase_auth.UserDisabledError:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This user account has been disabled.",
            )
        except firebase_auth.InvalidIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("Firebase Admin token verification failed: %s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate authentication credentials.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    try:
        decoded = google_id_token.verify_firebase_token(
            id_token,
            _google_request,
            audience=settings.FIREBASE_PROJECT_ID,
        )
        uid = decoded.get("uid") or decoded.get("user_id") or decoded.get("sub")
        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token: missing user identifier.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        normalized = dict(decoded)
        normalized["uid"] = uid
        return normalized
    except HTTPException:
        raise
    except ValueError as exc:
        msg = str(exc).lower()
        if "expired" in msg:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token has expired. Please sign in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        logger.warning("Firebase token validation error.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as exc:
        logger.warning("Firebase certificate verification failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _sync_user_profile(decoded_token: Dict[str, Any]) -> AuthenticatedUser:
    """Sync the authenticated Firebase user profile in Cloud Firestore."""
    uid = decoded_token["uid"]
    email = decoded_token.get("email") or f"{uid}@firebase.local"
    display_name = decoded_token.get("name") or email.split("@")[0]
    photo_url = decoded_token.get("picture")
    email_verified = bool(decoded_token.get("email_verified", False))
    sign_in_provider = (decoded_token.get("firebase") or {}).get("sign_in_provider")

    if not is_firestore_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cloud Firestore is not configured on the backend.",
        )

    try:
        profile = firestore_repo.upsert_user_from_claims(
            uid=uid,
            email=email,
            display_name=display_name,
            photo_url=photo_url,
            email_verified=email_verified,
            sign_in_provider=sign_in_provider,
        )
    except Exception as exc:
        logger.exception("Firestore user sync failed for uid=%s: %s", uid, type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to reach user profile database. Please retry shortly.",
        )

    return AuthenticatedUser(
        id=uid,
        firebase_uid=uid,
        email=profile.get("email") or email,
        display_name=profile.get("display_name") or display_name,
        photo_url=profile.get("photo_url"),
        email_verified=email_verified,
        sign_in_provider=sign_in_provider,
        created_at=profile.get("created_at"),
    )


def _authenticate_request(
    credentials: Optional[HTTPAuthorizationCredentials],
) -> Tuple[AuthenticatedUser, Dict[str, Any]]:
    if not credentials or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    decoded = verify_firebase_token(credentials.credentials.strip())
    user = _sync_user_profile(decoded)
    return user, decoded


def get_current_user_with_claims(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> Tuple[AuthenticatedUser, Dict[str, Any]]:
    """Verify Firebase token and sync user profile in Firestore (used for /api/auth/me)."""
    return _authenticate_request(credentials)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> AuthenticatedUser:
    """FastAPI dependency enforcing valid Firebase authentication AND verified email."""
    user, decoded = _authenticate_request(credentials)
    if not bool(decoded.get("email_verified", False)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email address is not verified. Please verify your email before accessing documents or chat.",
        )
    return user
