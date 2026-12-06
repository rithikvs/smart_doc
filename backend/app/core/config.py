import os
from pathlib import Path
from typing import List
from dotenv import load_dotenv

# Resolve backend root directory (backend/app/core/config.py -> backend/)
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
PROJECT_ROOT_DIR = BACKEND_DIR.parent

# Load backend/.env plus root .env.local / .env (pulled by `neon deploy` / `neon env pull`)
# Real environment variables and earlier entries win (override=False).
for env_candidate in (
    BACKEND_DIR / ".env",
    PROJECT_ROOT_DIR / ".env.local",
    PROJECT_ROOT_DIR / ".env",
    Path(".env.local"),
    Path(".env"),
):
    if env_candidate.exists():
        load_dotenv(env_candidate, override=False)


def is_production_env() -> bool:
    """Detect whether the backend is running on Render or explicit production mode."""
    render_markers = (
        "RENDER",
        "RENDER_SERVICE_ID",
        "RENDER_EXTERNAL_URL",
        "RENDER_INSTANCE_ID",
    )
    if any(os.getenv(k) for k in render_markers):
        return True
    if os.getenv("ENVIRONMENT", "").strip().lower() == "production":
        return True
    if os.getenv("REQUIRE_POSTGRES", "").strip().lower() in ("1", "true", "yes"):
        return True
    return False


def _normalize_postgres_url(raw: str) -> str:
    raw = (raw or "").strip()
    if raw.startswith("postgres://"):
        raw = raw.replace("postgres://", "postgresql://", 1)
    return raw


def _resolve_database_url() -> str:
    raw = _normalize_postgres_url(os.getenv("DATABASE_URL", ""))

    if is_production_env():
        if not raw or not raw.startswith("postgresql://"):
            raise RuntimeError(
                "PostgreSQL DATABASE_URL is required in production/Render. "
                "Configure DATABASE_URL with your Neon PostgreSQL connection string. "
                "Refusing to fall back to temporary SQLite storage."
            )
        return raw

    if raw:
        return raw

    # Local development fallback when Postgres DATABASE_URL is unset
    return f"sqlite:///{(BACKEND_DIR / 'smartdoc_local.db').as_posix()}"


def _resolve_unpooled_database_url() -> str | None:
    raw = _normalize_postgres_url(os.getenv("DATABASE_URL_UNPOOLED", ""))
    return raw or None


class Settings:
    """Application configuration loaded from environment variables."""

    APP_TITLE: str = "Aazhi AI API"
    APP_VERSION: str = "2.0.0"

    IS_PRODUCTION: bool = is_production_env()

    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # Database (PostgreSQL mandatory on Render/Production; optional SQLite fallback locally)
    DATABASE_URL: str = _resolve_database_url()
    DATABASE_URL_UNPOOLED: str | None = _resolve_unpooled_database_url()

    # Firebase Admin Configuration
    FIREBASE_PROJECT_ID: str = os.getenv("FIREBASE_PROJECT_ID", "ai-doc-c5de0").strip() or "ai-doc-c5de0"
    FIREBASE_SERVICE_ACCOUNT_JSON: str | None = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON") or None
    FIREBASE_CREDENTIALS_PATH: str | None = os.getenv("FIREBASE_CREDENTIALS_PATH") or None
    FIREBASE_CLIENT_EMAIL: str | None = os.getenv("FIREBASE_CLIENT_EMAIL") or None
    FIREBASE_PRIVATE_KEY: str | None = os.getenv("FIREBASE_PRIVATE_KEY") or None

    # AI Keys & Models
    GOOGLE_API_KEY: str | None = os.getenv("GOOGLE_API_KEY") or None
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    OPENAI_API_KEY: str | None = os.getenv("OPENAI_API_KEY") or None

    # Neon Object Storage (S3-compatible, SigV4 + path-style addressing)
    AWS_ENDPOINT_URL_S3: str | None = os.getenv("AWS_ENDPOINT_URL_S3") or None
    AWS_REGION: str = os.getenv("AWS_REGION", "us-east-2").strip() or "us-east-2"
    AWS_ACCESS_KEY_ID: str | None = os.getenv("AWS_ACCESS_KEY_ID") or None
    AWS_SECRET_ACCESS_KEY: str | None = os.getenv("AWS_SECRET_ACCESS_KEY") or None
    NEON_STORAGE_BUCKET: str = os.getenv("NEON_STORAGE_BUCKET", "aazhi-user-files").strip() or "aazhi-user-files"
    PRESIGNED_URL_TTL_SECONDS: int = int(os.getenv("PRESIGNED_URL_TTL_SECONDS", "300"))

    # Storage Paths (fallback / derived temp workspace)
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", str(BACKEND_DIR / "uploads")))
    CHROMA_DIR: Path = Path(os.getenv("CHROMA_DIR", str(BACKEND_DIR / "chroma_db")))

    # File constraints (configurable limits)
    MAX_IMAGE_SIZE_BYTES: int = int(os.getenv("MAX_IMAGE_SIZE_MB", "20")) * 1024 * 1024
    MAX_PDF_SIZE_BYTES: int = int(os.getenv("MAX_PDF_SIZE_MB", "25")) * 1024 * 1024
    IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
    PDF_EXTENSIONS = {".pdf"}
    ALLOWED_EXTENSIONS = PDF_EXTENSIONS | IMAGE_EXTENSIONS

    # CORS Origins (comma-separated in production)
    CORS_ORIGINS_RAW: str = os.getenv(
        "CORS_ORIGINS",
        "https://smart-doc-hl9y.vercel.app,https://smart-doc-sigma-lake.vercel.app,http://localhost:3000,http://127.0.0.1:3000",
    )

    @property
    def cors_origins(self) -> List[str]:
        raw = self.CORS_ORIGINS_RAW.strip()
        if not raw or raw == "*":
            return ["*"]
        return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]

    @property
    def cors_origin_regex(self) -> str | None:
        if "*" in self.cors_origins or self.IS_PRODUCTION:
            return None
        return (
            r"^("
            r"https?://(localhost|127\.0\.0\.1|\[::1\]|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?"
            r"|https://smart-doc(-[a-z0-9-]+)?\.vercel\.app"
            r")$"
        )

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    def ensure_directories(self) -> None:
        self.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self.CHROMA_DIR.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
