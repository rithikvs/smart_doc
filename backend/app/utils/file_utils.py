from io import BytesIO
import mimetypes
from pathlib import Path
import re
from typing import Tuple

import fitz  # PyMuPDF
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import settings

_BLOCKED_EXECUTABLE_EXTENSIONS = {
    ".exe", ".msi", ".bat", ".cmd", ".sh", ".ps1", ".js", ".mjs",
    ".vbs", ".dll", ".so", ".dylib", ".com", ".scr", ".jar", ".php", ".py",
}

_FORMAT_TO_MIME_AND_EXT = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components and normalize a safe basename."""
    base = Path(filename or "").name.strip().replace("\x00", "")
    # Collapse suspicious path separators
    return re.sub(r"[\\/]+", "_", base)


def sanitize_user_segment(user_key: str) -> str:
    """Sanitize a Firebase UID / user ID into a safe single directory name."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", (user_key or "").strip())
    if not cleaned:
        raise ValueError("Invalid user identifier for storage path")
    return cleaned


def is_executable_filename(filename: str) -> bool:
    return Path(filename).suffix.lower() in _BLOCKED_EXECUTABLE_EXTENSIONS


def is_pdf_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in settings.PDF_EXTENSIONS


def is_image_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in settings.IMAGE_EXTENSIONS


def is_allowed_file(filename: str) -> bool:
    if not filename or is_executable_filename(filename):
        return False
    return is_pdf_file(filename) or is_image_file(filename)


def detect_media_type(file_path: Path, filename: str | None = None) -> str:
    """Determine accurate MIME media type for supported PDF and image files."""
    name = filename or file_path.name
    lower = name.lower()
    if lower.endswith(".pdf"):
        return "application/pdf"
    if lower.endswith(".webp"):
        return "image/webp"
    if lower.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if lower.endswith(".png"):
        return "image/png"

    guessed, _ = mimetypes.guess_type(name)
    if guessed:
        return guessed

    try:
        head = file_path.read_bytes()[:16]
        if head.startswith(b"%PDF-"):
            return "application/pdf"
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if head.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            return "image/webp"
    except Exception:
        pass

    return "application/octet-stream"


def max_size_for_filename(filename: str) -> int:
    if is_pdf_file(filename):
        return settings.MAX_PDF_SIZE_BYTES
    if is_image_file(filename):
        return settings.MAX_IMAGE_SIZE_BYTES
    raise ValueError("Unsupported file type.")


def validate_pdf_bytes(raw_bytes: bytes) -> Tuple[int, str]:
    """Validate real PDF binary header, readability, and encryption state. Returns (page_count, mime_type)."""
    if not raw_bytes or not raw_bytes.lstrip().startswith(b"%PDF-"):
        raise ValueError("Invalid file content: file is not a valid PDF document.")
    if len(raw_bytes) > settings.MAX_PDF_SIZE_BYTES:
        raise ValueError(f"PDF exceeds maximum allowed size of {settings.MAX_PDF_SIZE_BYTES // (1024 * 1024)} MB.")

    try:
        with fitz.open(stream=raw_bytes, filetype="pdf") as pdf_doc:
            if getattr(pdf_doc, "needs_pass", False) or getattr(pdf_doc, "is_encrypted", False):
                # Some PDFs mark is_encrypted with empty password; only reject when unreadable without password
                if getattr(pdf_doc, "needs_pass", False):
                    raise ValueError("Encrypted PDFs requiring a password cannot be processed. Please unlock the PDF first.")
            page_count = pdf_doc.page_count
            if page_count <= 0:
                raise ValueError("Corrupted or empty PDF (0 pages).")
            return page_count, "application/pdf"
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Corrupted or unreadable PDF file: {exc}")


def validate_and_normalize_image_bytes(raw_bytes: bytes) -> Tuple[bytes, str, str, bool]:
    """
    Validate real image payload (JPG/JPEG/PNG/WEBP) and apply EXIF orientation when needed.
    Returns (final_bytes, content_type, canonical_ext, was_reencoded).
    Preserves exact original bytes when no orientation transposition is needed.
    """
    if not raw_bytes:
        raise ValueError("Uploaded image file is empty.")
    if len(raw_bytes) > settings.MAX_IMAGE_SIZE_BYTES:
        raise ValueError(f"Image exceeds maximum allowed size of {settings.MAX_IMAGE_SIZE_BYTES // (1024 * 1024)} MB.")

    try:
        with Image.open(BytesIO(raw_bytes)) as verify_img:
            fmt = (verify_img.format or "").upper()
            verify_img.verify()
    except (UnidentifiedImageError, Exception) as exc:
        raise ValueError(f"Invalid or corrupted image file: {exc}")

    if fmt not in _FORMAT_TO_MIME_AND_EXT:
        raise ValueError("Unsupported image content. Only JPG, JPEG, PNG, and WEBP images are supported.")

    mime_type, ext = _FORMAT_TO_MIME_AND_EXT[fmt]

    # Check EXIF orientation without decoding/re-encoding unless orientation != 1
    with Image.open(BytesIO(raw_bytes)) as img:
        exif = img.getexif()
        orientation = exif.get(274, 1) if exif else 1
        if orientation in (1, None):
            return raw_bytes, mime_type, ext, False

        transposed = ImageOps.exif_transpose(img)
        out = BytesIO()
        if fmt == "JPEG":
            if transposed.mode not in ("RGB", "L"):
                transposed = transposed.convert("RGB")
            transposed.save(out, format="JPEG", quality=95, subsampling=0)
        elif fmt == "PNG":
            transposed.save(out, format="PNG", optimize=True)
        elif fmt == "WEBP":
            transposed.save(out, format="WEBP", quality=95, method=6)
        return out.getvalue(), mime_type, ext, True


def get_user_upload_dir(user_key: str) -> Path:
    """Return the user-scoped local fallback directory inside UPLOAD_DIR."""
    user_dir = (settings.UPLOAD_DIR / sanitize_user_segment(user_key)).resolve()
    base_dir = settings.UPLOAD_DIR.resolve()
    if user_dir != base_dir and base_dir not in user_dir.parents:
        raise ValueError("Invalid upload directory scope")
    user_dir.mkdir(parents=True, exist_ok=True)
    return user_dir


def resolve_user_upload_path(user_key: str, filename: str) -> Path:
    """Resolve a sanitized filename safely inside the user's local directory."""
    safe_name = sanitize_filename(filename)
    if not safe_name:
        raise ValueError("Invalid filename")
    user_dir = get_user_upload_dir(user_key)
    target = (user_dir / safe_name).resolve()
    if target.parent != user_dir:
        raise ValueError("Path traversal attempt blocked")
    return target
