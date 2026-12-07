import logging
import os
from pathlib import Path
import tempfile
import threading
import time
from typing import Any, Dict, Iterator, Optional
import uuid

from appwrite.client import Client
from appwrite.exception import AppwriteException
from appwrite.input_file import InputFile
from appwrite.services.storage import Storage

from app.core.config import settings

logger = logging.getLogger(__name__)


class AppwriteStorageError(RuntimeError):
    """Base error for Appwrite Cloud Storage operations."""


class StorageQuotaError(AppwriteStorageError):
    """Raised when Appwrite storage quota or file limit is exceeded."""


class StoragePermissionError(AppwriteStorageError):
    """Raised when Appwrite rejects credentials or lacks bucket permissions."""


class StorageNotFoundError(AppwriteStorageError):
    """Raised when a requested Appwrite file or bucket does not exist."""


class StorageConnectionError(AppwriteStorageError):
    """Raised on Appwrite network timeouts or transient upstream outages."""


def _is_transient_appwrite_exception(exc: AppwriteException) -> bool:
    code = getattr(exc, "code", 0) or 0
    return code >= 500 or code == 429 or code == 0


def _translate_appwrite_exception(exc: AppwriteException, action: str) -> AppwriteStorageError:
    code = getattr(exc, "code", 0) or 0
    etype = str(getattr(exc, "type", "") or "").lower()
    msg = str(exc)
    if code == 404 or "not_found" in etype:
        return StorageNotFoundError(f"Stored file not found during {action}.")
    if code in (401, 403) or "unauthorized" in etype or "scope" in etype:
        return StoragePermissionError(
            f"Appwrite storage permission denied during {action}. Verify API key scopes (files.read, files.write, buckets.read)."
        )
    if code == 413 or "storage_limit" in etype or "quota" in msg.lower() or "size" in etype:
        return StorageQuotaError("Appwrite storage quota or maximum file size limit reached.")
    if _is_transient_appwrite_exception(exc):
        return StorageConnectionError(f"Appwrite storage service temporarily unavailable during {action}.")
    return AppwriteStorageError(f"Appwrite storage error during {action}: {msg}")


