from concurrent.futures import ThreadPoolExecutor
import logging
from pathlib import Path
import re
import threading
from typing import List, Optional, Tuple

from docx import Document as DocxDocument
import pymupdf as fitz

from app.core.config import settings
from app.repositories.firestore_repo import firestore_repo
from app.services.gemini_service import GeminiServiceError, gemini_service
from app.services.storage_service import storage_service
from app.utils.file_utils import (
    is_csv_file,
    is_docx_file,
    is_image_file,
    is_pdf_file,
    is_txt_file,
    prepare_image_for_vision,
)

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(
    max_workers=max(1, int(settings.MAX_CONCURRENT_PROCESSORS or 1)),
    thread_name_prefix="aazhi-doc-worker",
)
_inflight_lock = threading.Lock()
_inflight_docs: set[str] = set()


class DocumentProcessor:
    """Layout-aware extraction, chunking, Gemini embedding, and Firestore vector indexing."""

    def extract_text_from_pdf_path(
        self,
        pdf_path: Path,
        filename: str = "document.pdf",
    ) -> Tuple[str, List[Tuple[int, str]]]:
        """Extract text page-by-page with bounded Gemini Vision OCR fallback for scanned pages."""
        full_text_parts: List[str] = []
        pages_data: List[Tuple[int, str]] = []
        ocr_pages_used = 0

        with fitz.open(str(pdf_path)) as doc:
            for page_num, page in enumerate(doc, start=1):
                page_text = page.get_text("text") or ""
                lines = [
                    line
                    for line in page_text.split("\n")
                    if not (line.strip().isdigit() and len(line.strip()) < 4)
                ]
                cleaned = "\n".join(lines).strip()

                if len(cleaned) < 25:
                    has_images = len(page.get_images(full=False)) > 0
                    if (has_images or not cleaned) and ocr_pages_used < settings.MAX_PDF_OCR_PAGES:
                        if gemini_service.is_configured():
                            pix = None
                            try:
                                pix = page.get_pixmap(dpi=140)
                                png_bytes = pix.tobytes("png")
                                ocr_prompt = (
                                    f"Perform accurate OCR on page {page_num} of PDF '{filename}'. "
                                    "Transcribe ALL visible text, headings, numbers, invoice amounts, and table rows verbatim. "
                                    "Preserve table structure clearly in markdown. If text is unreadable or blank, state that honestly."
                                )
                                ocr_text = gemini_service.generate_content(
                                    prompt=ocr_prompt,
                                    image_bytes=png_bytes,
                                    image_mime_type="image/png",
                                    temperature=0.1,
                                )
                                ocr_pages_used += 1
                                if ocr_text:
                                    cleaned = f"{cleaned}\n[Scanned Page {page_num} OCR]\n{ocr_text}".strip()
                            except Exception as exc:
                                logger.warning("PDF page %d OCR skipped (%s): %s", page_num, filename, type(exc).__name__)
                            finally:
                                pix = None

                if cleaned:
                    full_text_parts.append(cleaned)
                    pages_data.append((page_num, cleaned))
                else:
                    placeholder = f"[Page {page_num} of {filename} contains no selectable text]"
                    full_text_parts.append(placeholder)
                    pages_data.append((page_num, placeholder))

        return "\n\n".join(full_text_parts), pages_data

    def extract_text_from_docx_path(
        self,
        docx_path: Path,
        filename: str = "document.docx",
    ) -> Tuple[str, List[Tuple[int, str]]]:
        """Extract paragraphs and Markdown tables cleanly from DOCX files."""
        doc = DocxDocument(str(docx_path))
        blocks: List[str] = []

        for para in doc.paragraphs:
            text = (para.text or "").strip()
            if text:
                blocks.append(text)

        for table in doc.tables:
            rows_md: List[str] = []
            for r_idx, row in enumerate(table.rows):
                cells = [re.sub(r"\s+", " ", (c.text or "").strip()) for c in row.cells]
                if any(cells):
                    rows_md.append("| " + " | ".join(cells) + " |")
                    if r_idx == 0:
                        rows_md.append("| " + " | ".join(["---"] * len(cells)) + " |")
            if rows_md:
                blocks.append("\n".join(rows_md))

        full_text = "\n\n".join(blocks).strip()
        if not full_text:
            raise ValueError(f"DOCX '{filename}' contains no extractable text.")
        return full_text, [(1, full_text)]

    def extract_text_from_txt_path(
        self,
        txt_path: Path,
        filename: str = "document.txt",
    ) -> Tuple[str, List[Tuple[int, str]]]:
        raw = txt_path.read_bytes()
        text = ""
        for enc in ("utf-8", "utf-16", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        cleaned = text.strip()
        if not cleaned:
            raise ValueError(f"File '{filename}' contains no readable text.")
        return cleaned, [(1, cleaned)]

    def extract_text_from_image_path(
        self,
        img_path: Path,
        filename: str,
        media_type: str,
    ) -> Tuple[str, List[Tuple[int, str]]]:
        """Extract visible text (OCR), tables, and grounded visual description via Gemini Vision."""
        img_bytes = img_path.read_bytes()
        if not img_bytes:
            raise ValueError("Empty image file.")

        if gemini_service.is_configured():
            vision_bytes, vision_mime = prepare_image_for_vision(img_bytes, media_type)
            prompt = (
                "Analyze this uploaded image carefully for grounded document & visual Q&A.\n"
                "1) Transcribe ALL visible text, labels, numbers, totals, codes, and structured tables verbatim.\n"
                "2) Describe visual elements, charts, diagrams, objects, and layout concisely.\n"
                "3) If any text is blurry or ambiguous, explicitly note what is unclear instead of guessing."
            )
            try:
                extracted = gemini_service.generate_content(
                    prompt=prompt,
                    image_bytes=vision_bytes,
                    image_mime_type=vision_mime,
                    temperature=0.1,
                )
                if extracted:
                    formatted = f"[Image: {filename} | {media_type}]\n{extracted}"
                    return formatted, [(1, formatted)]
            except Exception as exc:
                logger.warning("Gemini Vision OCR skipped (%s): %s", filename, type(exc).__name__)

        fallback = (
            f"[Image: {filename} | Format: {media_type} | Size: {len(img_bytes)} bytes]\n"
            "Uploaded image stored privately in Appwrite Storage and ready for visual preview and Gemini Vision Q&A."
        )
        return fallback, [(1, fallback)]

    def recursive_chunk_text(self, text: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
        if len(text) <= chunk_size:
            return [text]

        parts = text.split("\n\n")
        chunks: List[str] = []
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

    def _summarize_document_text(self, text: str, filename: str) -> Tuple[Optional[str], str]:
        excerpt = text[:4000].strip()
        category = (
            "image"
            if is_image_file(filename)
            else "pdf"
            if is_pdf_file(filename)
            else "csv"
            if is_csv_file(filename)
            else "document"
        )
        if not excerpt:
            return None, category
        if gemini_service.is_configured():
            try:
                res = gemini_service.generate_content(
                    prompt=(
                        f"Filename: {filename}\n"
                        f"Content excerpt:\n{excerpt}\n\n"
                        "Return TWO lines only:\n"
                        "Category: <short label such as Invoice, Resume, Contract, Report, Manual, Notes, CSV Data, Diagram, Photo, Document>\n"
                        "Summary: <concise 1-2 sentence factual summary based strictly on the excerpt>"
                    ),
                    temperature=0.2,
                )
                lines = [ln.strip() for ln in res.splitlines() if ln.strip()]
                summary_line = None
                for ln in lines:
                    if ln.lower().startswith("category:"):
                        cat = ln.split(":", 1)[1].strip()[:60]
                        if cat:
                            category = cat
                    elif ln.lower().startswith("summary:"):
                        summary_line = ln.split(":", 1)[1].strip()[:600]
                if summary_line:
                    return summary_line, category
            except Exception as exc:
                logger.debug("Optional document summary skipped (%s): %s", filename, type(exc).__name__)

        preview = re.sub(r"\s+", " ", excerpt)[:240]
        return preview, category

    def process_stored_document(self, uid: str, document_id: str) -> None:
        """
        Idempotent pipeline:
        1) Atomically claim job in Firestore (`status = processing`).
        2) Download private file from Appwrite Storage to a temp file (unlinked in finally).
        3) Extract layout-aware text / OCR + build chunks.
        4) Generate Gemini embeddings (`GEMINI_EMBEDDING_MODEL`, `EMBEDDING_DIMENSION`).
        5) Save chunks + Vector embeddings in Firestore `document_chunks`.
        6) Mark document `ready` (or `failed` with sanitized `error_message`).
        """
        if not uid or not document_id:
            return

        with _inflight_lock:
            if document_id in _inflight_docs:
                return
            _inflight_docs.add(document_id)

        temp_path: Optional[Path] = None
        try:
            doc = firestore_repo.claim_document_for_processing(uid, document_id)
            if not doc:
                return

            filename = doc.get("filename") or "document"
            appwrite_file_id = doc.get("appwrite_file_id") or document_id
            doc_type = doc.get("document_type") or (
                "image"
                if is_image_file(filename)
                else "docx"
                if is_docx_file(filename)
                else "csv"
                if is_csv_file(filename)
                else "txt"
                if is_txt_file(filename)
                else "pdf"
            )
            content_type = doc.get("content_type") or "application/octet-stream"

            suffix = Path(filename).suffix.lower() or f".{doc_type}"
            temp_path = storage_service.download_to_temp_file(appwrite_file_id, suffix=suffix)

            if doc_type == "pdf":
                full_text, pages_data = self.extract_text_from_pdf_path(temp_path, filename=filename)
            elif doc_type == "image":
                full_text, pages_data = self.extract_text_from_image_path(temp_path, filename=filename, media_type=content_type)
            elif doc_type == "docx":
                full_text, pages_data = self.extract_text_from_docx_path(temp_path, filename=filename)
            elif doc_type in ("txt", "csv"):
                full_text, pages_data = self.extract_text_from_txt_path(temp_path, filename=filename)
            else:
                raise ValueError(f"Unsupported document type: {doc_type}")

            if not full_text.strip():
                raise ValueError("No readable text extracted from uploaded document.")

            firestore_repo.update_document(
                uid,
                document_id,
                {
                    "processing_progress": 55,
                    "extraction_status": "completed",
                },
            )

            total_pages = len(pages_data) if pages_data else 1
            chunks_with_pages: List[Tuple[str, int]] = []
            for p_num, p_text in pages_data:
                for pc in self.recursive_chunk_text(p_text):
                    if pc.strip():
                        chunks_with_pages.append((pc.strip(), p_num))

            if not chunks_with_pages:
                chunks_with_pages = [(full_text.strip(), 1)]

            raw_chunk_texts = [chunk for chunk, _ in chunks_with_pages]
            embeddings = gemini_service.embed_texts(raw_chunk_texts, task_type="RETRIEVAL_DOCUMENT")

            firestore_repo.update_document(
                uid,
                document_id,
                {
                    "processing_progress": 80,
                    "indexing_status": "writing",
                },
            )

            emb_model = settings.GEMINI_EMBEDDING_MODEL
            emb_dim = int(settings.EMBEDDING_DIMENSION)
            chunk_records = []
            for idx, ((chunk_text, page_num), vec) in enumerate(zip(chunks_with_pages, embeddings)):
                tagged = f"[{filename} | Page {page_num}/{total_pages}]\n{chunk_text}"
                chunk_records.append(
                    {
                        "id": f"{document_id}_{idx}",
                        "filename": filename,
                        "chunk_index": idx,
                        "page_number": page_num,
                        "total_pages": total_pages,
                        "text": tagged,
                        "embedding": vec,
                        "embedding_model": emb_model,
                        "embedding_dimension": emb_dim,
                    }
                )

            written_count = firestore_repo.replace_document_chunks(uid, document_id, chunk_records)
            summary, category = self._summarize_document_text(full_text, filename)

            firestore_repo.update_document(
                uid,
                document_id,
                {
                    "page_count": total_pages,
                    "status": "ready",
                    "processing_progress": 100,
                    "extraction_status": "completed",
                    "indexing_status": "completed",
                    "error_message": None,
                    "processing_error": None,
                    "summary": summary,
                    "category": category,
                    "embedding_model": emb_model,
                    "embedding_dimension": emb_dim,
                    "chunk_count": written_count,
                },
            )
            firestore_repo.record_activity(
                uid,
                action="document_indexed",
                resource_type="document",
                resource_id=document_id,
                details={"filename": filename, "chunks": written_count, "pages": total_pages},
            )
        except Exception as exc:
            logger.exception("Document processing failed for uid=%s doc_id=%s", uid, document_id)
            try:
                err_text = str(exc)[:500]
                firestore_repo.update_document(
                    uid,
                    document_id,
                    {
                        "status": "failed",
                        "processing_progress": 0,
                        "indexing_status": "failed",
                        "error_message": err_text,
                        "processing_error": err_text,
                    },
                )
            except Exception:
                logger.exception("Failed updating error state in Firestore for doc_id=%s", document_id)
        finally:
            if temp_path and temp_path.exists():
                try:
                    temp_path.unlink(missing_ok=True)
                except Exception:
                    pass
            with _inflight_lock:
                _inflight_docs.discard(document_id)

    def enqueue_document(self, uid: str, document_id: str) -> None:
        """Schedule bounded concurrent document processing (single worker)."""
        _executor.submit(self.process_stored_document, uid, document_id)

    def recover_interrupted_jobs(self) -> int:
        """Re-enqueue interrupted uploaded/queued/processing jobs safely with max retry cap."""
        interrupted = firestore_repo.list_interrupted_documents(limit=15)
        for doc in interrupted:
            self.enqueue_document(doc["user_id"], doc["id"])
        if interrupted:
            logger.info("Recovered %d interrupted document processing job(s).", len(interrupted))
        return len(interrupted)

    def delete_document_vectors(
        self,
        uid: str,
        document_id: Optional[str] = None,
        filename: Optional[str] = None,
    ) -> int:
        return firestore_repo.delete_document_chunks(
            uid=uid,
            document_id=document_id,
            filename=filename,
        )

    def search_documents(
        self,
        query: str,
        user_id: str,
        n_results: int = 6,
        document_id: Optional[str] = None,
    ) -> List[Tuple[str, float]]:
        """Query Firestore native vector index strictly scoped to user_id."""
        if not user_id or not query.strip():
            return []
        try:
            q_emb = gemini_service.embed_query(query)
        except GeminiServiceError as exc:
            logger.warning("Query embedding failed (%s)", type(exc).__name__)
            raise
        return firestore_repo.vector_search_chunks(
            uid=user_id,
            query_embedding=q_emb,
            n_results=n_results,
            document_id=document_id,
        )


_document_processor: Optional[DocumentProcessor] = None


def get_document_processor() -> DocumentProcessor:
    global _document_processor
    if _document_processor is None:
        _document_processor = DocumentProcessor()
    return _document_processor
