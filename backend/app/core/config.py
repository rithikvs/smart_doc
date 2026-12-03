import os
from pathlib import Path
from typing import List
from dotenv import load_dotenv

# Resolve backend root directory (backend/app/core/config.py -> backend/)
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent

# Load .env before initializing any services
for env_candidate in (BACKEND_DIR / ".env", Path(".env"), Path("backend/.env")):
    if env_candidate.exists():
        load_dotenv(env_candidate)
        break


class Settings:
    """Application configuration loaded from environment variables."""

    APP_TITLE: str = "Document Chatbot API"
    APP_VERSION: str = "1.0.0"

    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # AI Keys & Models
    GOOGLE_API_KEY: str | None = os.getenv("GOOGLE_API_KEY") or None
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
    OPENAI_API_KEY: str | None = os.getenv("OPENAI_API_KEY") or None

    # Persistent Storage Paths (override to /data/uploads and /data/chroma_db on Railway)
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", str(BACKEND_DIR / "uploads")))
    CHROMA_DIR: Path = Path(os.getenv("CHROMA_DIR", str(BACKEND_DIR / "chroma_db")))

    # File constraints
    ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx"}

    # CORS Origins (comma-separated in production, e.g. "https://smartdoc.vercel.app,http://localhost:3000")
    CORS_ORIGINS_RAW: str = os.getenv("CORS_ORIGINS", "*")

    @property
    def cors_origins(self) -> List[str]:
        raw = self.CORS_ORIGINS_RAW.strip()
        if not raw or raw == "*":
            return ["*"]
        return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]

    def ensure_directories(self) -> None:
        self.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self.CHROMA_DIR.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
