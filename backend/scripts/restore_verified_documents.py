"""Restore verified user-owned uploads and rebuild user-scoped ChromaDB embeddings.

- Copies ONLY verified files mapped to a valid (user_id, firebase_uid) in DB into
  UPLOAD_DIR/<firebase_uid>/<filename>.
- Preserves any ambiguous legacy unowned files into a quarantine review folder
  without assigning ownership or exposing them in ChromaDB.
- Rebuilds ChromaDB chunks only for verified owned documents that are not yet indexed.
"""

import argparse
import os
import shutil
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def main():
    parser = argparse.ArgumentParser(description="Restore verified user uploads & rebuild ChromaDB safely.")
    parser.add_argument("--source-uploads", required=True, help="Backup uploads folder (e.g. backups/.../uploads)")
    parser.add_argument("--target-db", default=None, help="Target PostgreSQL DATABASE_URL (defaults to env DATABASE_URL)")
    parser.add_argument("--target-upload-dir", default=None, help="Target UPLOAD_DIR (defaults to env UPLOAD_DIR)")
    parser.add_argument("--target-chroma-dir", default=None, help="Target CHROMA_DIR (defaults to env CHROMA_DIR)")
    parser.add_argument("--legacy-review-dir", default=None, help="Optional quarantine directory for unowned legacy PDFs")
    parser.add_argument("--apply", action="store_true", help="Perform file copies and ChromaDB indexing (omit for dry-run)")
    args = parser.parse_args()

    if args.target_upload_dir:
        os.environ["UPLOAD_DIR"] = args.target_upload_dir
    if args.target_chroma_dir:
        os.environ["CHROMA_DIR"] = args.target_chroma_dir
    if args.target_db:
        os.environ["DATABASE_URL"] = args.target_db

    from app.core.config import settings  # noqa: E402
    from app.models.db_models import Document, User  # noqa: E402
    from app.utils.file_utils import resolve_user_upload_path  # noqa: E402

    source_uploads = Path(args.source_uploads).resolve()
    if not source_uploads.exists():
        raise SystemExit(f"Source uploads directory not found: {source_uploads}")

    engine_kwargs = {"pool_pre_ping": True}
    if settings.DATABASE_URL.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(settings.DATABASE_URL, **engine_kwargs)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    db = SessionLocal()
    try:
        rows = (
            db.query(Document, User)
            .join(User, Document.user_id == User.id)
            .all()
        )
        print(f"Found {len(rows)} verified user-owned documents in target database.")

        verified_rel_paths = set()
        for doc, user in rows:
            candidate = source_uploads / user.firebase_uid / doc.filename
            if not candidate.exists():
                print(f"[MISSING BACKUP FILE] doc_id={doc.id} user={user.email} expected={candidate}")
                continue
            verified_rel_paths.add(candidate.resolve())
            dest_path = resolve_user_upload_path(user.firebase_uid, doc.filename)
            print(f"[VERIFIED] {doc.filename} -> {dest_path} (owner={user.email}, uid={user.firebase_uid})")
            if args.apply:
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                if not dest_path.exists():
                    shutil.copy2(candidate, dest_path)

                from app.services.document_processor import get_document_processor  # noqa: E402
                processor = get_document_processor()
                existing_vectors = processor.collection.get(
                    where={"$and": [{"user_id": {"$eq": user.id}}, {"document_id": {"$eq": doc.id}}]},
                    include=[],
                )
                if existing_vectors.get("ids"):
                    print(f"  ChromaDB already indexed {len(existing_vectors['ids'])} chunks for doc_id={doc.id}")
                else:
                    processor.process_document(
                        file_path=dest_path,
                        filename=doc.filename,
                        user_id=user.id,
                        firebase_uid=user.firebase_uid,
                        document_id=doc.id,
                    )
                    print(f"  Indexed verified document in ChromaDB under user_id={user.id}")

        # Quarantine / report unowned legacy files cleanly
        legacy_files = [
            p for p in sorted(source_uploads.rglob("*"))
            if p.is_file() and p.name != ".gitkeep" and p.resolve() not in verified_rel_paths
        ]
        print(f"Unowned/ambiguous legacy files isolated ({len(legacy_files)}):")
        for lf in legacy_files:
            rel = lf.relative_to(source_uploads)
            print(f"  [UNOWNED LEGACY] {rel} ({lf.stat().st_size} bytes) — NOT assigned to any user")
            if args.apply and args.legacy_review_dir:
                q_dest = Path(args.legacy_review_dir) / rel
                q_dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(lf, q_dest)
    finally:
        db.close()


if __name__ == "__main__":
    main()
