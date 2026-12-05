from fastapi import APIRouter
from app.core.auth import is_firebase_configured
from app.core.config import settings

router = APIRouter()


@router.get("/")
async def root():
    return {
        "message": "Aazhi AI API",
        "gemini_status": "Active" if settings.GOOGLE_API_KEY else "Inactive",
        "database": "PostgreSQL" if settings.is_postgres else "SQLite (local fallback)",
        "auth_configured": is_firebase_configured(),
    }


@router.get("/api/health")
async def health():
    return {
        "status": "healthy",
        "database": "postgresql" if settings.is_postgres else "sqlite",
        "auth_configured": is_firebase_configured(),
    }
