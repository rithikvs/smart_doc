import uuid
import re
from pathlib import Path
from typing import List, Tuple, Optional
from datetime import datetime, timezone
from app.core.config import settings
from app.utils.file_utils import detect_media_type, is_image_file

# PDF Extraction
try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    fitz = None
    PYMUPDF_AVAILABLE = False
    print("Warning: PyMuPDF (fitz) not found. Please install pymupdf.")

try:
    import PyPDF2  # type: ignore[import-not-found]
    PYPDF2_AVAILABLE = True
except ImportError:
    PyPDF2 = None
    PYPDF2_AVAILABLE = False

# Word Extraction
import docx

# OpenAI & Embeddings
try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

# Vector DB
try:
    import chromadb
    CHROMADB_AVAILABLE = True
except ImportError:
    CHROMADB_AVAILABLE = False


class DocumentProcessor:
    def __init__(self):
        if not CHROMADB_AVAILABLE:
            raise ImportError("ChromaDB is required. Install it with: pip install chromadb")

        chroma_path = str(settings.CHROMA_DIR)
        try:
            self.client = chromadb.PersistentClient(path=chroma_path)
        except AttributeError:
            from chromadb.config import Settings
            self.client = chromadb.Client(Settings(
                chroma_db_impl="duckdb+parquet",
                persist_directory=chroma_path
            ))

        self.collection = self.client.get_or_create_collection(name="documents")
        self._document_pages = {}

        self.openai_client = None
        if OPENAI_AVAILABLE:
            api_key = settings.OPENAI_API_KEY
            if api_key:
                self.openai_client = OpenAI(api_key=api_key)

        self.embedding_model = None
        self._embedding_model_attempted = False

    def _get_local_embedding_model(self):
        if not self._embedding_model_attempted and not self.openai_client:
            self._embedding_model_attempted = True
            try:
                from sentence_transformers import SentenceTransformer
                self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
            except ImportError:
                print("Warning: No local embedding model available.")
        return self.embedding_model

    def get_embedding(self, text: str) -> List[float]:
        """Generate embedding using OpenAI or local model."""
        text = text.replace("\n", " ")

        if self.openai_client:
            try:
                response = self.openai_client.embeddings.create(
                    model="text-embedding-3-small",
                    input=text
                )
                return response.data[0].embedding
            except Exception as e:
                print(f"OpenAI embedding error: {e}, using fallback.")

        model = self._get_local_embedding_model()
        if model:
            return model.encode(text).tolist()

        return [0.0] * 384

    def extract_text_from_pdf(self, file_path: Path) -> Tuple[str, List[Tuple[int, str]]]:
        """Extract text using PyMuPDF (fitz)."""
        full_text = ""
        pages_data = []

        if PYMUPDF_AVAILABLE and fitz is not None:
            try:
                with fitz.open(file_path) as doc:
                    for page_num, page in enumerate(doc, start=1):
                        page_text = page.get_text("text")
                        if page_text.strip():
                            lines = page_text.split('\n')
                            lines = [l for l in lines if not (l.strip().isdigit() and len(l.strip()) < 4)]
                            cleaned_page_text = '\n'.join(lines)

                            full_text += cleaned_page_text + "\n\n"
                            pages_data.append((page_num, cleaned_page_text))
                return full_text, pages_data
            except Exception as e:
                print(f"PyMuPDF error: {e}. Falling back to PyPDF2 if available.")

        if PYPDF2_AVAILABLE and PyPDF2 is not None:
            with open(file_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                for i, page in enumerate(reader.pages):
                    t = page.extract_text()
                    full_text += t + "\n"
                    pages_data.append((i + 1, t))
            return full_text, pages_data

        raise ValueError("No PDF extraction library available.")

    def extract_text_from_docx(self, file_path: Path) -> str:
        doc = docx.Document(file_path)
        return "\n".join([p.text for p in doc.paragraphs])

    def extract_text_from_image(self, file_path: Path, filename: str) -> str:
        """Extract visible text (OCR) and detailed visual description from an uploaded image."""
        media_type = detect_media_type(file_path, filename)
        img_bytes = file_path.read_bytes()
        if not img_bytes:
            raise ValueError("Empty image file")

        if filename.lower().endswith(".svg"):
            try:
                raw_svg = img_bytes.decode("utf-8", errors="ignore")
                visible_text = " ".join(re.findall(r">([^<]+)<", raw_svg))
                summary = re.sub(r"\s+", " ", visible_text).strip()
                if summary:
                    return f"[SVG Image: {filename}]\nVisible text/labels: {summary}"
                return f"[SVG Image: {filename} ({len(img_bytes)} bytes) — vector diagram/graphic uploaded for visual preview]"
            except Exception:
                return f"[SVG Image: {filename} ({len(img_bytes)} bytes)]"

        if settings.GOOGLE_API_KEY:
            try:
                import google.generativeai as genai
                genai.configure(api_key=settings.GOOGLE_API_KEY)
                prompt = (
                    "Analyze this uploaded image carefully for document Q&A. "
                    "1) Transcribe ALL visible text, numbers, labels, code, and table rows verbatim. "
                    "2) Describe the visual layout, charts, diagrams, objects, colors, and context clearly."
                )
                image_part = {"mime_type": media_type, "data": img_bytes}
                for m_name in (settings.GEMINI_MODEL, "gemini-3.5-flash-lite", "gemini-flash-lite-latest"):
                    if not m_name:
                        continue
                    try:
                        model = genai.GenerativeModel(m_name)
                        res = model.generate_content([prompt, image_part], request_options={"timeout": 25})
                        if res and res.text and res.text.strip():
                            return f"[Image: {filename} | {media_type}]\n{res.text.strip()}"
                    except Exception:
                        continue
            except Exception as exc:
                print(f"Image vision extraction warning: {exc}")

        return (
            f"[Image: {filename} | Format: {media_type} | Size: {len(img_bytes)} bytes]\n"
            "Uploaded image stored and ready for inline visual viewing and Gemini Vision Q&A."
        )

    def recursive_chunk_text(self, text: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
        """Smart recursive splitting."""
        if len(text) <= chunk_size:
            return [text]

        parts = text.split('\n\n')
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
                if current_chunk:
                    current_chunk += "\n\n" + part
                else:
                    current_chunk = part

            if len(current_chunk) > chunk_size:
                sentences = re.split(r'(?<=[.!?])\s+', current_chunk)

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
                        temp_chunk += " " + sent

                current_chunk = temp_chunk

        if current_chunk:
            chunks.append(current_chunk)

        return chunks

    def process_document(
        self,
        file_path: Path,
        filename: str,
        user_id: str,
        firebase_uid: str = "",
        document_id: Optional[str] = None,
    ) -> Tuple[str, int]:
        """Extract, chunk, embed, and store document chunks scoped to user_id."""
        if not user_id:
            raise ValueError("Authenticated user_id is required for document indexing.")

        doc_id = document_id or str(uuid.uuid4())
        lower_name = filename.lower()

        pages_data = None
        text = ""

        if lower_name.endswith('.pdf'):
            text, pages_data = self.extract_text_from_pdf(file_path)
        elif lower_name.endswith(('.doc', '.docx')):
            text = self.extract_text_from_docx(file_path)
            pages_data = [(1, text)]
        elif is_image_file(lower_name):
            text = self.extract_text_from_image(file_path, filename)
            pages_data = [(1, text)]

        if not text.strip():
            raise ValueError("Empty document")

        if not hasattr(self, '_document_pages'):
            self._document_pages = {}
        self._document_pages[doc_id] = pages_data

        total_pages = len(pages_data) if pages_data else 1

        chunks_with_pages = []
        if pages_data:
            for p_num, p_text in pages_data:
                p_chunks = self.recursive_chunk_text(p_text)
                for pc in p_chunks:
                    if pc.strip():
                        chunks_with_pages.append((pc.strip(), p_num))
        else:
            chunks = self.recursive_chunk_text(text)
            for c in chunks:
                if c.strip():
                    chunks_with_pages.append((c.strip(), 1))

        if not chunks_with_pages:
            chunks_with_pages = [(text.strip(), 1)]

        embeddings = []
        ids = []
        metadatas = []
        docs = []
        upload_ts = datetime.now(timezone.utc).isoformat()

        for i, (chunk, page_num) in enumerate(chunks_with_pages):
            tagged_chunk = f"[{filename} | Page {page_num}/{total_pages}]\n{chunk}"
            emb = self.get_embedding(chunk)
            chunk_id = f"{doc_id}_{i}"

            embeddings.append(emb)
            ids.append(chunk_id)
            metadatas.append({
                "user_id": user_id,
                "firebase_uid": firebase_uid or "",
                "document_id": doc_id,
                "filename": filename,
                "chunk_index": i,
                "page_number": page_num,
                "total_pages": total_pages,
                "upload_date": upload_ts,
            })
            docs.append(tagged_chunk)

        self.collection.add(
            embeddings=embeddings,
            ids=ids,
            metadatas=metadatas,
            documents=docs,
        )

        return doc_id, total_pages

    def delete_document_vectors(self, user_id: str, document_id: Optional[str] = None, filename: Optional[str] = None) -> None:
        """Delete vectors from ChromaDB strictly scoped to user_id."""
        if not user_id:
            return
        if document_id:
            where_filter = {"$and": [{"user_id": {"$eq": user_id}}, {"document_id": {"$eq": document_id}}]}
            self._document_pages.pop(document_id, None)
        elif filename:
            where_filter = {"$and": [{"user_id": {"$eq": user_id}}, {"filename": {"$eq": filename}}]}
        else:
            return

        try:
            self.collection.delete(where=where_filter)
        except Exception as e:
            print(f"ChromaDB delete warning: {e}")

    def delete_user_vectors(self, user_id: str, document_ids: Optional[List[str]] = None) -> None:
        """Delete all vectors belonging to a specific user without touching other users."""
        if not user_id:
            return
        for doc_id in (document_ids or []):
            self._document_pages.pop(doc_id, None)
        try:
            self.collection.delete(where={"user_id": {"$eq": user_id}})
        except Exception as e:
            print(f"ChromaDB user delete warning: {e}")

    def search_documents(
        self,
        query: str,
        user_id: str,
        n_results: int = 5,
        document_id: Optional[str] = None,
    ) -> List[Tuple[str, float]]:
        """Search and return (text, distance) strictly scoped to user_id."""
        if not user_id:
            return []

        try:
            if document_id:
                where_filter = {
                    "$and": [
                        {"user_id": {"$eq": user_id}},
                        {"document_id": {"$eq": document_id}},
                    ]
                }
            else:
                where_filter = {"user_id": {"$eq": user_id}}

            # Avoid requesting more results than matching records in ChromaDB
            matching = self.collection.get(where=where_filter, include=[])
            available_count = len(matching.get("ids") or [])
            if available_count == 0:
                return []

            q_emb = self.get_embedding(query)
            results = self.collection.query(
                query_embeddings=[q_emb],
                n_results=min(n_results, available_count),
                where=where_filter,
            )

            if not results.get('documents') or not results['documents'][0]:
                return []

            docs = results['documents'][0]
            dists = results['distances'][0] if 'distances' in results else [0.0] * len(docs)

            return list(zip(docs, dists))

        except Exception as e:
            print(f"Search failed: {e}")
            return []


_document_processor: Optional[DocumentProcessor] = None


def get_document_processor() -> DocumentProcessor:
    """Return a lazily initialized DocumentProcessor singleton."""
    global _document_processor
    if _document_processor is None:
        _document_processor = DocumentProcessor()
    return _document_processor
