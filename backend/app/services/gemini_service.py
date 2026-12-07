import logging
import random
import threading
import time
from typing import List, Optional, Sequence, Union

from google import genai
from google.genai import types
from google.genai.errors import APIError

from app.core.config import settings

logger = logging.getLogger(__name__)


class GeminiServiceError(RuntimeError):
    """Base error for Gemini API failures."""


class GeminiQuotaError(GeminiServiceError):
    """Raised when Gemini API rate limits or quota are exhausted."""


class GeminiConfigError(GeminiServiceError):
    """Raised when GOOGLE_API_KEY or model configuration is permanently invalid."""


class GeminiService:
    """Wrapper around the official Google Gen AI SDK (`google-genai`) with safe retries."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._client: Optional[genai.Client] = None
        self._client_key: Optional[str] = None

    def is_configured(self) -> bool:
        return bool((settings.GOOGLE_API_KEY or "").strip())

    @property
    def client(self) -> genai.Client:
        key = (settings.GOOGLE_API_KEY or "").strip()
        if not key:
            raise GeminiConfigError("GOOGLE_API_KEY is not configured on the backend.")
        with self._lock:
            if self._client is None or self._client_key != key:
                self._client = genai.Client(
                    api_key=key,
                    http_options=types.HttpOptions(timeout=int(settings.GEMINI_TIMEOUT_MS or 30000)),
                )
                self._client_key = key
            return self._client

    @staticmethod
    def _is_permanent_config_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        return any(
            tok in msg
            for tok in (
                "api_key_invalid",
                "api key not valid",
                "permission_denied",
                "unauthenticated",
                "401",
                "403",
            )
        )

    @staticmethod
    def _is_model_unavailable(exc: Exception) -> bool:
        msg = str(exc).lower()
        return "404" in msg or "not_found" in msg or "no longer available" in msg

    @staticmethod
    def _is_quota_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        return "429" in msg or "resource_exhausted" in msg or "quota" in msg or "rate limit" in msg

    @staticmethod
    def _is_daily_quota_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        return "per day" in msg or "generaterequestsperday" in msg

    @staticmethod
    def _is_retryable_transient(exc: Exception) -> bool:
        msg = str(exc).lower()
        return any(
            tok in msg
            for tok in ("500", "502", "503", "504", "timeout", "timed out", "unavailable", "connection")
        )

    def _call_with_backoff(self, fn, max_attempts: int = 3):
        last_exc: Optional[Exception] = None
        for attempt in range(max_attempts):
            try:
                return fn()
            except Exception as exc:
                last_exc = exc
                if self._is_permanent_config_error(exc):
                    raise GeminiConfigError("Gemini API authentication failed. Verify GOOGLE_API_KEY.") from exc
                if self._is_model_unavailable(exc):
                    raise GeminiServiceError(f"Configured Gemini model is unavailable: {exc}") from exc
                if self._is_daily_quota_error(exc):
                    raise GeminiQuotaError("Gemini API daily free-tier quota reached.") from exc
                if self._is_quota_error(exc):
                    if attempt == max_attempts - 1:
                        raise GeminiQuotaError(
                            "Gemini API rate limit reached. Please wait a moment and try again."
                        ) from exc
                    delay = (1.0 * (2**attempt)) + random.uniform(0.1, 0.4)
                    logger.warning("Gemini RPM limit hit (attempt %d/%d)", attempt + 1, max_attempts)
                    time.sleep(delay)
                    continue
                if self._is_retryable_transient(exc) and attempt < max_attempts - 1:
                    delay = (0.8 * (2**attempt)) + random.uniform(0.05, 0.3)
                    logger.warning("Transient Gemini error (attempt %d/%d): %s", attempt + 1, max_attempts, type(exc).__name__)
                    time.sleep(delay)
                    continue
                raise GeminiServiceError(f"Gemini API request failed: {exc}") from exc
        raise GeminiServiceError(f"Gemini API request failed: {last_exc}")

    def embed_texts(
        self,
        texts: Sequence[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> List[List[float]]:
        """Generate normalized vectors via configured Gemini embedding model & dimension."""
        if not texts:
            return []

        model_name = (settings.GEMINI_EMBEDDING_MODEL or "gemini-embedding-001").strip()
        dim = int(settings.EMBEDDING_DIMENSION or 768)
        cleaned = [t.replace("\x00", "").replace("\n", " ").strip() or " " for t in texts]

        vectors: List[List[float]] = []
        batch_size = 25
        for start in range(0, len(cleaned), batch_size):
            batch = cleaned[start : start + batch_size]

            def _run_batch():
                return self.client.models.embed_content(
                    model=model_name,
                    contents=batch if len(batch) > 1 else batch[0],
                    config=types.EmbedContentConfig(
                        task_type=task_type,
                        output_dimensionality=dim,
                    ),
                )

            response = self._call_with_backoff(_run_batch, max_attempts=3)
            embs = getattr(response, "embeddings", None) or []
            if len(embs) != len(batch):
                raise GeminiServiceError(
                    f"Unexpected embedding count from {model_name}: expected {len(batch)}, got {len(embs)}."
                )
            for item in embs:
                vals = list(getattr(item, "values", []) or [])
                if len(vals) != dim:
                    raise GeminiServiceError(
                        f"Embedding dimension mismatch for {model_name}: expected {dim}, got {len(vals)}."
                    )
                vectors.append([float(v) for v in vals])
        return vectors

    def embed_query(self, query: str) -> List[float]:
        return self.embed_texts([query], task_type="RETRIEVAL_QUERY")[0]

    def _generation_candidates(self) -> List[str]:
        candidates: List[str] = []
        for candidate in [settings.GEMINI_MODEL, *settings.gemini_fallback_models]:
            name = (candidate or "").strip()
            if name and name not in candidates:
                candidates.append(name)
        return candidates

    def generate_content(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
        image_mime_type: Optional[str] = None,
        temperature: float = 0.35,
    ) -> str:
        """Generate grounded response using configured Gemini model and explicit fallback list."""
        candidates = self._generation_candidates()
        if not candidates:
            raise GeminiConfigError("No GEMINI_MODEL configured.")

        contents: Union[str, List[object]]
        if image_bytes and image_mime_type:
            contents = [
                prompt,
                types.Part.from_bytes(data=image_bytes, mime_type=image_mime_type),
            ]
        else:
            contents = prompt

        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
        )

        last_err: Optional[Exception] = None
        last_quota_err: Optional[GeminiQuotaError] = None

        for model_name in candidates:
            try:
                def _run_gen():
                    return self.client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=config,
                    )

                res = self._call_with_backoff(_run_gen, max_attempts=2)
                text = (getattr(res, "text", None) or "").strip()
                if text:
                    return text
            except GeminiConfigError:
                raise
            except GeminiQuotaError as q_exc:
                last_quota_err = q_exc
                logger.warning("Gemini model %s quota reached; trying configured fallback.", model_name)
                continue
            except (APIError, GeminiServiceError, Exception) as exc:
                last_err = exc
                logger.warning("Gemini model %s failed (%s); trying next configured model.", model_name, type(exc).__name__)
                continue

        if last_quota_err and last_err is None:
            raise last_quota_err
        if last_err:
            raise last_err
        if last_quota_err:
            raise last_quota_err
        raise GeminiServiceError("Gemini returned an empty response.")


gemini_service = GeminiService()
