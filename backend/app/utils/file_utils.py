import mimetypes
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


def is_image_file(filename: str) -> bool:
    """Check whether the filename corresponds to a supported image format."""
    return Path(filename).suffix.lower() in settings.IMAGE_EXTENSIONS


def detect_media_type(file_path: Path, filename: str | None = None) -> str:
    """Determine accurate MIME media type for PDF, Word, or Image files."""
    name = filename or file_path.name
    lower = name.lower()
    if lower.endswith(".pdf"):
        return "application/pdf"
    if lower.endswith(".svg"):
        return "image/svg+xml"
    if lower.endswith(".webp"):
        return "image/webp"
    if lower.endswith(".jfif"):
        return "image/jpeg"
    if lower.endswith(".heic"):
        return "image/heic"
    if lower.endswith(".heif"):
        return "image/heif"
    if lower.endswith(".avif"):
        return "image/avif"

    guessed, _ = mimetypes.guess_type(name)
    if guessed:
        return guessed

    # Magic-byte fallback if extension metadata is sparse
    try:
        head = file_path.read_bytes()[:16]
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if head.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            return "image/webp"
        if head.startswith((b"GIF87a", b"GIF89a")):
            return "image/gif"
        if head.startswith(b"BM"):
            return "image/bmp"
    except Exception:
        pass

    return "image/png" if is_image_file(name) else "application/octet-stream"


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
