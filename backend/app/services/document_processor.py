from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import re
from typing import List, Optional, Tuple
import uuid

from sqlalchemy import delete as sa_delete
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import SessionLocal
from app.models.db_models import DocumentChunk
from app.utils.file_utils import detect_media_type, is_image_file

logger = logging.getLogger(__name__)

# PDF Extraction
try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    fitz = None
    PYMUPDF_AVAILABLE = False

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    import chromadb
    CHROMADB_AVAILABLE = True
except ImportError:
    CHROMADB_AVAILABLE = False


class DocumentProcessor:
    def __init__(self):
        self._document_pages = {}
        self.client = None
        self.collection = None

        # Keep ChromaDB only when running local non-PostgreSQL mode (preserves local files/backups)
        if not settings.is_postgres and CHROMADB_AVAILABLE:
            chroma_path = str(settings.CHROMA_DIR)
            try:
                self.client = chromadb.PersistentClient(path=chroma_path)
                self.collection = self.client.get_or_create_collection(name="documents")
            except Exception as exc:
                logger.warning("Local ChromaDB init skipped: %s", exc)

        self.openai_client = None
        if OPENAI_AVAILABLE and settings.OPENAI_API_KEY:
            self.openai_client = OpenAI(api_key=settings.OPENAI_API_KEY)

        self.embedding_model = None
        self._onnx_ef = None
        self._embedding_model_attempted = False

    def _get_local_embedding_model(self):
        """Lazily load lightweight ONNX all-MiniLM-L6-v2 (~196MB RSS) with optional PyTorch fallback."""
        if not self._embedding_model_attempted and not self.openai_client:
            self._embedding_model_attempted = True
            use_torch = os.getenv("USE_TORCH_EMBEDDINGS", "").strip().lower() in ("1", "true", "yes")
            if not use_torch and CHROMADB_AVAILABLE:
                try:
                    from chromadb.utils import embedding_functions
                    self._onnx_ef = embedding_functions.DefaultEmbeddingFunction()
                    return self._onnx_ef
                except Exception as exc:
                    logger.warning("Chroma ONNX embedding warning: %s", exc)
            try:
                from sentence_transformers import SentenceTransformer
                self.embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
            except ImportError:
                if self._onnx_ef is None:
                    logger.warning("No local embedding model available.")
        return self._onnx_ef or self.embedding_model

    def get_embedding(self, text: str) -> List[float]:
        """Generate 384-dim embedding using OpenAI, lightweight ONNX, or optional local model."""
        text = text.replace("\n", " ")

        if self.openai_client:
            try:
                response = self.openai_client.embeddings.create(
                    model="text-embedding-3-small",
                    input=text,
                )
                return response.data[0].embedding
            except Exception as exc:
                logger.warning("OpenAI embedding error: %s, using fallback.", exc)

        embedder = self._get_local_embedding_model()
        if self._onnx_ef is not None:
            vec = self._onnx_ef([text])[0]
            return vec.tolist() if hasattr(vec, "tolist") else list(vec)
        if embedder is not None and self.embedding_model is not None:
            return self.embedding_model.encode(text).tolist()

        return [0.0] * 384

    def _gemini_vision_extract(self, img_bytes: bytes, media_type: str, prompt: str) -> Optional[str]:
        if not settings.GOOGLE_API_KEY:
            return None
        try:
            import google.generativeai as genai
            genai.configure(api_key=settings.GOOGLE_API_KEY)
            image_part = {"mime_type": media_type, "data": img_bytes}
            models = []
            for m in (settings.GEMINI_MODEL, "gemini-3.5-flash-lite", "gemini-flash-lite-latest"):
                if m and m not in models:
                    models.append(m)

            for m_name in models:
                try:
                    model = genai.GenerativeModel(m_name)
                    res = model.generate_content([prompt, image_part], request_options={"timeout": 25})
                    if res and res.text and res.text.strip():
                        return res.text.strip()
                except Exception:
                    continue
        except Exception as exc:
            logger.warning("Gemini vision extraction warning: %s", exc)
        return None

    def extract_text_from_pdf_bytes(self, pdf_bytes: bytes, filename: str = "document.pdf") -> Tuple[str, List[Tuple[int, str]]]:
        """Extract text page-by-page with automatic Gemini Vision OCR fallback for scanned/image pages."""
        if not PYMUPDF_AVAILABLE or fitz is None:
            raise ValueError("PyMuPDF (fitz) is required for PDF extraction.")

        full_text = ""
        pages_data: List[Tuple[int, str]] = []

        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            for page_num, page in enumerate(doc, start=1):
                page_text = page.get_text("text") or ""
                lines = [l for l in page_text.split("\n") if not (l.strip().isdigit() and len(l.strip()) < 4)]
                cleaned_page_text = "\n".join(lines).strip()

                # Scanned / image-only PDF page detection (< 25 chars of selectable text)
                if len(cleaned_page_text) < 25:
                    has_images = len(page.get_images(full=False)) > 0
                    if has_images or not cleaned_page_text:
                        pix = page.get_pixmap(dpi=150)
                        png_bytes = pix.tobytes("png")
                        ocr_prompt = (
                            f"Perform accurate OCR on page {page_num} of PDF '{filename}'. "
                            "Transcribe ALL visible text, headings, numbers, invoice amounts, and table rows verbatim. "
                            "Preserve table structure clearly in markdown. If text is unreadable or blank, state that honestly."
                        )
                        ocr_text = self._gemini_vision_extract(png_bytes, "image/png", ocr_prompt)
                        if ocr_text:
                            cleaned_page_text = (
                                f"{cleaned_page_text}\n[Scanned Page {page_num} OCR]\n{ocr_text}".strip()
                            )

                if cleaned_page_text:
                    full_text += cleaned_page_text + "\n\n"
                    pages_data.append((page_num, cleaned_page_text))
                else:
                    placeholder = f"[Page {page_num} of {filename} contains no selectable text]"
                    full_text += placeholder + "\n\n"
                    pages_data.append((page_num, placeholder))

        return full_text, pages_data

    def extract_text_from_image_bytes(
        self,
        img_bytes: bytes,
        filename: str,
        media_type: str,
    ) -> str:
        """Extract visible text (OCR), tables, and grounded visual summary from an uploaded image."""
        if not img_bytes:
            raise ValueError("Empty image file")

        prompt = (
            "Analyze this uploaded image carefully for grounded document & visual Q&A.\n"
            "1) Transcribe ALL visible text, labels, numbers, totals, codes, and structured tables verbatim.\n"
            "2) Describe visual elements, charts, diagrams, objects, and layout concisely.\n"
            "3) If any text is blurry or ambiguous, explicitly note what is unclear instead of guessing."
        )
        extracted = self._gemini_vision_extract(img_bytes, media_type, prompt)
        if extracted:
            return f"[Image: {filename} | {media_type}]\n{extracted}"

        return (
            f"[Image: {filename} | Format: {media_type} | Size: {len(img_bytes)} bytes]\n"
            "Uploaded image stored in private Neon Object Storage and ready for visual preview and Gemini Vision Q&A."
        )

    def recursive_chunk_text(self, text: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
        """Smart recursive splitting."""
        if len(text) <= chunk_size:
            return [text]

        parts = text.split("\n\n")
        chunks = []
        current_chunk = ""

        for part in parts:
            if len(current_chunk) + len(part) + 2 > chunk_size:
                if current_chunk:
                    chunks.append(current_chunk)
                    overlap_text = current_chunk[-overlap:] if overlap < len(current_chunk) else current_chunk
                    current_chunk = overlap_text + "\n\n" + part
                else:
                    current_chunk = part
            else:
                current_chunk = f"{current_chunk}\n\n{part}" if current_chunk else part

            if len(current_chunk) > chunk_size:
                sentences = re.split(r"(?<=[.!?])\s+", current_chunk)
                temp_chunk = ""
                for sent in sentences:
                    if len(temp_chunk) + len(sent) > chunk_size:
                        if temp_chunk:
                            chunks.append(temp_chunk)
                            temp_chunk = sent
                        else:
                            chunks.append(sent[:chunk_size])
                            temp_chunk = sent[chunk_size:]
                    else:
                        temp_chunk = f"{temp_chunk} {sent}".strip()
                current_chunk = temp_chunk

        if current_chunk:
            chunks.append(current_chunk)
        return chunks

    def index_document_bytes(
        self,
        raw_bytes: bytes,
        filename: str,
        user_id: str,
        firebase_uid: str,
        document_id: str,
        document_type: str,
        content_type: str,
        db: Optional[Session] = None,
    ) -> Tuple[str, int, str]:
        """Extract text/OCR, chunk, embed, and persist vectors in pgvector (or ChromaDB locally)."""
        if not user_id:
            raise ValueError("Authenticated user_id is required for indexing.")

        if document_type == "pdf":
            text, pages_data = self.extract_text_from_pdf_bytes(raw_bytes, filename=filename)
        elif document_type == "image" or is_image_file(filename):
            text = self.extract_text_from_image_bytes(raw_bytes, filename, content_type)
            pages_data = [(1, text)]
        else:
            raise ValueError(f"Unsupported document type: {document_type}")

        if not text.strip():
            raise ValueError("Empty document after text extraction.")

        total_pages = len(pages_data) if pages_data else 1
        self._document_pages[document_id] = pages_data

        chunks_with_pages: List[Tuple[str, int]] = []
        for p_num, p_text in pages_data:
            for pc in self.recursive_chunk_text(p_text):
                if pc.strip():
                    chunks_with_pages.append((pc.strip(), p_num))

        if not chunks_with_pages:
            chunks_with_pages = [(text.strip(), 1)]

        upload_ts = datetime.now(timezone.utc)
        chunk_rows: List[DocumentChunk] = []
        chroma_embeddings: List[List[float]] = []
        chroma_ids: List[str] = []
        chroma_metas: List[dict] = []
        chroma_docs: List[str] = []

        for i, (chunk, page_num) in enumerate(chunks_with_pages):
            tagged_chunk = f"[{filename} | Page {page_num}/{total_pages}]\n{chunk}"
            emb = self.get_embedding(chunk)
            chunk_id = f"{document_id}_{i}"

            chunk_rows.append(
                DocumentChunk(
                    id=chunk_id,
                    document_id=document_id,
                    user_id=user_id,
                    firebase_uid=firebase_uid or "",
                    filename=filename,
                    chunk_index=i,
                    page_number=page_num,
                    total_pages=total_pages,
                    content=tagged_chunk,
                    embedding=emb,
                    created_at=upload_ts,
                )
            )
            chroma_embeddings.append(emb)
            chroma_ids.append(chunk_id)
            chroma_metas.append({
                "user_id": user_id,
                "firebase_uid": firebase_uid or "",
                "document_id": document_id,
                "filename": filename,
                "chunk_index": i,
                "page_number": page_num,
                "total_pages": total_pages,
                "upload_date": upload_ts.isoformat(),
            })
            chroma_docs.append(tagged_chunk)

        # Persist in Neon PostgreSQL document_chunks (durable pgvector storage)
        own_session = db is None
        session = db or SessionLocal()
        try:
            session.execute(
                sa_delete(DocumentChunk).where(
                    DocumentChunk.user_id == user_id,
                    DocumentChunk.document_id == document_id,
                )
            )
            session.add_all(chunk_rows)
            if own_session:
                session.commit()
            else:
                session.flush()
        finally:
            if own_session:
                session.close()

        # Optional local ChromaDB mirror when running non-Postgres local dev
        if self.collection is not None:
            try:
                self.collection.delete(where={"$and": [{"user_id": {"$eq": user_id}}, {"document_id": {"$eq": document_id}}]})
                self.collection.add(
                    embeddings=chroma_embeddings,
                    ids=chroma_ids,
                    metadatas=chroma_metas,
                    documents=chroma_docs,
                )
            except Exception as exc:
                logger.warning("Local ChromaDB sync warning: %s", exc)

        return document_id, total_pages, text[:500]

    def process_document(
        self,
        file_path: Path,
        filename: str,
        user_id: str,
        firebase_uid: str = "",
        document_id: Optional[str] = None,
    ) -> Tuple[str, int]:
        """Legacy path-based helper delegating to index_document_bytes."""
        raw_bytes = file_path.read_bytes()
        doc_type = "image" if is_image_file(filename) else "pdf"
        media_type = detect_media_type(file_path, filename)
        doc_id, total_pages, _ = self.index_document_bytes(
            raw_bytes=raw_bytes,
            filename=filename,
            user_id=user_id,
            firebase_uid=firebase_uid,
            document_id=document_id or str(uuid.uuid4()),
            document_type=doc_type,
            content_type=media_type,
        )
        return doc_id, total_pages

    def delete_document_vectors(
        self,
        user_id: str,
        document_id: Optional[str] = None,
        filename: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> None:
        """Delete chunks from pgvector and local ChromaDB strictly scoped to user_id."""
        if not user_id:
            return
        if document_id:
            self._document_pages.pop(document_id, None)

        own_session = db is None
        session = db or SessionLocal()
        try:
            stmt = sa_delete(DocumentChunk).where(DocumentChunk.user_id == user_id)
            if document_id:
                stmt = stmt.where(DocumentChunk.document_id == document_id)
            elif filename:
                stmt = stmt.where(DocumentChunk.filename == filename)
            else:
                stmt = None
            if stmt is not None:
                session.execute(stmt)
                if own_session:
                    session.commit()
        except Exception as exc:
            logger.warning("pgvector delete warning: %s", exc)
        finally:
            if own_session:
                session.close()

        if self.collection is not None:
            try:
                if document_id:
                    where_filter = {"$and": [{"user_id": {"$eq": user_id}}, {"document_id": {"$eq": document_id}}]}
                elif filename:
                    where_filter = {"$and": [{"user_id": {"$eq": user_id}}, {"filename": {"$eq": filename}}]}
                else:
                    return
                self.collection.delete(where=where_filter)
            except Exception as exc:
                logger.warning("ChromaDB delete warning: %s", exc)

    def delete_user_vectors(
        self,
        user_id: str,
        document_ids: Optional[List[str]] = None,
        db: Optional[Session] = None,
    ) -> None:
        if not user_id:
            return
        for doc_id in (document_ids or []):
            self._document_pages.pop(doc_id, None)

        own_session = db is None
        session = db or SessionLocal()
        try:
            session.execute(sa_delete(DocumentChunk).where(DocumentChunk.user_id == user_id))
            if own_session:
                session.commit()
        except Exception as exc:
            logger.warning("pgvector user delete warning: %s", exc)
        finally:
            if own_session:
                session.close()

        if self.collection is not None:
            try:
                self.collection.delete(where={"user_id": {"$eq": user_id}})
            except Exception as exc:
                logger.warning("ChromaDB user delete warning: %s", exc)

    def search_documents(
        self,
        query: str,
        user_id: str,
        n_results: int = 6,
        document_id: Optional[str] = None,
    ) -> List[Tuple[str, float]]:
        """Search persistent pgvector (strictly scoped by user_id), with SQLite/ChromaDB fallback."""
        if not user_id:
            return []

        q_emb = self.get_embedding(query)

        # Primary: Neon PostgreSQL pgvector cosine similarity search
        if settings.is_postgres:
            session = SessionLocal()
            try:
                dist_expr = DocumentChunk.embedding.cosine_distance(q_emb).label("distance")
                q = session.query(DocumentChunk.content, dist_expr).filter(DocumentChunk.user_id == user_id)
                if document_id:
                    q = q.filter(DocumentChunk.document_id == document_id)
                rows = q.order_by(dist_expr.asc()).limit(n_results).all()
                if rows:
                    return [(row.content, float(row.distance)) for row in rows]
            except Exception as exc:
                logger.warning("pgvector search failed, checking fallback: %s", exc)
            finally:
                session.close()

        # Fallback: Local ChromaDB when running non-Postgres dev
        if self.collection is not None:
            try:
                where_filter = (
                    {"$and": [{"user_id": {"$eq": user_id}}, {"document_id": {"$eq": document_id}}]}
                    if document_id
                    else {"user_id": {"$eq": user_id}}
                )
                matching = self.collection.get(where=where_filter, include=[])
                available_count = len(matching.get("ids") or [])
                if available_count > 0:
                    results = self.collection.query(
                        query_embeddings=[q_emb],
                        n_results=min(n_results, available_count),
                        where=where_filter,
                    )
                    docs = (results.get("documents") or [[]])[0]
                    dists = (results.get("distances") or [[0.0] * len(docs)])[0]
                    return list(zip(docs, dists))
            except Exception as exc:
                logger.warning("ChromaDB fallback search warning: %s", exc)

        return []


_document_processor: Optional[DocumentProcessor] = None


def get_document_processor() -> DocumentProcessor:
    """Return a lazily initialized DocumentProcessor singleton."""
    global _document_processor
    if _document_processor is None:
        _document_processor = DocumentProcessor()
    return _document_processor
