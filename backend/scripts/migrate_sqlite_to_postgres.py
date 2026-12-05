"""Non-destructive, idempotent SQLite -> PostgreSQL migration helper for Aazhi AI.

Usage (dry-run first):
  python scripts/migrate_sqlite_to_postgres.py --sqlite-path smartdoc_local.db

Apply to PostgreSQL:
  DATABASE_URL=postgresql://... python scripts/migrate_sqlite_to_postgres.py --sqlite-path smartdoc_local.db --target-upload-dir /data/uploads --apply
"""

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models.db_models import Conversation, Document, Message, User  # noqa: E402


def parse_dt(value):
    if value is None:
        return datetime.now(timezone.utc)
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)


def resolve_target_url(cli_target: str | None) -> str:
    raw = (cli_target or os.getenv("TARGET_DATABASE_URL") or os.getenv("DATABASE_URL") or "").strip()
    if raw.startswith("postgres://"):
        raw = raw.replace("postgres://", "postgresql://", 1)
    if not raw:
        raise SystemExit("Target database URL is required via --target-db or DATABASE_URL env var.")
    return raw


def normalize_target_storage_path(target_upload_dir: str, firebase_uid: str, filename: str) -> str:
    clean_base = target_upload_dir.rstrip("/\\")
    if clean_base.startswith("/"):
        return str(PurePosixPath(clean_base) / firebase_uid / filename)
    return str(Path(clean_base) / firebase_uid / filename)


