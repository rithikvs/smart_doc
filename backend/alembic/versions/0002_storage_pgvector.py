"""add neon object storage metadata and pgvector chunks

Revision ID: 0002_storage_pgvector
Revises: 0001_initial_schema
Create Date: 2026-12-06

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision: str = "0002_storage_pgvector"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    if is_pg:
        op.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))

    inspector = sa.inspect(bind)
    existing_doc_cols = {c["name"] for c in inspector.get_columns("documents")}

    new_cols = [
        ("object_key", sa.Column("object_key", sa.Text(), nullable=True)),
        ("storage_bucket", sa.Column("storage_bucket", sa.String(length=128), nullable=True)),
        ("document_type", sa.Column("document_type", sa.String(length=16), nullable=False, server_default="pdf")),
        ("extraction_status", sa.Column("extraction_status", sa.String(length=32), nullable=False, server_default="completed")),
        ("indexing_status", sa.Column("indexing_status", sa.String(length=32), nullable=False, server_default="completed")),
        ("processing_error", sa.Column("processing_error", sa.Text(), nullable=True)),
        ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)),
    ]
    for col_name, col_def in new_cols:
        if col_name not in existing_doc_cols:
            op.add_column("documents", col_def)

    existing_tables = set(inspector.get_table_names())
    if "document_chunks" not in existing_tables:
        emb_col = Vector(384) if is_pg else sa.JSON()
        op.create_table(
            "document_chunks",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("document_id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("firebase_uid", sa.String(length=128), nullable=False),
            sa.Column("filename", sa.String(length=512), nullable=False),
            sa.Column("chunk_index", sa.Integer(), nullable=False),
            sa.Column("page_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("total_pages", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("embedding", emb_col, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"], unique=False)
        op.create_index("ix_document_chunks_user_id", "document_chunks", ["user_id"], unique=False)
        op.create_index("ix_document_chunks_firebase_uid", "document_chunks", ["firebase_uid"], unique=False)
        op.create_index("ix_document_chunks_user_doc", "document_chunks", ["user_id", "document_id"], unique=False)
        if is_pg:
            op.execute(
                sa.text(
                    "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_cosine "
                    "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    inspector = sa.inspect(bind)
    if "document_chunks" in set(inspector.get_table_names()):
        if is_pg:
            op.execute(sa.text("DROP INDEX IF EXISTS ix_document_chunks_embedding_cosine"))
        op.drop_index("ix_document_chunks_user_doc", table_name="document_chunks")
        op.drop_index("ix_document_chunks_firebase_uid", table_name="document_chunks")
        op.drop_index("ix_document_chunks_user_id", table_name="document_chunks")
        op.drop_index("ix_document_chunks_document_id", table_name="document_chunks")
        op.drop_table("document_chunks")

    existing_doc_cols = {c["name"] for c in inspector.get_columns("documents")}
    for col_name in (
        "updated_at",
        "processing_error",
        "indexing_status",
        "extraction_status",
        "document_type",
        "storage_bucket",
        "object_key",
    ):
        if col_name in existing_doc_cols:
            op.drop_column("documents", col_name)
