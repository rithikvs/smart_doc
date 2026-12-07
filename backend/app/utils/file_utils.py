from io import BytesIO
import mimetypes
from pathlib import Path
import re
from typing import Tuple
import zipfile

from docx import Document as DocxDocument
import pymupdf as fitz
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

_CANONICAL_MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

_EXT_FROM_MIME = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "text/plain": ".txt",
    "text/csv": ".csv",
    "application/csv": ".csv",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components cleanly while keeping spaces and Unicode."""
    base = Path(filename or "").name.strip().replace("\x00", "")
    cleaned = re.sub(r"[\\/]+", "_", base)
    cleaned = cleaned.lstrip(".")
    return cleaned[:240]


def infer_extension(filename: str, content_type: str | None = None) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext:
        return ext
    ctype = (content_type or "").split(";")[0].strip().lower()
    return _EXT_FROM_MIME.get(ctype, "")


def canonical_mime_for_extension(ext: str) -> str:
    return _CANONICAL_MIME_BY_EXT.get(ext.lower(), "application/octet-stream")


def is_executable_filename(filename: str) -> bool:
    return Path(filename).suffix.lower() in _BLOCKED_EXECUTABLE_EXTENSIONS


def is_pdf_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in settings.PDF_EXTENSIONS


def is_image_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in settings.IMAGE_EXTENSIONS


def is_docx_file(filename: str) -> bool:
    return Path(filename).suffix.lower() == ".docx"


def is_txt_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in {".txt", ".csv"}


def is_csv_file(filename: str) -> bool:
    return Path(filename).suffix.lower() == ".csv"


def is_allowed_file(filename: str) -> bool:
    if not filename or is_executable_filename(filename):
        return False
    return Path(filename).suffix.lower() in settings.ALLOWED_EXTENSIONS


def max_size_for_filename(filename: str) -> int:
    if is_allowed_file(filename):
        return settings.max_upload_size_bytes
    raise ValueError("Unsupported file type.")


def detect_media_type(filename: str, raw_head: bytes | None = None) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext in _CANONICAL_MIME_BY_EXT:
        return _CANONICAL_MIME_BY_EXT[ext]

    if raw_head:
        if raw_head.lstrip().startswith(b"%PDF-"):
            return "application/pdf"
        if raw_head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if raw_head.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if raw_head[:4] == b"RIFF" and raw_head[8:12] == b"WEBP":
            return "image/webp"

    guessed, _ = mimetypes.guess_type(filename or "")
    return guessed or "application/octet-stream"


def validate_pdf_path(pdf_path: Path) -> Tuple[int, str]:
    size = pdf_path.stat().st_size
    if size <= 0:
        raise ValueError("Uploaded PDF file is empty.")
    if size > settings.max_upload_size_bytes:
        raise ValueError(
            f"PDF exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    with pdf_path.open("rb") as fh:
        head = fh.read(1024)
    if b"%PDF-" not in head:
        raise ValueError("Invalid file content: file is not a valid PDF document.")

    try:
        with fitz.open(str(pdf_path)) as pdf_doc:
            if getattr(pdf_doc, "needs_pass", False):
                raise ValueError(
                    "Encrypted PDFs requiring a password cannot be processed. Please unlock the PDF first."
                )
            page_count = pdf_doc.page_count
            if page_count <= 0:
                raise ValueError("Corrupted or empty PDF (0 pages).")
            return page_count, "application/pdf"
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Corrupted or unreadable PDF file: {exc}")


def validate_docx_path(docx_path: Path) -> Tuple[int, str]:
    size = docx_path.stat().st_size
    if size <= 0:
        raise ValueError("Uploaded DOCX file is empty.")
    if size > settings.max_upload_size_bytes:
        raise ValueError(
            f"DOCX exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )
    if not zipfile.is_zipfile(docx_path):
        raise ValueError("Invalid file content: file is not a valid DOCX archive.")
    try:
        doc = DocxDocument(str(docx_path))
        if (len(doc.paragraphs) + len(doc.tables)) == 0:
            raise ValueError("DOCX document contains no readable paragraphs or tables.")
        return 1, canonical_mime_for_extension(".docx")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Corrupted or unreadable DOCX file: {exc}")


def validate_text_path(txt_path: Path, ext: str = ".txt") -> Tuple[int, str]:
    size = txt_path.stat().st_size
    if size <= 0:
        raise ValueError("Uploaded file is empty.")
    if size > settings.max_upload_size_bytes:
        raise ValueError(
            f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )
    raw = txt_path.read_bytes()
    if b"\x00" in raw[:4096]:
        raise ValueError("Invalid text file: binary content detected.")
    for encoding in ("utf-8", "utf-16", "latin-1"):
        try:
            text = raw.decode(encoding)
            if text.strip():
                mime = "text/csv" if ext.lower() == ".csv" else "text/plain"
                return 1, mime
            raise ValueError("Uploaded file contains only whitespace.")
        except UnicodeDecodeError:
            continue
    raise ValueError("Unable to decode text file.")


def validate_and_normalize_image_bytes(raw_bytes: bytes) -> Tuple[bytes, str, str, bool]:
    """Validate real JPG/JPEG/PNG/WEBP payload and apply EXIF orientation when needed."""
    if not raw_bytes:
        raise ValueError("Uploaded image file is empty.")
    if len(raw_bytes) > settings.max_upload_size_bytes:
        raise ValueError(
            f"Image exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    try:
        with Image.open(BytesIO(raw_bytes)) as verify_img:
            fmt = (verify_img.format or "").upper()
            verify_img.verify()
    except (UnidentifiedImageError, Exception) as exc:
        raise ValueError(f"Invalid or corrupted image file: {exc}")

    if fmt not in _FORMAT_TO_MIME_AND_EXT:
        raise ValueError("Unsupported image content. Only JPG, JPEG, PNG, and WEBP images are supported.")

    mime_type, ext = _FORMAT_TO_MIME_AND_EXT[fmt]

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


def prepare_image_for_vision(raw_bytes: bytes, media_type: str, max_dim: int = 2048) -> Tuple[bytes, str]:
    """Resize huge mobile photos cleanly before Gemini Vision requests without touching stored originals."""
    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            w, h = img.size
            if max(w, h) <= max_dim and len(raw_bytes) <= 4 * 1024 * 1024:
                return raw_bytes, media_type
            resized = ImageOps.exif_transpose(img)
            resized.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            out = BytesIO()
            if resized.mode in ("RGBA", "LA", "P"):
                resized.save(out, format="PNG", optimize=True)
                return out.getvalue(), "image/png"
            if resized.mode not in ("RGB", "L"):
                resized = resized.convert("RGB")
            resized.save(out, format="JPEG", quality=88)
            return out.getvalue(), "image/jpeg"
    except Exception:
        return raw_bytes, media_type