def main():
    parser = argparse.ArgumentParser(description="Safely migrate Aazhi AI SQLite backup to PostgreSQL.")
    parser.add_argument("--sqlite-path", required=True, help="Path to source smartdoc_local.db backup")
    parser.add_argument("--target-db", default=None, help="Target PostgreSQL DATABASE_URL (defaults to env DATABASE_URL)")
    parser.add_argument("--target-upload-dir", default="/data/uploads", help="Target UPLOAD_DIR prefix in storage_path")
    parser.add_argument("--apply", action="store_true", help="Commit changes to target DB (omit for dry-run)")
    args = parser.parse_args()

    sqlite_path = Path(args.sqlite_path).resolve()
    if not sqlite_path.exists():
        raise SystemExit(f"Source SQLite database not found: {sqlite_path}")

    target_url = resolve_target_url(args.target_db)
    engine_kwargs = {"pool_pre_ping": True}
    if target_url.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(target_url, **engine_kwargs)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    src = sqlite3.connect(f"file:{sqlite_path.as_posix()}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row

    src_users = src.execute("SELECT * FROM users").fetchall()
    src_docs = src.execute("SELECT * FROM documents").fetchall()
    src_convs = src.execute("SELECT * FROM conversations").fetchall()
    src_msgs = src.execute("SELECT * FROM messages").fetchall()

    print(
        f"Source SQLite ({sqlite_path.name}): users={len(src_users)}, "
        f"documents={len(src_docs)}, conversations={len(src_convs)}, messages={len(src_msgs)}"
    )

    db = SessionLocal()
    try:
        # Inspect target DB state before doing anything (never assume empty)
        for tbl in ("users", "documents", "conversations", "messages"):
            existing_cnt = db.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar()
            print(f"Target existing {tbl}: {existing_cnt} rows")

        user_id_map = {}
        uid_by_src_user = {u["id"]: u["firebase_uid"] for u in src_users}
        stats = {"users_inserted": 0, "users_reused": 0, "docs_inserted": 0, "docs_skipped": 0, "convs_inserted": 0, "convs_skipped": 0, "msgs_inserted": 0, "msgs_skipped": 0}

        # 1. Users (deduplicated strictly by firebase_uid)
        for row in src_users:
            existing_user = db.query(User).filter(User.firebase_uid == row["firebase_uid"]).first()
            if existing_user:
                user_id_map[row["id"]] = existing_user.id
                stats["users_reused"] += 1
            else:
                new_user = User(
                    id=row["id"],
                    firebase_uid=row["firebase_uid"],
                    email=row["email"],
                    display_name=row["display_name"],
                    photo_url=row["photo_url"],
                    created_at=parse_dt(row["created_at"]),
                    updated_at=parse_dt(row["updated_at"]),
                    last_login_at=parse_dt(row["last_login_at"]),
                )
                db.add(new_user)
                user_id_map[row["id"]] = row["id"]
                stats["users_inserted"] += 1

        if args.apply:
            db.flush()

        # 2. Documents (deduplicated by id and (user_id, filename))
        doc_id_map = {}
        for row in src_docs:
            mapped_user_id = user_id_map.get(row["user_id"])
            fb_uid = uid_by_src_user.get(row["user_id"])
            if not mapped_user_id or not fb_uid:
                print(f"Skipping orphan document {row['id']} ({row['filename']}) without valid owner")
                stats["docs_skipped"] += 1
                continue

            existing_doc = (
                db.query(Document)
                .filter(
                    (Document.id == row["id"])
                    | ((Document.user_id == mapped_user_id) & (Document.filename == row["filename"]))
                )
                .first()
            )
            if existing_doc:
                doc_id_map[row["id"]] = existing_doc.id
                stats["docs_skipped"] += 1
                continue

            target_storage_path = normalize_target_storage_path(args.target_upload_dir, fb_uid, row["filename"])
            new_doc = Document(
                id=row["id"],
                user_id=mapped_user_id,
                filename=row["filename"],
                storage_path=target_storage_path,
                file_size=row["file_size"],
                content_type=row["content_type"],
                total_pages=row["total_pages"],
                status=row["status"] or "Ready",
                created_at=parse_dt(row["created_at"]),
            )
            db.add(new_doc)
            doc_id_map[row["id"]] = row["id"]
            stats["docs_inserted"] += 1

        if args.apply:
            db.flush()

        # 3. Conversations
        for row in src_convs:
            mapped_user_id = user_id_map.get(row["user_id"])
            if not mapped_user_id:
                stats["convs_skipped"] += 1
                continue
            if db.query(Conversation).filter(Conversation.id == row["id"]).first():
                stats["convs_skipped"] += 1
                continue
            mapped_doc_id = doc_id_map.get(row["document_id"]) if row["document_id"] else None
            db.add(
                Conversation(
                    id=row["id"],
                    user_id=mapped_user_id,
                    title=row["title"] or "New Conversation",
                    document_id=mapped_doc_id,
                    created_at=parse_dt(row["created_at"]),
                    updated_at=parse_dt(row["updated_at"]),
                )
            )
            stats["convs_inserted"] += 1

        if args.apply:
            db.flush()

        # 4. Messages
        for row in src_msgs:
            if db.query(Message).filter(Message.id == row["id"]).first():
                stats["msgs_skipped"] += 1
                continue
            sources_val = row["sources"]
            if isinstance(sources_val, str):
                try:
                    sources_val = json.loads(sources_val)
                except Exception:
                    sources_val = []
            db.add(
                Message(
                    id=row["id"],
                    conversation_id=row["conversation_id"],
                    role=row["role"],
                    content=row["content"],
                    sources=sources_val or [],
                    document_id=doc_id_map.get(row["document_id"]) if row["document_id"] else row["document_id"],
                    document_filename=row["document_filename"],
                    feedback=row["feedback"],
                    duration=row["duration"],
                    is_error=bool(row["is_error"]),
                    created_at=parse_dt(row["created_at"]),
                )
            )
            stats["msgs_inserted"] += 1

        if args.apply:
            db.commit()
            print("APPLIED MIGRATION SUCCESSFULLY:", stats)
        else:
            db.rollback()
            print("DRY-RUN COMPLETE (NO CHANGES WRITTEN):", stats)
    finally:
        db.close()
        src.close()


if __name__ == "__main__":
    main()
