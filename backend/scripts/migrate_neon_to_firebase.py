"""Optional one-time legacy migration utility: Neon PostgreSQL/S3 + local uploads -> Firebase.

This script is isolated from production runtime dependencies. It requires legacy packages
(`sqlalchemy`, `psycopg2-binary`, `boto3`) ONLY if migrating from a legacy Neon database/S3 bucket.
It NEVER modifies or deletes existing Neon data, S3 objects, or local backups.

Usage (dry-run by default):
  python backend/scripts/migrate_neon_to_firebase.py

Apply migration:
  python backend/scripts/migrate_neon_to_firebase.py --apply
"""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import tempfile

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(PROJECT_ROOT / ".env.local", override=False)

from app.core.firebase import init_firebase, get_firestore_client  # noqa: E402
from app.services.document_processor import get_document_processor  # noqa: E402
from app.services.storage_service import storage_service  # noqa: E402
from app.repositories.firestore_repo import firestore_repo  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Optional non-destructive migration from Neon to Firebase.")
    parser.add_argument("--apply", action="store_true", help="Write records/files to Firebase (omit for dry-run)")
    parser.add_argument("--skip-reembed", action="store_true", help="Copy files/metadata only without rebuilding Gemini vectors")
    args = parser.parse_args()

    try:
        from sqlalchemy import create_engine, text
    except ImportError as exc:
        raise SystemExit(
            "sqlalchemy is required only to run this optional legacy migration script "
            f"(install temporarily in a separate env if needed): {exc}"
        )

    db_url = os.getenv("DATABASE_URL") or os.getenv("DATABASE_URL_UNPOOLED")
    if not db_url:
        raise SystemExit("DATABASE_URL is not set; nothing to migrate.")

    if args.apply:
        if not init_firebase():
            raise SystemExit("Firebase Admin initialization failed. Configure FIREBASE_SERVICE_ACCOUNT_JSON or FIREBASE_CREDENTIALS_PATH.")
        get_firestore_client()

    s3_client = None
    s3_bucket = os.getenv("NEON_STORAGE_BUCKET", "aazhi-user-files")
    if os.getenv("AWS_ENDPOINT_URL_S3") and os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY"):
        try:
            import boto3
            from botocore.config import Config
            s3_client = boto3.client(
                "s3",
                endpoint_url=os.getenv("AWS_ENDPOINT_URL_S3"),
                region_name=os.getenv("AWS_REGION", "us-east-2"),
                aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
                aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
                config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            )
        except Exception as exc:
            print(f"Warning: Neon S3 client skipped: {exc}")

    engine = create_engine(db_url)
    with engine.connect() as conn:
        users = conn.execute(text("SELECT id, firebase_uid, email, display_name, photo_url, created_at FROM users")).mappings().all()
        documents = conn.execute(text("SELECT * FROM documents")).mappings().all()
        conversations = conn.execute(text("SELECT * FROM conversations")).mappings().all()
        messages = conn.execute(text("SELECT * FROM messages")).mappings().all()

    uid_by_legacy_user_id = {u["id"]: u["firebase_uid"] for u in users}
    conv_owner_by_id = {c["id"]: uid_by_legacy_user_id.get(c["user_id"]) for c in conversations}

    print("=== Neon -> Firebase Migration Report ===")
    print(f"Mode: {'APPLY' if args.apply else 'DRY-RUN'}")
    print(f"Legacy users found:         {len(users)}")
    print(f"Legacy documents found:     {len(documents)}")
    print(f"Legacy conversations found: {len(conversations)}")
    print(f"Legacy messages found:      {len(messages)}")

    if not args.apply:
        for d in documents:
            uid = uid_by_legacy_user_id.get(d["user_id"], "UNKNOWN")
            print(f"  [DRY-RUN] Document {d['id']} ({d['filename']}) -> owner={uid}, key={d.get('object_key') or d.get('storage_path')}")
        print("Dry-run complete. Re-run with --apply to migrate.")
        return

    db = get_firestore_client()
    processor = get_document_processor()

    for u in users:
        firestore_repo.upsert_user_from_claims(
            uid=u["firebase_uid"],
            email=u["email"],
            display_name=u["display_name"],
            photo_url=u["photo_url"],
            email_verified=True,
            sign_in_provider=None,
        )

    migrated_docs = 0
    for d in documents:
        uid = uid_by_legacy_user_id.get(d["user_id"])
        if not uid:
            continue
        raw_bytes = None
        if d.get("object_key") and s3_client:
            try:
                raw_bytes = s3_client.get_object(Bucket=s3_bucket, Key=d["object_key"])["Body"].read()
            except Exception as exc:
                print(f"  Warning: could not fetch S3 object {d['object_key']}: {exc}")
        elif d.get("storage_path") and Path(d["storage_path"]).exists():
            raw_bytes = Path(d["storage_path"]).read_bytes()

        ext = Path(d["filename"]).suffix.lower().lstrip(".") or (d.get("document_type") or "pdf")
        appwrite_file_id = storage_service.new_file_id()
        storage_meta = None
        if raw_bytes:
            with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as tf:
                tf.write(raw_bytes)
                tmp_path = Path(tf.name)
            try:
                storage_meta = storage_service.upload_from_path(
                    local_path=tmp_path,
                    storage_filename=d["filename"],
                    mime_type=d.get("content_type") or "application/octet-stream",
                    file_id=appwrite_file_id,
                )
            finally:
                tmp_path.unlink(missing_ok=True)

        firestore_repo.create_document(
            uid,
            {
                "id": d["id"],
                "filename": d["filename"],
                "original_filename": d["filename"],
                "storage_provider": "appwrite",
                "appwrite_file_id": storage_meta["appwrite_file_id"] if storage_meta else None,
                "appwrite_bucket_id": storage_meta["appwrite_bucket_id"] if storage_meta else None,
                "storage_path": (
                    f"appwrite://{storage_meta['appwrite_bucket_id']}/{storage_meta['appwrite_file_id']}"
                    if storage_meta
                    else None
                ),
                "content_type": d.get("content_type") or "application/octet-stream",
                "file_size": d.get("file_size") or (len(raw_bytes) if raw_bytes else 0),
                "page_count": d.get("total_pages") or 1,
                "document_type": d.get("document_type") or "pdf",
                "status": "queued" if raw_bytes else "failed",
                "processing_progress": 10 if raw_bytes else 0,
                "extraction_status": "pending",
                "indexing_status": "pending",
                "error_message": None if raw_bytes else "Source binary file missing during migration.",
                "attempt_count": 0,
            },
        )
        if raw_bytes and not args.skip_reembed:
            processor.process_stored_document(uid, d["id"])
        migrated_docs += 1

    for c in conversations:
        uid = uid_by_legacy_user_id.get(c["user_id"])
        if not uid:
            continue
        db.collection("users").document(uid).collection("chats").document(c["id"]).set(
            {
                "id": c["id"],
                "user_id": uid,
                "title": c["title"],
                "document_id": c["document_id"],
                "message_count": 0,
                "created_at": c["created_at"] or datetime.now(timezone.utc),
                "updated_at": c["updated_at"] or datetime.now(timezone.utc),
            },
            merge=True,
        )

    for m in messages:
        uid = conv_owner_by_id.get(m["conversation_id"])
        if not uid:
            continue
        firestore_repo.save_message(
            uid=uid,
            chat_id=m["conversation_id"],
            role=m["role"],
            content=m["content"],
            sources=m.get("sources") or [],
            document_id=m.get("document_id"),
            document_filename=m.get("document_filename"),
            duration=m.get("duration"),
            is_error=bool(m.get("is_error")),
            message_id=m["id"],
        )

    print(f"Migration complete: migrated_documents={migrated_docs}, users={len(users)}, chats={len(conversations)}, messages={len(messages)}")


if __name__ == "__main__":
    main()
