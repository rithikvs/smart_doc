from fastapi import APIRouter, Response, status

from app.core.config import settings
from app.core.firebase import get_firebase_status, get_firestore_client
from app.services.gemini_service import gemini_service
from app.services.storage_service import storage_service

router = APIRouter()


@router.get("/")
async def root():
    fb = get_firebase_status()
    ai_ok = gemini_service.is_configured()
    storage_ok = storage_service.is_configured()
    return {
        "message": "Aazhi AI API",
        "gemini_status": "Active" if ai_ok else "Inactive",
        "database": "Cloud Firestore",
        "storage": "Appwrite Storage",
        "auth_configured": fb["auth_configured"],
        "firestore_configured": fb["firestore_configured"],
        "storage_configured": storage_ok,
        "ai_configured": ai_ok,
    }


@router.get("/api/health")
async def health(response: Response):
    """Lightweight initialization & config health probe (no remote quota-consuming API calls)."""
    fb = get_firebase_status()
    storage_ok = storage_service.is_configured()
    ai_ok = gemini_service.is_configured()
    _, issues = settings.validate_startup()

    mandatory_ok = bool(fb["auth_configured"] and fb["firestore_configured"] and storage_ok)
    overall_healthy = mandatory_ok and ai_ok

    if not mandatory_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    payload = {
        "status": "healthy" if overall_healthy else ("degraded" if mandatory_ok else "unhealthy"),
        "database": "firestore",
        "storage": "appwrite",
        "auth_configured": fb["auth_configured"],
        "firestore_configured": fb["firestore_configured"],
        "storage_configured": storage_ok,
        "ai_configured": ai_ok,
    }
    if not overall_healthy and issues:
        payload["issues"] = issues
    return payload


@router.get("/api/health/ready")
async def readiness(response: Response):
    """Dependency readiness check verifying live Firestore DB and Appwrite bucket access."""
    fb = get_firebase_status()
    storage_ok = storage_service.is_configured()
    if not (fb["firestore_configured"] and storage_ok):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "not_ready",
            "database": "firestore",
            "storage": "appwrite",
            "error": fb.get("error") or "Firebase or Appwrite configuration is incomplete.",
        }

    firestore_ok = False
    bucket_info = None
    errors = []

    try:
        db = get_firestore_client()
        list(db.collection("_health_check_nonexistent").limit(1).stream())
        firestore_ok = True
    except Exception as exc:
        errors.append("Cloud Firestore connectivity failed." if settings.IS_PRODUCTION else f"Firestore error: {exc}")

    try:
        bucket_info = storage_service.check_bucket_health()
        if not bucket_info.get("enabled"):
            errors.append("Appwrite bucket is disabled.")
        if not bucket_info.get("private"):
            errors.append("Appwrite bucket has public permissions enabled; restrict to private access.")
    except Exception as exc:
        errors.append("Appwrite Storage connectivity failed." if settings.IS_PRODUCTION else f"Appwrite error: {exc}")

    ready = firestore_ok and bool(bucket_info and bucket_info.get("reachable") and bucket_info.get("enabled"))
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    result = {
        "status": "ready" if ready else "not_ready",
        "database": "firestore",
        "storage": "appwrite",
        "firestore_reachable": firestore_ok,
        "storage_reachable": bool(bucket_info and bucket_info.get("reachable")),
        "storage_private": bool(bucket_info and bucket_info.get("private")),
    }
    if errors:
        result["errors"] = errors
    return result
