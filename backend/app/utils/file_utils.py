from pathlib import Path
import re
from app.core.config import settings


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components and return a safe basename."""
    return Path(filename).name


def sanitize_user_segment(user_key: str) -> str:
    """Sanitize a Firebase UID / user ID into a safe single directory name."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", (user_key or "").strip())
    if not cleaned:
        raise ValueError("Invalid user identifier for storage path")
    return cleaned


def is_allowed_file(filename: str) -> bool:
    """Check whether the file extension is supported."""
    return Path(filename).suffix.lower() in settings.ALLOWED_EXTENSIONS


def get_user_upload_dir(user_key: str) -> Path:
    """Return the user-scoped upload directory inside UPLOAD_DIR."""
    user_dir = (settings.UPLOAD_DIR / sanitize_user_segment(user_key)).resolve()
    base_dir = settings.UPLOAD_DIR.resolve()
    if user_dir != base_dir and base_dir not in user_dir.parents:
        raise ValueError("Invalid upload directory scope")
    user_dir.mkdir(parents=True, exist_ok=True)
    return user_dir


def resolve_user_upload_path(user_key: str, filename: str) -> Path:
    """Resolve a sanitized filename safely inside the user's upload directory."""
    safe_name = sanitize_filename(filename)
    if not safe_name:
        raise ValueError("Invalid filename")
    user_dir = get_user_upload_dir(user_key)
    target = (user_dir / safe_name).resolve()
    if target.parent != user_dir:
        raise ValueError("Path traversal attempt blocked")
    return target
