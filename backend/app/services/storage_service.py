import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import settings

logger = logging.getLogger(__name__)


def _safe_uid_segment(firebase_uid: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", (firebase_uid or "").strip())
    if not cleaned:
        raise ValueError("Authenticated firebase_uid is required.")
    return cleaned


class NeonStorageService:
    """S3-compatible private cloud storage wrapper for Neon Object Storage (SigV4 + path-style)."""

    def __init__(self) -> None:
        self._client = None

    @property
    def bucket(self) -> str:
        return settings.NEON_STORAGE_BUCKET

    def is_configured(self) -> bool:
        return bool(
            settings.AWS_ENDPOINT_URL_S3
            and settings.AWS_ACCESS_KEY_ID
            and settings.AWS_SECRET_ACCESS_KEY
            and settings.NEON_STORAGE_BUCKET
        )

    @property
    def client(self):
        if self._client is None:
            if not self.is_configured():
                raise RuntimeError(
                    "Neon Object Storage credentials are missing "
                    "(AWS_ENDPOINT_URL_S3, AWS_REGION, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY)."
                )
            self._client = boto3.client(
                "s3",
                endpoint_url=settings.AWS_ENDPOINT_URL_S3,
                region_name=settings.AWS_REGION,
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                ),
            )
        return self._client

    def build_object_key(
        self,
        firebase_uid: str,
        doc_id: str,
        document_type: str,
        extension: str,
        derived_name: Optional[str] = None,
    ) -> str:
        """Build a strict, server-controlled, randomized user-scoped storage key."""
        uid_seg = _safe_uid_segment(firebase_uid)
        clean_id = re.sub(r"[^A-Za-z0-9-]", "", doc_id)
        if not clean_id:
            raise ValueError("Invalid document ID")

        if derived_name:
            safe_derived = re.sub(r"[^A-Za-z0-9._-]", "_", Path(derived_name).name)
            return f"users/{uid_seg}/derived/{clean_id}/{safe_derived}"

        ext = extension.lower().lstrip(".")
        if document_type == "pdf":
            return f"users/{uid_seg}/pdfs/{clean_id}.pdf"
        if document_type == "image":
            if ext not in ("jpg", "jpeg", "png", "webp"):
                raise ValueError(f"Unsupported image extension: {ext}")
            return f"users/{uid_seg}/images/{clean_id}.{ext}"
        raise ValueError(f"Unsupported document_type: {document_type}")

    def ensure_cors_policy(self, allowed_origins: Optional[List[str]] = None) -> None:
        """Restrict bucket CORS to trusted frontend origins only (no wildcard)."""
        base_origins = allowed_origins or settings.cors_origins
        if not settings.IS_PRODUCTION:
            extra_dev = [
                "http://localhost:3000",
                "http://localhost:3001",
                "http://127.0.0.1:3000",
                "http://127.0.0.1:3001",
            ]
            base_origins = list(dict.fromkeys([*base_origins, *extra_dev]))
        origins = [
            o.strip().rstrip("/")
            for o in base_origins
            if o and o != "*"
        ]
        if not origins:
            return
        self.client.put_bucket_cors(
            Bucket=self.bucket,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedOrigins": origins,
                        "AllowedMethods": ["GET", "PUT", "HEAD"],
                        "AllowedHeaders": ["*"],
                        "ExposeHeaders": ["ETag", "Content-Length", "Content-Type"],
                        "MaxAgeSeconds": 3600,
                    }
                ]
            },
        )

    def generate_presigned_upload(
        self,
        object_key: str,
        content_type: str,
        expires_in: Optional[int] = None,
    ) -> str:
        ttl = expires_in or settings.PRESIGNED_URL_TTL_SECONDS
        return self.client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket,
                "Key": object_key,
                "ContentType": content_type,
            },
            ExpiresIn=ttl,
        )

    def generate_presigned_download(
        self,
        object_key: str,
        filename: str,
        content_type: Optional[str] = None,
        download: bool = False,
        expires_in: Optional[int] = None,
    ) -> str:
        ttl = expires_in or settings.PRESIGNED_URL_TTL_SECONDS
        ascii_name = filename.encode("ascii", "ignore").decode("ascii").replace('"', "_") or "document"
        utf8_name = quote(filename, safe="")
        disp_type = "attachment" if download else "inline"
        params: Dict[str, Any] = {
            "Bucket": self.bucket,
            "Key": object_key,
            "ResponseContentDisposition": f'{disp_type}; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}',
        }
        if content_type:
            params["ResponseContentType"] = content_type
        return self.client.generate_presigned_url("get_object", Params=params, ExpiresIn=ttl)

    def head_object(self, object_key: str) -> Optional[Dict[str, Any]]:
        try:
            return self.client.head_object(Bucket=self.bucket, Key=object_key)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in ("404", "NoSuchKey", "NotFound"):
                return None
            raise

    def get_object_bytes(self, object_key: str) -> bytes:
        resp = self.client.get_object(Bucket=self.bucket, Key=object_key)
        return resp["Body"].read()

    def put_object_bytes(self, object_key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )

    def delete_object(self, object_key: str) -> None:
        if not object_key:
            return
        try:
            self.client.delete_object(Bucket=self.bucket, Key=object_key)
        except Exception as exc:
            logger.warning("Object delete warning for key=%s: %s", object_key, exc)

    def delete_prefix(self, prefix: str) -> None:
        if not prefix:
            return
        try:
            paginator = self.client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                objs = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
                if objs:
                    self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": objs})
        except Exception as exc:
            logger.warning("Prefix delete warning for prefix=%s: %s", prefix, exc)


storage_service = NeonStorageService()


def get_storage_service() -> NeonStorageService:
    return storage_service
