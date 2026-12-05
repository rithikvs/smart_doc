import re
from pathlib import Path
import google.generativeai as genai
from typing import List, Tuple, Dict, Optional
from app.core.config import settings
from app.services.document_processor import get_document_processor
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
        """Generate response using History + Document Context."""
        context_str = "\n\n---\n\n".join(context_chunks) if context_chunks else "No relevant document section found."

        chat_history_str = ""
        recent_history = history[-6:-1] if len(history) > 1 else []

        for msg in recent_history:
            role = "User" if msg['role'] == 'user' else "AI"
            chat_history_str += f"{role}: {msg['content']}\n"

        system_instruction = """You are a Document Analysis AI. Your primary mission is to answer questions based on the provided document.

[STRICT RULES]
1. **PRIORITY**: You MUST look for the answer in the [Document Content] first. Search thoroughly through all provided document chunks.
2. **SOURCE TRUTH**: For specific fact-checking, use ONLY the document. Extract information directly from the document content.
3. **PAGE CITATIONS**: You MUST cite the source page for every piece of information or fact you provide using the format `(Page X/Y)` or `(Page X)` or `(X/Y)` (e.g., `(Page 2/3)` or `(Page 2)`), referencing the page headers in the provided document chunks.
4. **CREATIVE TASKS**: If the user asks for summaries, quizzes, or lists (e.g. "10 questions"), you may EXTRAPOLATE from the provided content to generate full results, as long as they are relevant to the document topics. However, when answering those questions, you MUST base your answers on the document content provided and include page citations.
5. **LANGUAGE**: You MUST ALWAYS respond in ENGLISH, regardless of the language of the user's question. If the document is in a different language, translate the relevant information to English. Never respond in Turkish or any other language - always use English.
6. **FALLBACK**: Only if the document is completely silent on the topic after thorough searching, you may use your general knowledge, but you MUST clearly state "This information is not found in the uploaded document. Based on general knowledge: [answer]"
7. **IMPORTANT**: When the user asks "what does the PDF say?" or "what about is pdf", they are asking about the CONTENT of the uploaded document, NOT about PDFs as a file format. Always answer based on the document content provided.
8. **ANSWER ACCURACY**: Quote or reference specific facts with page citations. If you cannot find the answer in the provided document chunks, state clearly: "I could not find a direct answer to this question in the uploaded document." Do not make up answers."""

        user_prompt = f"""[Conversation History]
{chat_history_str}

[Document Content]
{context_str}

[Current User Question]
{query}

**IMPORTANT INSTRUCTIONS:**
- You MUST answer based on the [Document Content] provided above
- You MUST include exact page citations (e.g., (Page 1/3) or (1/3)) referencing where in the document each fact was found
- Search through all the document chunks carefully to find relevant information
- Quote specific information from the document when possible
- If information is not in the document, clearly state that
- Always respond in ENGLISH only

Answer:"""

        # 1. Gemini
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
                        generation_config=genai.types.GenerationConfig(
                            temperature=0.7,
                        ),
                        request_options={"timeout": 25},
                    )
                    if response and response.text:
                        return response.text
                except Exception as e:
                    print(f"Gemini model {m_name} call failed: {e}")
                    continue

            if context_chunks:
                return (
                    "⚠️ **Notice: Gemini API Free-Tier Rate Limit Reached**.\n\n"
                    "**Direct Document Information & Citations:**\n\n" + "\n\n---\n\n".join(context_chunks[:2])
                )
            return "⚠️ Gemini API rate limit reached. Please wait a moment and try again."

        # 2. OpenAI Fallback
        processor = self.document_processor
        if processor.openai_client:
            try:
                full_prompt = f"{system_instruction}\n\n{user_prompt}"
                response = processor.openai_client.chat.completions.create(
                    model="gpt-3.5-turbo",
                    messages=[{"role": "user", "content": full_prompt}],
                    temperature=0.7
                )
                return response.choices[0].message.content
            except Exception as e:
                print(f"OpenAI Error: {e}")

        # 3. No Brain Fallback
        if not context_chunks:
            return "I am in Offline Mode (No AI Key). I can only search specific terms, not chat."

        return "Offline Mode - Search Results:\n" + "\n".join(context_chunks[:2])

    def transcribe_audio(self, audio_bytes: bytes, mime_type: str = "audio/webm") -> str:
        """Transcribe recorded voice audio cleanly using Gemini multimodal."""
        if not audio_bytes:
            raise ValueError("Audio payload is empty.")
        if not self.gemini_model:
            raise RuntimeError("Gemini API is not configured for audio transcription.")

        prompt = (
            "Transcribe this spoken voice message accurately. "
            "Return ONLY the clean transcribed text without quotes, labels, or extra commentary."
        )
        audio_part = {"mime_type": mime_type, "data": audio_bytes}
        for m_name in (self.model_name, "gemini-3.5-flash-lite", "gemini-flash-lite-latest"):
            if not m_name:
                continue
            try:
                model = genai.GenerativeModel(m_name)
                response = model.generate_content([prompt, audio_part], request_options={"timeout": 25})
                if response and response.text and response.text.strip():
                    return response.text.strip()
            except Exception as exc:
                print(f"Gemini audio transcription {m_name} failed: {exc}")
                continue

        raise RuntimeError("Unable to transcribe audio with Gemini right now.")

    def query(
        self,
        user_query: str,
        user_id: str,
        history: List[Dict[str, str]] = [],
        document_id: Optional[str] = None,
        attachment_path: Optional[Path] = None,
        attachment_filename: Optional[str] = None,
    ) -> Tuple[str, List[str]]:
        """User-scoped RAG Query Handler."""
        processor = self.document_processor
        search_query_lower = user_query.lower()

        if any(phrase in search_query_lower for phrase in [
            "what does the pdf say",
            "what about is pdf",
            "what is in the pdf",
            "pdf say",
            "document say",
        ]):
            search_query = "content information text"
        else:
            search_query = user_query

        broad_keywords = ['summary', 'summarize', 'overview', 'questions', 'quiz', 'list', 'create', 'generate', 'answer']
        question_keywords = ['what', 'how', 'why', 'when', 'where', 'who', 'explain', 'describe', 'tell']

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

        context_chunks = []
        if results:
            context_chunks = [doc for doc, dist in results if dist < 1.5]
            if len(context_chunks) < 3 and results:
                context_chunks = [doc for doc, dist in results[:limit]]

        # Page-specific override (always scoped to user_id)
        page_match = re.search(r'\bpage\s+(\d+)\b', search_query_lower)
        if page_match:
            target_page = int(page_match.group(1))
            try:
                conditions = [
                    {"user_id": {"$eq": user_id}},
                    {"page_number": {"$eq": target_page}},
                ]
                if document_id:
                    conditions.append({"document_id": {"$eq": document_id}})
                page_res = processor.collection.get(where={"$and": conditions})
                if page_res and page_res.get('documents'):
                    context_chunks = page_res['documents'] + context_chunks
            except Exception:
                if document_id and hasattr(processor, '_document_pages') and document_id in processor._document_pages:
                    for p_num, p_text in processor._document_pages[document_id]:
                        if p_num == target_page:
                            total_p = len(processor._document_pages[document_id])
                            context_chunks = [f"[Page {p_num}/{total_p}]\n{p_text}"] + context_chunks
                            break

        # Keyword fallback (scoped to user_id)
        if not context_chunks:
            words = [
                w for w in search_query_lower.split()
                if len(w) > 3 and w not in [
                    'what', 'does', 'the', 'pdf', 'say', 'about', 'is', 'are', 'can', 'you', 'this', 'that', 'these', 'those'
                ]
            ]
            if words:
                fallback_query = " ".join(words[:5])
                fallback_results = processor.search_documents(
                    fallback_query,
                    user_id=user_id,
                    n_results=8,
                    document_id=document_id,
                )
                if fallback_results:
                    context_chunks = [doc for doc, dist in fallback_results if dist < 1.5]
                    if not context_chunks and fallback_results:
                        context_chunks = [doc for doc, dist in fallback_results[:5]]

        # User-scoped raw collection fallback (never queries without user_id)
        if not context_chunks:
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

                all_results = processor.collection.get(where=where_filter)
                if all_results and all_results.get('documents'):
                    context_chunks = all_results['documents'][:10]
            except Exception as e:
                print(f"Fallback search error: {e}")

        image_part = None
        if (
            attachment_path
            and attachment_filename
            and is_image_file(attachment_filename)
            and not attachment_filename.lower().endswith(".svg")
            and Path(attachment_path).exists()
        ):
            try:
                mime = detect_media_type(Path(attachment_path), attachment_filename)
                image_part = {"mime_type": mime, "data": Path(attachment_path).read_bytes()}
            except Exception as e:
                print(f"Image attachment read warning: {e}")

        response = self.generate_response(user_query, context_chunks, history, image_part=image_part)
        sources = ["Document"] if (context_chunks or image_part) else ["General Knowledge"]
        return response, sources


rag_service = RAGService()
