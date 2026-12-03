from fastapi import APIRouter
from app.core.config import settings

router = APIRouter()


@router.get("/")
async def root():
    return {
        "message": "Document Chatbot API",
        "gemini_status": "Active" if settings.GOOGLE_API_KEY else "Inactive",
    }


@router.get("/api/health")
async def health():
    return {"status": "healthy"}
