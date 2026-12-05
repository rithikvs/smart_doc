from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import firebase_admin
from firebase_admin import auth as firebase_auth, credentials
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, settings
from app.db.database import get_db
from app.models.db_models import User

logger = logging.getLogger(__name__)
_bearer_scheme = HTTPBearer(auto_error=False)
_firebase_init_error: Optional[str] = None
_has_service_account_cred: bool = False
_google_request = google_requests.Request()


def _normalize_service_account(info: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(info)
    if isinstance(normalized.get("private_key"), str):
        normalized["private_key"] = normalized["private_key"].replace("\\n", "\n")
    return normalized


def init_firebase() -> bool:
    """Initialize Firebase Admin SDK once using environment configuration."""
    global _firebase_init_error, _has_service_account_cred

    if firebase_admin._apps:
        return True

    try:
        if settings.FIREBASE_SERVICE_ACCOUNT_JSON:
            raw_json = settings.FIREBASE_SERVICE_ACCOUNT_JSON.strip()
            if (raw_json.startswith("'") and raw_json.endswith("'")) or (
                raw_json.startswith('"') and raw_json.endswith('"')
            ):
                raw_json = raw_json[1:-1]
            sa_info = _normalize_service_account(json.loads(raw_json))
            cred = credentials.Certificate(sa_info)
            project_id = sa_info.get("project_id") or settings.FIREBASE_PROJECT_ID
            firebase_admin.initialize_app(
                cred,
                {"projectId": project_id} if project_id else None,
            )
            _has_service_account_cred = True
            _firebase_init_error = None
            logger.info("Firebase Admin initialized from FIREBASE_SERVICE_ACCOUNT_JSON.")
            return True

        if settings.FIREBASE_CREDENTIALS_PATH:
            cred_path = Path(settings.FIREBASE_CREDENTIALS_PATH)
            if not cred_path.is_absolute():
                cred_path = BACKEND_DIR / cred_path
            if not cred_path.exists():
                raise FileNotFoundError(f"Firebase credentials file not found: {cred_path}")
            cred = credentials.Certificate(str(cred_path))
            firebase_admin.initialize_app(cred)
            _has_service_account_cred = True
            _firebase_init_error = None
            logger.info("Firebase Admin initialized from FIREBASE_CREDENTIALS_PATH.")
            return True

        if settings.FIREBASE_PROJECT_ID and settings.FIREBASE_CLIENT_EMAIL and settings.FIREBASE_PRIVATE_KEY:
            sa_info = {
                "type": "service_account",
                "project_id": settings.FIREBASE_PROJECT_ID,
                "client_email": settings.FIREBASE_CLIENT_EMAIL,
                "private_key": settings.FIREBASE_PRIVATE_KEY.replace("\\n", "\n"),
                "token_uri": "https://oauth2.googleapis.com/token",
            }
            cred = credentials.Certificate(sa_info)
            firebase_admin.initialize_app(cred, {"projectId": settings.FIREBASE_PROJECT_ID})
            _has_service_account_cred = True
            _firebase_init_error = None
            logger.info("Firebase Admin initialized from split FIREBASE_* environment variables.")
            return True

        if settings.FIREBASE_PROJECT_ID:
            firebase_admin.initialize_app(options={"projectId": settings.FIREBASE_PROJECT_ID})
            _has_service_account_cred = False
            _firebase_init_error = None
            logger.info(
                "Firebase initialized with projectId (%s); verifying ID tokens via Google public certificates.",
                settings.FIREBASE_PROJECT_ID,
            )
            return True

        _firebase_init_error = (
            "Firebase Admin credentials are not configured on the backend "
            "(set FIREBASE_SERVICE_ACCOUNT_JSON, FIREBASE_CREDENTIALS_PATH, or FIREBASE_PROJECT_ID)."
        )
        logger.warning(_firebase_init_error)
        return False
    except Exception as exc:
        _firebase_init_error = f"Firebase Admin initialization failed: {exc}"
        logger.exception(_firebase_init_error)
        return False


def is_firebase_configured() -> bool:
    if firebase_admin._apps:
        return True
    return any([
        settings.FIREBASE_SERVICE_ACCOUNT_JSON,
        settings.FIREBASE_CREDENTIALS_PATH,
        settings.FIREBASE_PROJECT_ID,
    ])


def verify_firebase_token(id_token: str) -> Dict[str, Any]:
    """Verify Firebase ID token signature, expiry, audience, and claims."""
    if not init_firebase():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_firebase_init_error or "Authentication service is not configured.",
        )

    if _has_service_account_cred:
        try:
            decoded = firebase_auth.verify_id_token(id_token, check_revoked=True)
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
            logger.warning("Firebase Admin token verification failed: %s", exc)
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
        msg = str(exc)
        if "expired" in msg.lower():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token has expired. Please sign in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        logger.warning("Firebase token validation error: %s", msg)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as exc:
        logger.warning("Firebase certificate verification failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _sync_user_record(db: Session, decoded_token: Dict[str, Any]) -> User:
    """Fetch or create the PostgreSQL User row using verified Firebase token claims."""
    firebase_uid = decoded_token["uid"]
    email = decoded_token.get("email") or f"{firebase_uid}@firebase.local"
    display_name = decoded_token.get("name") or email.split("@")[0]
    photo_url = decoded_token.get("picture")
    now = datetime.now(timezone.utc)

    user = db.query(User).filter(User.firebase_uid == firebase_uid).first()
    if user:
        if user.email != email:
            user.email = email
        if display_name and user.display_name != display_name:
            user.display_name = display_name
        if photo_url != user.photo_url and photo_url is not None:
            user.photo_url = photo_url
        user.last_login_at = now
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    user = User(
        firebase_uid=firebase_uid,
        email=email,
        display_name=display_name,
        photo_url=photo_url,
        created_at=now,
        updated_at=now,
        last_login_at=now,
    )
    try:
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError:
        db.rollback()
        existing = db.query(User).filter(User.firebase_uid == firebase_uid).first()
        if existing:
            return existing
        raise


def _authenticate_request(
    credentials: Optional[HTTPAuthorizationCredentials],
    db: Session,
) -> Tuple[User, Dict[str, Any]]:
    if not credentials or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    decoded = verify_firebase_token(credentials.credentials.strip())
    user = _sync_user_record(db, decoded)
    return user, decoded


def get_current_user_with_claims(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> Tuple[User, Dict[str, Any]]:
    """Verify Firebase token and sync user record (used for /api/auth/me profile sync)."""
    return _authenticate_request(credentials, db)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency enforcing valid Firebase authentication AND verified email."""
    user, decoded = _authenticate_request(credentials, db)
    if not bool(decoded.get("email_verified", False)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email address is not verified. Please verify your email before accessing documents or chat.",
        )
    return user
