"""Non-destructive migration of verified ChromaDB embeddings into Neon pgvector `document_chunks`.

Does NOT delete ChromaDB data or backups. Only migrates chunks whose
`user_id` and `document_id` exist and are owned in the target PostgreSQL database.

Usage (dry-run):
  python scripts/migrate_chroma_to_pgvector.py --chroma-dir ./chroma_db
Apply:
  python scripts/migrate_chroma_to_pgvector.py --chroma-dir ./chroma_db --apply
"""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

import chromadb

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402
from app.db.database import SessionLocal  # noqa: E402
from app.models.db_models import Document, DocumentChunk, User  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Safely migrate verified ChromaDB embeddings into Neon pgvector.")
    parser.add_argument("--chroma-dir", default=str(settings.CHROMA_DIR), help="Source ChromaDB directory")
    parser.add_argument("--apply", action="store_true", help="Write verified chunks into PostgreSQL (omit for dry-run)")
    args = parser.parse_args()

    chroma_path = Path(args.chroma_dir).resolve()
    if not chroma_path.exists():
        raise SystemExit(f"ChromaDB directory not found: {chroma_path}")

    client = chromadb.PersistentClient(path=str(chroma_path))
    collection = client.get_or_create_collection(name="documents")
    payload = collection.get(include=["embeddings", "metadatas", "documents"])

    ids = payload.get("ids") or []
    embeddings = payload.get("embeddings")
    metadatas = payload.get("metadatas") or []
    documents = payload.get("documents") or []

    print(f"ChromaDB ({chroma_path}) total chunks: {len(ids)}")

    db = SessionLocal()
    try:
        valid_docs = {
            (d.id, d.user_id): (d.filename, u.firebase_uid)
            for d, u in db.query(Document, User).join(User, Document.user_id == User.id).all()
        }
        existing_chunk_ids = {row[0] for row in db.query(DocumentChunk.id).all()}

        migrated = 0
        skipped_existing = 0
        skipped_unverified = 0

        for idx, cid in enumerate(ids):
            if cid in existing_chunk_ids:
                skipped_existing += 1
                continue
            meta = metadatas[idx] if idx < len(metadatas) and metadatas[idx] else {}
            doc_id = meta.get("document_id")
            user_id = meta.get("user_id")
            if (doc_id, user_id) not in valid_docs:
                skipped_unverified += 1
                continue

            filename, fb_uid = valid_docs[(doc_id, user_id)]
            vec = list(embeddings[idx]) if embeddings is not None else None
            text = documents[idx] if idx < len(documents) else ""
            if not vec or len(vec) != 384 or not text:
                skipped_unverified += 1
                continue

            if args.apply:
                db.add(
                    DocumentChunk(
                        id=cid,
                        document_id=doc_id,
                        user_id=user_id,
                        firebase_uid=fb_uid,
                        filename=filename,
                        chunk_index=int(meta.get("chunk_index", 0) or 0),
                        page_number=int(meta.get("page_number", 1) or 1),
                        total_pages=int(meta.get("total_pages", 1) or 1),
                        content=text,
                        embedding=[float(x) for x in vec],
                        created_at=datetime.now(timezone.utc),
                    )
                )
            migrated += 1

        if args.apply:
            db.commit()
            print(f"APPLIED: migrated={migrated}, skipped_existing={skipped_existing}, skipped_unverified={skipped_unverified}")
        else:
            print(f"DRY-RUN: would_migrate={migrated}, skipped_existing={skipped_existing}, skipped_unverified={skipped_unverified}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
