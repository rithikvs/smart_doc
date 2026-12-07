import os
from pathlib import Path
from typing import List, Optional, Tuple
from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve backend root directory cleanly regardless of CWD
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
PROJECT_ROOT_DIR = BACKEND_DIR.parent

# Load backend/.env and optional project-root .env before instantiating Settings.
# Real OS / Render production environment variables always win (override=False).
for env_candidate in (
    BACKEND_DIR / ".env",
    PROJECT_ROOT_DIR / ".env",
    Path(".env"),
):
    if env_candidate.exists():
        load_dotenv(env_candidate, override=False)


def _strip_wrapping_quotes(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    cleaned = raw.strip()
    if len(cleaned) >= 2 and (
        (cleaned[0] == '"' and cleaned[-1] == '"')
        or (cleaned[0] == "'" and cleaned[-1] == "'")
    ):
        cleaned = cleaned[1:-1].strip()
    return cleaned


def _detect_environment(raw_env: Optional[str] = None) -> str:
    explicit = (_strip_wrapping_quotes(raw_env) or os.getenv("ENVIRONMENT", "")).strip().lower()
    if explicit in ("production", "prod"):
        return "production"
    render_markers = (
        "RENDER",
        "RENDER_SERVICE_ID",
        "RENDER_EXTERNAL_URL",
        "RENDER_INSTANCE_ID",
    )
    if any(os.getenv(k) for k in render_markers):
        return "production"
    if explicit in ("development", "dev", "test", "testing"):
        return explicit
    return "development"


class Settings(BaseSettings):
    """Centralized configuration for Firebase Auth/Firestore + Appwrite Storage + Gemini."""

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), str(PROJECT_ROOT_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_TITLE: str = "Aazhi AI API"
    APP_VERSION: str = "3.1.0"

    ENVIRONMENT: str = Field(default_factory=lambda: _detect_environment())
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    # Firebase Core Configuration (Auth + Cloud Firestore ONLY; no Firebase Storage)
    FIREBASE_PROJECT_ID: str = "ai-doc-c5de0"
    FIREBASE_SERVICE_ACCOUNT_JSON: Optional[str] = None
    FIREBASE_CREDENTIALS_PATH: Optional[str] = None
    FIREBASE_CLIENT_EMAIL: Optional[str] = None
    FIREBASE_PRIVATE_KEY: Optional[str] = None

    # Optional Firebase Emulators for local tests
    FIRESTORE_EMULATOR_HOST: Optional[str] = None
    FIREBASE_AUTH_EMULATOR_HOST: Optional[str] = None

    # Appwrite Private Cloud Storage
    STORAGE_PROVIDER: str = "appwrite"
    APPWRITE_ENDPOINT: str = "https://sgp.cloud.appwrite.io/v1"
    APPWRITE_PROJECT_ID: str = "6b16977a000846f28a3a"
    APPWRITE_API_KEY: Optional[str] = None
    APPWRITE_BUCKET_ID: str = ""

    # Google Gemini AI & Embeddings Configuration
    GOOGLE_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-flash-lite-latest"
    GEMINI_FALLBACK_MODELS: str = "gemini-3.1-flash-lite-preview,gemini-3-flash-preview"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIMENSION: int = 768
    GEMINI_TIMEOUT_MS: int = 30000

    # Upload & Processing Limits (safe for Render 512 MB CPU-only free instance)
    MAX_UPLOAD_SIZE_MB: int = 20
    MAX_CONCURRENT_PROCESSORS: int = 1
    MAX_PDF_OCR_PAGES: int = 15
    MAX_PROCESSING_ATTEMPTS: int = 3
    RAG_MAX_CONTEXT_CHARS: int = 18000

    # Supported Extensions
    PDF_EXTENSIONS: set[str] = {".pdf"}
    IMAGE_EXTENSIONS: set[str] = {".jpg", ".jpeg", ".png", ".webp"}
    DOC_EXTENSIONS: set[str] = {".docx", ".txt", ".csv"}

    # CORS Origins (exact origin list in production; never wildcard with credentials)
    CORS_ORIGINS: str = (
        "https://smart-doc-hl9y.vercel.app,"
        "https://smart-doc-sigma-lake.vercel.app,"
        "http://localhost:3000,"
        "http://localhost:3001"
    )

    @property
    def IS_PRODUCTION(self) -> bool:
        return _detect_environment(self.ENVIRONMENT) == "production"

    @property
    def ALLOWED_EXTENSIONS(self) -> set[str]:
        return self.PDF_EXTENSIONS | self.IMAGE_EXTENSIONS | self.DOC_EXTENSIONS

    @property
    def max_upload_size_bytes(self) -> int:
        mb = max(1, int(self.MAX_UPLOAD_SIZE_MB or 20))
        return mb * 1024 * 1024

    @property
    def normalized_appwrite_endpoint(self) -> str:
        return (_strip_wrapping_quotes(self.APPWRITE_ENDPOINT) or "").rstrip("/")

    @property
    def normalized_appwrite_project_id(self) -> str:
        return _strip_wrapping_quotes(self.APPWRITE_PROJECT_ID) or ""

    @property
    def normalized_appwrite_bucket_id(self) -> str:
        return _strip_wrapping_quotes(self.APPWRITE_BUCKET_ID) or ""

    @property
    def normalized_appwrite_api_key(self) -> str:
        return _strip_wrapping_quotes(self.APPWRITE_API_KEY) or ""

    @property
    def gemini_fallback_models(self) -> List[str]:
        raw = _strip_wrapping_quotes(self.GEMINI_FALLBACK_MODELS) or ""
        return [m.strip() for m in raw.split(",") if m.strip()]

    @property
    def cors_origins(self) -> List[str]:
        raw = (_strip_wrapping_quotes(self.CORS_ORIGINS) or "").strip()
        origins: List[str] = []
        if raw:
            for item in raw.split(","):
                cleaned = item.strip().rstrip("/")
                if cleaned and cleaned != "*":
                    origins.append(cleaned)
        render_url = (_strip_wrapping_quotes(os.getenv("RENDER_EXTERNAL_URL")) or "").strip().rstrip("/")
        if render_url and render_url not in origins:
            origins.append(render_url)
        return origins

    @property
    def cors_origin_regex(self) -> Optional[str]:
        if self.IS_PRODUCTION:
            return None
        return (
            r"^("
            r"https?://(localhost|127\.0\.0\.1|\[::1\]|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?"
            r"|https://smart-doc(-[a-z0-9-]+)?\.vercel\.app"
            r")$"
        )

    def validate_startup(self) -> Tuple[bool, List[str]]:
        """Validate Firebase, Appwrite Storage, and Gemini configuration without leaking secrets."""
        issues: List[str] = []

        if not (_strip_wrapping_quotes(self.FIREBASE_PROJECT_ID) or ""):
            issues.append("FIREBASE_PROJECT_ID is not set.")

        has_fb_creds = bool(
            _strip_wrapping_quotes(self.FIREBASE_SERVICE_ACCOUNT_JSON)
            or _strip_wrapping_quotes(self.FIREBASE_CREDENTIALS_PATH)
            or (_strip_wrapping_quotes(self.FIREBASE_CLIENT_EMAIL) and _strip_wrapping_quotes(self.FIREBASE_PRIVATE_KEY))
            or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
            or self.FIRESTORE_EMULATOR_HOST
        )
        if self.IS_PRODUCTION and not (
            _strip_wrapping_quotes(self.FIREBASE_SERVICE_ACCOUNT_JSON)
            or _strip_wrapping_quotes(self.FIREBASE_CREDENTIALS_PATH)
            or (_strip_wrapping_quotes(self.FIREBASE_CLIENT_EMAIL) and _strip_wrapping_quotes(self.FIREBASE_PRIVATE_KEY))
            or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        ):
            issues.append("FIREBASE_SERVICE_ACCOUNT_JSON is required in production for Firebase Admin & Firestore.")
        elif not has_fb_creds:
            issues.append("No explicit Firebase credential path/JSON found; will attempt Application Default Credentials.")

        if (_strip_wrapping_quotes(self.STORAGE_PROVIDER) or "appwrite").lower() != "appwrite":
            issues.append("STORAGE_PROVIDER must be 'appwrite'.")
        if not self.normalized_appwrite_endpoint:
            issues.append("APPWRITE_ENDPOINT is missing.")
        if not self.normalized_appwrite_project_id:
            issues.append("APPWRITE_PROJECT_ID is missing.")
        if not self.normalized_appwrite_api_key:
            issues.append("APPWRITE_API_KEY is missing.")
        if not self.normalized_appwrite_bucket_id:
            issues.append("APPWRITE_BUCKET_ID is missing.")

        if not (_strip_wrapping_quotes(self.GOOGLE_API_KEY) or ""):
            issues.append("GOOGLE_API_KEY is not set; Gemini AI and embeddings are disabled.")
        if self.EMBEDDING_DIMENSION <= 0 or self.EMBEDDING_DIMENSION > 2048:
            issues.append("EMBEDDING_DIMENSION must be between 1 and 2048 (recommended: 768).")

        return (len(issues) == 0), issues


settings = Settings()
