from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

import google.generativeai as genai

from app.core.config import settings
from app.db.database import SessionLocal
from app.models.db_models import DocumentChunk
from app.services.document_processor import get_document_processor
from app.services.storage_service import storage_service
from app.utils.file_utils import detect_media_type, is_image_file


class RAGService:
    def __init__(self):
        self._processor = None
        self.google_api_key = settings.GOOGLE_API_KEY

        if self.google_api_key:
            try:
                genai.configure(api_key=self.google_api_key)
                self.model_name = settings.GEMINI_MODEL
                self.gemini_model = genai.GenerativeModel(self.model_name)
                print(f"DEBUG: Gemini Model Connected ({self.model_name})")
            except Exception as e:
                print(f"Gemini Init Error: {e}")
                self.model_name = settings.GEMINI_MODEL
                self.gemini_model = None
        else:
            self.model_name = settings.GEMINI_MODEL
            self.gemini_model = None

    @property
    def document_processor(self):
        if self._processor is None:
            self._processor = get_document_processor()
        return self._processor

    def generate_response(
        self,
        query: str,
        context_chunks: List[str],
        history: List[Dict[str, str]] = [],
        image_part: Optional[Dict[str, object]] = None,
    ) -> str:
        """Generate grounded response using conversation history, pgvector chunks, and optional Gemini Vision image."""
        context_str = "\n\n---\n\n".join(context_chunks) if context_chunks else "No relevant document section found."

        chat_history_str = ""
        recent_history = history[-6:-1] if len(history) > 1 else []

        for msg in recent_history:
            role = "User" if msg["role"] == "user" else "AI"
            chat_history_str += f"{role}: {msg['content']}\n"

        system_instruction = """You are Aazhi AI, a precise Document & Image Analysis Assistant.

[STRICT RULES]
1. **GROUNDING**: Base answers strictly on the provided [Document Content] and any attached image. Do NOT fabricate numbers, text, or details that are not visible or present. If an image region or text is blurry or ambiguous, explicitly state what is uncertain.
2. **CITATIONS**: Include source citations `(Page X/Y)` or `(Filename, Page X/Y)` when citing facts from document chunks.
3. **TABLES & STRUCTURED DATA**: When asked to extract tables or invoice figures (such as total amounts), format tables cleanly in Markdown and cite exact values.
4. **COMPARISONS**: When comparing multiple documents, distinguish facts clearly by filename.
5. **LANGUAGE**: Respond clearly in ENGLISH unless the user explicitly requests another language's verbatim quote.
6. **HONEST FALLBACK**: If the answer is not in the uploaded files, state clearly: "I could not find that information in the uploaded document(s)." Only append general knowledge if clearly labeled."""

        user_prompt = f"""[Conversation History]
{chat_history_str}

[Document Content]
{context_str}

[Current User Question]
{query}

Answer clearly and concisely based strictly on the provided content (with page citations where available):"""

        if self.gemini_model:
            candidate_models = [
                self.model_name,
                "gemini-3.5-flash-lite",
                "gemini-flash-lite-latest",
                "gemini-3.1-flash-lite",
                "gemini-3.8-flash",
                "gemma-4-26b-a4b-it",
            ]
            models_to_try = []
            for m in candidate_models:
                if m and m not in models_to_try:
                    models_to_try.append(m)

            full_prompt = f"{system_instruction}\n\n{user_prompt}"
            payload = [full_prompt, image_part] if image_part else full_prompt
            for m_name in models_to_try:
                try:
                    m_instance = genai.GenerativeModel(m_name)
                    response = m_instance.generate_content(
                        payload,
                        generation_config=genai.types.GenerationConfig(temperature=0.4),
                        request_options={"timeout": 25},
                    )
                    if response and response.text:
                        return response.text
                except Exception as exc:
                    print(f"Gemini model {m_name} call failed: {exc}")
                    continue

            if context_chunks:
                return (
                    "⚠️ **Notice: Gemini API Free-Tier Rate Limit Reached.**\n\n"
                    "**Direct Document Information & Citations:**\n\n" + "\n\n---\n\n".join(context_chunks[:3])
                )
            return "⚠️ Gemini API rate limit reached. Please wait a moment and try again."

        processor = self.document_processor
        if processor.openai_client:
            try:
                full_prompt = f"{system_instruction}\n\n{user_prompt}"
                response = processor.openai_client.chat.completions.create(
                    model="gpt-3.5-turbo",
                    messages=[{"role": "user", "content": full_prompt}],
                    temperature=0.5,
                )
                return response.choices[0].message.content
            except Exception as exc:
                print(f"OpenAI Error: {exc}")

        if not context_chunks:
            return "I am in Offline Mode (No AI Key). I can only search specific terms, not chat."

        return "Offline Mode - Search Results:\n" + "\n".join(context_chunks[:3])

    def _fetch_page_chunks(self, user_id: str, target_page: int, document_id: Optional[str]) -> List[str]:
        if settings.is_postgres:
            db = SessionLocal()
            try:
                q = db.query(DocumentChunk.content).filter(
                    DocumentChunk.user_id == user_id,
                    DocumentChunk.page_number == target_page,
                )
                if document_id:
                    q = q.filter(DocumentChunk.document_id == document_id)
                rows = q.order_by(DocumentChunk.chunk_index.asc()).all()
                if rows:
                    return [r[0] for r in rows]
            finally:
                db.close()

        processor = self.document_processor
        if processor.collection is not None:
            try:
                conditions = [{"user_id": {"$eq": user_id}}, {"page_number": {"$eq": target_page}}]
                if document_id:
                    conditions.append({"document_id": {"$eq": document_id}})
                page_res = processor.collection.get(where={"$and": conditions})
                if page_res and page_res.get("documents"):
                    return list(page_res["documents"])
            except Exception:
                pass
        return []

    def _fetch_raw_user_chunks(self, user_id: str, document_id: Optional[str], limit: int = 10) -> List[str]:
        if settings.is_postgres:
            db = SessionLocal()
            try:
                q = db.query(DocumentChunk.content).filter(DocumentChunk.user_id == user_id)
                if document_id:
                    q = q.filter(DocumentChunk.document_id == document_id)
                rows = q.order_by(DocumentChunk.created_at.desc(), DocumentChunk.chunk_index.asc()).limit(limit).all()
                if rows:
                    return [r[0] for r in rows]
            finally:
                db.close()

        processor = self.document_processor
        if processor.collection is not None:
            try:
                where_filter = (
                    {"$and": [{"user_id": {"$eq": user_id}}, {"document_id": {"$eq": document_id}}]}
                    if document_id
                    else {"user_id": {"$eq": user_id}}
                )
                all_results = processor.collection.get(where=where_filter)
                if all_results and all_results.get("documents"):
                    return list(all_results["documents"][:limit])
            except Exception:
                pass
        return []

    def _load_image_part(
        self,
        attachment_object_key: Optional[str],
        attachment_path: Optional[Path],
        attachment_filename: Optional[str],
        attachment_content_type: Optional[str],
    ) -> Optional[Dict[str, object]]:
        if not attachment_filename or not is_image_file(attachment_filename):
            return None

        raw_bytes: Optional[bytes] = None
        if attachment_object_key and storage_service.is_configured():
            try:
                raw_bytes = storage_service.get_object_bytes(attachment_object_key)
            except Exception as exc:
                print(f"Neon Object Storage image fetch warning: {exc}")

        if raw_bytes is None and attachment_path and Path(attachment_path).exists():
            try:
                raw_bytes = Path(attachment_path).read_bytes()
            except Exception as exc:
                print(f"Local image read warning: {exc}")

        if not raw_bytes:
            return None

        mime = attachment_content_type or detect_media_type(
            Path(attachment_filename), attachment_filename
        )
        return {"mime_type": mime, "data": raw_bytes}

    def query(
        self,
        user_query: str,
        user_id: str,
        history: List[Dict[str, str]] = [],
        document_id: Optional[str] = None,
        attachment_object_key: Optional[str] = None,
        attachment_path: Optional[Path] = None,
        attachment_filename: Optional[str] = None,
        attachment_content_type: Optional[str] = None,
    ) -> Tuple[str, List[str]]:
        """User-scoped RAG Query Handler (Neon pgvector + Neon Object Storage Vision)."""
        processor = self.document_processor
        search_query_lower = user_query.lower()

        if any(
            phrase in search_query_lower
            for phrase in (
                "what does the pdf say",
                "what about is pdf",
                "what is in the pdf",
                "pdf say",
                "document say",
            )
        ):
            search_query = "content information text"
        else:
            search_query = user_query

        broad_keywords = ("summary", "summarize", "overview", "compare", "table", "invoice", "questions", "quiz", "list")
        question_keywords = ("what", "how", "why", "when", "where", "who", "explain", "describe", "tell", "extract")

        if any(k in search_query_lower for k in broad_keywords):
            limit = 15
        elif any(k in search_query_lower for k in question_keywords):
            limit = 12
        else:
            limit = 8

        results = processor.search_documents(
            search_query,
            user_id=user_id,
            n_results=limit,
            document_id=document_id,
        )

        context_chunks: List[str] = []
        if results:
            context_chunks = [doc for doc, dist in results if dist < 1.5]
            if len(context_chunks) < 3:
                context_chunks = [doc for doc, _ in results[:limit]]

        # Page-specific override (strictly scoped to user_id)
        page_match = re.search(r"\bpage\s+(\d+)\b", search_query_lower)
        if page_match:
            target_page = int(page_match.group(1))
            page_chunks = self._fetch_page_chunks(user_id, target_page, document_id)
            if page_chunks:
                merged = page_chunks + [c for c in context_chunks if c not in page_chunks]
                context_chunks = merged[:limit]

        if not context_chunks:
            context_chunks = self._fetch_raw_user_chunks(user_id, document_id, limit=10)

        image_part = self._load_image_part(
            attachment_object_key=attachment_object_key,
            attachment_path=attachment_path,
            attachment_filename=attachment_filename,
            attachment_content_type=attachment_content_type,
        )

        response = self.generate_response(user_query, context_chunks, history, image_part=image_part)
        sources = ["Document"] if (context_chunks or image_part) else ["General Knowledge"]
        return response, sources


rag_service = RAGService()
