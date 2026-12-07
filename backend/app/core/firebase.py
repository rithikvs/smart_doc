import json
import logging
import os
from pathlib import Path
import threading
from typing import Any, Dict, Optional

import firebase_admin
from firebase_admin import credentials, firestore
import google.auth
from google.auth.credentials import AnonymousCredentials
from google.cloud import firestore as gcloud_firestore

from app.core.config import BACKEND_DIR, PROJECT_ROOT_DIR, _strip_wrapping_quotes, settings

logger = logging.getLogger(__name__)

_init_lock = threading.Lock()
_initialized: bool = False
_has_admin_credentials: bool = False
_credential_mode: str = "uninitialized"
_init_error: Optional[str] = None
_firestore_client: Optional[gcloud_firestore.Client] = None


def _normalize_service_account(info: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(info)
    if isinstance(normalized.get("private_key"), str):
        normalized["private_key"] = normalized["private_key"].replace("\\n", "\n")
    return normalized


def _parse_service_account_json(raw_json: str) -> Dict[str, Any]:
    cleaned = _strip_wrapping_quotes(raw_json) or ""
    return _normalize_service_account(json.loads(cleaned))


def _resolve_credentials_path(raw_path: str) -> Path:
    cleaned = _strip_wrapping_quotes(raw_path) or ""
    expanded = os.path.expandvars(os.path.expanduser(cleaned))
    p = Path(expanded)
    if p.is_absolute():
        return p.resolve()
    backend_candidate = (BACKEND_DIR / p).resolve()
    if backend_candidate.exists():
        return backend_candidate
    return (PROJECT_ROOT_DIR / p).resolve()


def _validate_expected_project(sa_info: Dict[str, Any]) -> str:
    expected = (_strip_wrapping_quotes(settings.FIREBASE_PROJECT_ID) or "").strip()
    actual = (sa_info.get("project_id") or "").strip()
    if expected and actual and actual != expected:
        raise ValueError(
            f"Service account project_id ({actual}) does not match configured FIREBASE_PROJECT_ID ({expected})."
        )
    return actual or expected


def init_firebase() -> bool:
    """Initialize Firebase Admin SDK exactly once per process (Auth + Firestore only)."""
    global _initialized, _has_admin_credentials, _credential_mode, _init_error

    if _initialized and firebase_admin._apps:
        return True

    with _init_lock:
        if _initialized and firebase_admin._apps:
            return True

        try:
            expected_project = (_strip_wrapping_quotes(settings.FIREBASE_PROJECT_ID) or "").strip()

            if settings.FIREBASE_SERVICE_ACCOUNT_JSON:
                sa_info = _parse_service_account_json(settings.FIREBASE_SERVICE_ACCOUNT_JSON)
                project_id = _validate_expected_project(sa_info)
                cred = credentials.Certificate(sa_info)
                firebase_admin.initialize_app(cred, {"projectId": project_id} if project_id else None)
                _has_admin_credentials = True
                _credential_mode = "service_account_json"
                _init_error = None
                _initialized = True
                logger.info("Firebase Admin initialized via FIREBASE_SERVICE_ACCOUNT_JSON (project=%s).", project_id)
                return True

            if settings.FIREBASE_CREDENTIALS_PATH:
                cred_path = _resolve_credentials_path(settings.FIREBASE_CREDENTIALS_PATH)
                if not cred_path.exists():
                    raise FileNotFoundError(f"Firebase credentials file not found: {cred_path}")
                sa_info = _normalize_service_account(json.loads(cred_path.read_text(encoding="utf-8")))
                project_id = _validate_expected_project(sa_info)
                cred = credentials.Certificate(sa_info)
                firebase_admin.initialize_app(cred, {"projectId": project_id} if project_id else None)
                _has_admin_credentials = True
                _credential_mode = "credentials_file"
                _init_error = None
                _initialized = True
                logger.info("Firebase Admin initialized via FIREBASE_CREDENTIALS_PATH (project=%s).", project_id)
                return True

            if expected_project and settings.FIREBASE_CLIENT_EMAIL and settings.FIREBASE_PRIVATE_KEY:
                sa_info = {
                    "type": "service_account",
                    "project_id": expected_project,
                    "client_email": _strip_wrapping_quotes(settings.FIREBASE_CLIENT_EMAIL),
                    "private_key": (_strip_wrapping_quotes(settings.FIREBASE_PRIVATE_KEY) or "").replace("\\n", "\n"),
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
                cred = credentials.Certificate(sa_info)
                firebase_admin.initialize_app(cred, {"projectId": expected_project})
                _has_admin_credentials = True
                _credential_mode = "split_env"
                _init_error = None
                _initialized = True
                logger.info("Firebase Admin initialized via split FIREBASE_* variables (project=%s).", expected_project)
                return True

            gac = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
            if gac:
                cred_path = _resolve_credentials_path(gac)
                if not cred_path.exists():
                    raise FileNotFoundError(f"GOOGLE_APPLICATION_CREDENTIALS file not found: {cred_path}")
                sa_info = json.loads(cred_path.read_text(encoding="utf-8"))
                project_id = _validate_expected_project(sa_info)
                cred = credentials.ApplicationDefault()
                firebase_admin.initialize_app(cred, {"projectId": project_id} if project_id else None)
                _has_admin_credentials = True
                _credential_mode = "google_application_credentials"
                _init_error = None
                _initialized = True
                logger.info("Firebase Admin initialized via GOOGLE_APPLICATION_CREDENTIALS (project=%s).", project_id)
                return True

            if settings.FIRESTORE_EMULATOR_HOST or os.getenv("FIRESTORE_EMULATOR_HOST"):
                firebase_admin.initialize_app(
                    options={"projectId": expected_project} if expected_project else None
                )
                _has_admin_credentials = False
                _credential_mode = "emulator"
                _init_error = None
                _initialized = True
                logger.info("Firebase Admin initialized for local Firestore Emulator (project=%s).", expected_project)
                return True

            try:
                adc_creds, detected_project = google.auth.default()
                if adc_creds is not None:
                    project_id = expected_project or detected_project or ""
                    if expected_project and detected_project and detected_project != expected_project:
                        logger.warning(
                            "ADC default project (%s) differs from FIREBASE_PROJECT_ID (%s); forcing %s.",
                            detected_project,
                            expected_project,
                            expected_project,
                        )
                    firebase_admin.initialize_app(
                        credentials.ApplicationDefault(),
                        {"projectId": project_id} if project_id else None,
                    )
                    _has_admin_credentials = True
                    _credential_mode = "adc"
                    _init_error = None
                    _initialized = True
                    logger.info("Firebase Admin initialized via Application Default Credentials (project=%s).", project_id)
                    return True
            except Exception:
                pass

            if expected_project:
                firebase_admin.initialize_app(options={"projectId": expected_project})
                _has_admin_credentials = False
                _credential_mode = "project_id_only"
                _init_error = (
                    "Firebase Admin service-account credentials are not configured "
                    "(set FIREBASE_SERVICE_ACCOUNT_JSON, FIREBASE_CREDENTIALS_PATH, or Application Default Credentials)."
                )
                _initialized = True
                logger.warning(_init_error)
                return True

            _init_error = "Firebase configuration missing: set FIREBASE_PROJECT_ID and service-account credentials."
            logger.error(_init_error)
            return False

        except Exception as exc:
            _init_error = "Firebase Admin initialization failed. Check service-account credentials and project_id."
            logger.exception("Firebase Admin initialization failure: %s", exc)
            return False


def has_admin_credentials() -> bool:
    init_firebase()
    return _has_admin_credentials or bool(
        settings.FIRESTORE_EMULATOR_HOST or os.getenv("FIRESTORE_EMULATOR_HOST")
    )


def is_auth_configured() -> bool:
    if not init_firebase():
        return False
    return bool((settings.FIREBASE_PROJECT_ID or "").strip() or _has_admin_credentials)


def is_firestore_configured() -> bool:
    return init_firebase() and has_admin_credentials()


def get_init_error() -> Optional[str]:
    init_firebase()
    return _init_error


def get_firebase_status() -> Dict[str, Any]:
    init_firebase()
    return {
        "project_id": settings.FIREBASE_PROJECT_ID,
        "credential_mode": _credential_mode,
        "auth_configured": is_auth_configured(),
        "firestore_configured": is_firestore_configured(),
        "error": _init_error,
    }


def get_firestore_client() -> gcloud_firestore.Client:
    """Return a singleton Cloud Firestore client bound to Firebase project ai-doc-c5de0."""
    global _firestore_client
    if not is_firestore_configured():
        raise RuntimeError(
            _init_error
            or "Cloud Firestore is not configured. Provide FIREBASE_SERVICE_ACCOUNT_JSON or FIREBASE_CREDENTIALS_PATH."
        )
    if _firestore_client is None:
        with _init_lock:
            if _firestore_client is None:
                if os.getenv("FIRESTORE_EMULATOR_HOST") or settings.FIRESTORE_EMULATOR_HOST:
                    _firestore_client = gcloud_firestore.Client(
                        project=settings.FIREBASE_PROJECT_ID,
                        credentials=AnonymousCredentials(),
                    )
                else:
                    _firestore_client = firestore.client()
    return _firestore_client


def reset_firebase_state_for_tests() -> None:
    """Reset cached clients for isolated test runs."""
    global _initialized, _has_admin_credentials, _credential_mode, _init_error, _firestore_client
    with _init_lock:
        _initialized = False
        _has_admin_credentials = False
        _credential_mode = "uninitialized"
        _init_error = None
        _firestore_client = None
