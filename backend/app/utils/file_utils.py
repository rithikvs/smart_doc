from pathlib import Path
from app.core.config import settings


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components and return a safe basename."""
    return Path(filename).name


def is_allowed_file(filename: str) -> bool:
    """Check whether the file extension is supported."""
    return Path(filename).suffix.lower() in settings.ALLOWED_EXTENSIONS


def resolve_upload_path(filename: str) -> Path:
    """Resolve a sanitized filename inside the configured upload directory."""
    safe_name = sanitize_filename(filename)
    return settings.UPLOAD_DIR / safe_name