class AppwriteStorageService:
    """Private Appwrite Storage service strictly invoked server-side after Firebase ownership checks."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._client: Optional[Client] = None
        self._storage: Optional[Storage] = None
        self._client_sig: Optional[tuple[str, str, str]] = None

    @property
    def provider_name(self) -> str:
        return "appwrite"

    @property
    def bucket_id(self) -> str:
        return settings.normalized_appwrite_bucket_id

    def is_configured(self) -> bool:
        return bool(
            settings.STORAGE_PROVIDER.lower() == "appwrite"
            and settings.normalized_appwrite_endpoint
            and settings.normalized_appwrite_project_id
            and settings.normalized_appwrite_api_key
            and settings.normalized_appwrite_bucket_id
        )

    def _get_storage(self) -> Storage:
        if not self.is_configured():
            raise AppwriteStorageError(
                "Appwrite storage is not configured (APPWRITE_ENDPOINT, APPWRITE_PROJECT_ID, APPWRITE_API_KEY, APPWRITE_BUCKET_ID)."
            )
        sig = (
            settings.normalized_appwrite_endpoint,
            settings.normalized_appwrite_project_id,
            settings.normalized_appwrite_api_key,
        )
        with self._lock:
            if self._storage is None or self._client_sig != sig:
                client = Client()
                client.set_endpoint(sig[0])
                client.set_project(sig[1])
                client.set_key(sig[2])
                self._client = client
                self._storage = Storage(client)
                self._client_sig = sig
            return self._storage

    @staticmethod
    def new_file_id() -> str:
        """Generate a globally unique Appwrite-compliant file ID (<= 36 chars, alphanumeric)."""
        return f"doc_{uuid.uuid4().hex[:28]}"

    def check_bucket_health(self) -> Dict[str, Any]:
        """Verify live Appwrite project + private bucket connectivity for readiness probes."""
        storage = self._get_storage()
        try:
            bucket = storage.get_bucket(self.bucket_id)
            enabled = bool(getattr(bucket, "enabled", True))
            perms = list(getattr(bucket, "permissions", []) or [])
            has_public_perm = any("any" in str(p).lower() or "guests" in str(p).lower() for p in perms)
            return {
                "reachable": True,
                "bucket_id": self.bucket_id,
                "enabled": enabled,
                "private": not has_public_perm,
                "max_file_size": getattr(bucket, "maximumfilesize", None),
            }
        except AppwriteException as exc:
            raise _translate_appwrite_exception(exc, "bucket health check") from exc
        except Exception as exc:
            raise StorageConnectionError(f"Failed to reach Appwrite Storage: {exc}") from exc

    def upload_from_path(
        self,
        local_path: Path,
        storage_filename: str,
        mime_type: Optional[str] = None,
        file_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Upload a local temporary file privately to Appwrite Storage with bounded retries."""
        storage = self._get_storage()
        target_id = file_id or self.new_file_id()
        last_exc: Optional[Exception] = None

        for attempt in range(3):
            try:
                input_file = InputFile.from_path(str(local_path))
                if storage_filename:
                    input_file.filename = storage_filename
                if mime_type:
                    input_file.mime_type = mime_type

                # Pass permissions=None so bucket-level private permissions apply (no public access)
                created = storage.create_file(
                    bucket_id=self.bucket_id,
                    file_id=target_id,
                    file=input_file,
                    permissions=None,
                )
                return {
                    "appwrite_file_id": getattr(created, "id", target_id),
                    "appwrite_bucket_id": getattr(created, "bucketid", self.bucket_id) or self.bucket_id,
                    "size_original": getattr(created, "sizeoriginal", None),
                    "mime_type": getattr(created, "mimetype", mime_type),
                }
            except AppwriteException as exc:
                last_exc = exc
                if not _is_transient_appwrite_exception(exc) or attempt == 2:
                    raise _translate_appwrite_exception(exc, "upload") from exc
                time.sleep(0.5 * (2**attempt))
            except Exception as exc:
                last_exc = exc
                if attempt == 2:
                    raise StorageConnectionError(f"Appwrite upload connection error: {exc}") from exc
                time.sleep(0.5 * (2**attempt))

        raise StorageConnectionError(f"Appwrite upload failed: {last_exc}")

    def file_exists(self, file_id: str) -> bool:
        if not file_id:
            return False
        storage = self._get_storage()
        try:
            storage.get_file(self.bucket_id, file_id)
            return True
        except AppwriteException as exc:
            if (getattr(exc, "code", 0) or 0) == 404:
                return False
            raise _translate_appwrite_exception(exc, "existence check") from exc
        except Exception as exc:
            raise StorageConnectionError(f"Appwrite file check error: {exc}") from exc

    def get_file_metadata(self, file_id: str) -> Optional[Dict[str, Any]]:
        storage = self._get_storage()
        try:
            f = storage.get_file(self.bucket_id, file_id)
            return {
                "id": getattr(f, "id", file_id),
                "bucket_id": getattr(f, "bucketid", self.bucket_id),
                "name": getattr(f, "name", None),
                "mime_type": getattr(f, "mimetype", None),
                "size_original": getattr(f, "sizeoriginal", None),
            }
        except AppwriteException as exc:
            if (getattr(exc, "code", 0) or 0) == 404:
                return None
            raise _translate_appwrite_exception(exc, "metadata fetch") from exc

    def download_bytes(self, file_id: str) -> bytes:
        storage = self._get_storage()
        last_exc: Optional[Exception] = None
        for attempt in range(3):
            try:
                data = storage.get_file_download(self.bucket_id, file_id)
                if not isinstance(data, (bytes, bytearray)):
                    return bytes(data)
                return bytes(data)
            except AppwriteException as exc:
                last_exc = exc
                if not _is_transient_appwrite_exception(exc) or attempt == 2:
                    raise _translate_appwrite_exception(exc, "download") from exc
                time.sleep(0.4 * (2**attempt))
            except Exception as exc:
                last_exc = exc
                if attempt == 2:
                    raise StorageConnectionError(f"Appwrite download failed: {exc}") from exc
                time.sleep(0.4 * (2**attempt))
        raise StorageConnectionError(f"Appwrite download failed: {last_exc}")

    def download_to_temp_file(self, file_id: str, suffix: str = "") -> Path:
        """Download file bytes to a temporary file on disk (caller must unlink in finally)."""
        data = self.download_bytes(file_id)
        fd, tmp_name = tempfile.mkstemp(prefix="aazhi_appwrite_", suffix=suffix or "")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            tmp_path.write_bytes(data)
            return tmp_path
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def iter_download_chunks(self, file_id: str, chunk_size: int = 262144) -> Iterator[bytes]:
        data = self.download_bytes(file_id)
        mv = memoryview(data)
        for offset in range(0, len(mv), chunk_size):
            yield bytes(mv[offset : offset + chunk_size])

    def delete_file(self, file_id: str) -> None:
        if not file_id:
            return
        storage = self._get_storage()
        for attempt in range(3):
            try:
                storage.delete_file(self.bucket_id, file_id)
                return
            except AppwriteException as exc:
                if (getattr(exc, "code", 0) or 0) == 404:
                    return
                if not _is_transient_appwrite_exception(exc) or attempt == 2:
                    raise _translate_appwrite_exception(exc, "delete") from exc
                time.sleep(0.4 * (2**attempt))
            except Exception as exc:
                if attempt == 2:
                    raise StorageConnectionError(f"Appwrite delete failed: {exc}") from exc
                time.sleep(0.4 * (2**attempt))


storage_service = AppwriteStorageService()


def get_storage_service() -> AppwriteStorageService:
    return storage_service
