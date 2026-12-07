from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Tuple
import uuid

from google.api_core.exceptions import FailedPrecondition, InvalidArgument
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter
from google.cloud.firestore_v1.base_vector_query import DistanceMeasure
from google.cloud.firestore_v1.vector import Vector

from app.core.config import settings
from app.core.firebase import get_firestore_client

logger = logging.getLogger(__name__)

_MAX_BATCH_OPS = 400


class VectorIndexMissingError(RuntimeError):
    """Raised when Firestore native vector index has not been created or is still building."""

    def __init__(self, message: str, gcloud_command: str, is_building: bool = False) -> None:
        super().__init__(message)
        self.gcloud_command = gcloud_command
        self.is_building = is_building


def _to_datetime(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return None


def _build_missing_index_command(has_document_filter: bool) -> str:
    project_id = settings.FIREBASE_PROJECT_ID or "ai-doc-c5de0"
    dim = int(settings.EMBEDDING_DIMENSION or 768)
    doc_field = " \\\n  --field-config=field-path=document_id,order=ASCENDING" if has_document_filter else ""
    return (
        f"gcloud firestore indexes composite create \\\n"
        f"  --project={project_id} \\\n"
        f"  --collection-group=document_chunks \\\n"
        f"  --query-scope=COLLECTION \\\n"
        f"  --field-config=field-path=user_id,order=ASCENDING"
        f"{doc_field} \\\n"
        f"  --field-config=field-path=embedding,vector-config='{{\"dimension\":{dim},\"flat\":{{}}}}'"
    )


class FirestoreRepository:
    """User-scoped Cloud Firestore persistence and native vector search repository."""

    @property
    def db(self) -> firestore.Client:
        return get_firestore_client()

    # ------------------------------------------------------------------
    # Users, Settings, Usage & Activity
    # ------------------------------------------------------------------
    def _user_ref(self, uid: str):
        return self.db.collection("users").document(uid)

    def _settings_ref(self, uid: str):
        return self._user_ref(uid).collection("settings").document("preferences")

    def upsert_user_from_claims(
        self,
        uid: str,
        email: str,
        display_name: Optional[str],
        photo_url: Optional[str],
        email_verified: bool,
        sign_in_provider: Optional[str],
    ) -> Dict[str, Any]:
        ref = self._user_ref(uid)
        snap = ref.get()
        now = datetime.now(timezone.utc)

        if snap.exists:
            data = snap.to_dict() or {}
            updates: Dict[str, Any] = {
                "email": email,
                "email_verified": email_verified,
                "sign_in_provider": sign_in_provider or data.get("sign_in_provider"),
                "last_login_at": firestore.SERVER_TIMESTAMP,
                "updated_at": firestore.SERVER_TIMESTAMP,
            }
            if display_name and display_name != data.get("display_name"):
                updates["display_name"] = display_name
            if photo_url is not None and photo_url != data.get("photo_url"):
                updates["photo_url"] = photo_url
            ref.set(updates, merge=True)
            data.update(
                {
                    "id": uid,
                    "firebase_uid": uid,
                    "email": email,
                    "display_name": updates.get("display_name", data.get("display_name")),
                    "photo_url": updates.get("photo_url", data.get("photo_url")),
                    "email_verified": email_verified,
                    "sign_in_provider": updates["sign_in_provider"],
                    "created_at": _to_datetime(data.get("created_at")) or now,
                }
            )
            return data

        new_user = {
            "id": uid,
            "firebase_uid": uid,
            "email": email,
            "display_name": display_name or email.split("@")[0],
            "photo_url": photo_url,
            "email_verified": email_verified,
            "sign_in_provider": sign_in_provider,
            "usage": {
                "document_count": 0,
                "chat_count": 0,
                "total_storage_bytes": 0,
            },
            "created_at": firestore.SERVER_TIMESTAMP,
            "updated_at": firestore.SERVER_TIMESTAMP,
            "last_login_at": firestore.SERVER_TIMESTAMP,
        }
        ref.set(new_user, merge=True)
        self._settings_ref(uid).set(
            {
                "theme": "dark",
                "default_document_scope": "active",
                "updated_at": firestore.SERVER_TIMESTAMP,
            },
            merge=True,
        )
        new_user["created_at"] = now
        return new_user

    def get_user_settings(self, uid: str) -> Dict[str, Any]:
        snap = self._settings_ref(uid).get()
        if snap.exists:
            data = snap.to_dict() or {}
            data.pop("updated_at", None)
            return data
        return {"theme": "dark", "default_document_scope": "active"}

    def update_user_settings(self, uid: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        clean = {k: v for k, v in updates.items() if k in {"theme", "default_document_scope"} and v is not None}
        clean["updated_at"] = firestore.SERVER_TIMESTAMP
        self._settings_ref(uid).set(clean, merge=True)
        return self.get_user_settings(uid)

    def get_user_usage(self, uid: str) -> Dict[str, Any]:
        snap = self._user_ref(uid).get()
        if not snap.exists:
            return {"document_count": 0, "chat_count": 0, "total_storage_bytes": 0}
        data = snap.to_dict() or {}
        usage = data.get("usage") or {}
        return {
            "document_count": int(usage.get("document_count", 0) or 0),
            "chat_count": int(usage.get("chat_count", 0) or 0),
            "total_storage_bytes": int(usage.get("total_storage_bytes", 0) or 0),
        }

    def adjust_user_usage(
        self,
        uid: str,
        doc_delta: int = 0,
        chat_delta: int = 0,
        storage_delta: int = 0,
    ) -> None:
        try:
            updates: Dict[str, Any] = {"updated_at": firestore.SERVER_TIMESTAMP}
            if doc_delta:
                updates["usage.document_count"] = firestore.Increment(doc_delta)
            if chat_delta:
                updates["usage.chat_count"] = firestore.Increment(chat_delta)
            if storage_delta:
                updates["usage.total_storage_bytes"] = firestore.Increment(storage_delta)
            self._user_ref(uid).set(updates, merge=True)
        except Exception as exc:
            logger.debug("Usage counter update skipped: %s", exc)

    def record_activity(
        self,
        uid: str,
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        try:
            act_id = str(uuid.uuid4())
            self._user_ref(uid).collection("activity").document(act_id).set(
                {
                    "id": act_id,
                    "user_id": uid,
                    "action": action,
                    "resource_type": resource_type,
                    "resource_id": resource_id,
                    "details": details or {},
                    "created_at": firestore.SERVER_TIMESTAMP,
                }
            )
        except Exception as exc:
            logger.debug("Activity write skipped: %s", exc)

    def list_activity(self, uid: str, limit: int = 30) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(limit, 100))
        docs = (
            self._user_ref(uid)
            .collection("activity")
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(safe_limit)
            .stream()
        )
        return [d.to_dict() for d in docs if d.exists]

    # ------------------------------------------------------------------
    # Documents (users/{uid}/documents/{documentId})
    # ------------------------------------------------------------------
    def _docs_col(self, uid: str):
        return self._user_ref(uid).collection("documents")

    def create_document(self, uid: str, doc_data: Dict[str, Any]) -> Dict[str, Any]:
        doc_id = doc_data["id"]
        now = datetime.now(timezone.utc)
        payload = {
            **doc_data,
            "user_id": uid,
            "created_at": firestore.SERVER_TIMESTAMP,
            "updated_at": firestore.SERVER_TIMESTAMP,
        }
        self._docs_col(uid).document(doc_id).set(payload)
        self.adjust_user_usage(
            uid,
            doc_delta=1,
            storage_delta=int(doc_data.get("file_size") or 0),
        )
        result = dict(payload)
        result["created_at"] = now
        result["updated_at"] = now
        return result

    def get_document(self, uid: str, doc_id: str) -> Optional[Dict[str, Any]]:
        snap = self._docs_col(uid).document(doc_id).get()
        if not snap.exists:
            return None
        data = snap.to_dict() or {}
        if data.get("user_id") != uid:
            return None
        return data

    def find_document_by_ref(self, uid: str, file_ref: str) -> Optional[Dict[str, Any]]:
        direct = self.get_document(uid, file_ref)
        if direct:
            return direct
        matches = (
            self._docs_col(uid)
            .where(filter=FieldFilter("filename", "==", file_ref))
            .limit(1)
            .stream()
        )
        for snap in matches:
            data = snap.to_dict() or {}
            if data.get("user_id") == uid:
                return data
        return None

    def find_document_by_filename(
        self,
        uid: str,
        filename: str,
        exclude_doc_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        matches = (
            self._docs_col(uid)
            .where(filter=FieldFilter("filename", "==", filename))
            .limit(5)
            .stream()
        )
        for snap in matches:
            data = snap.to_dict() or {}
            if exclude_doc_id and data.get("id") == exclude_doc_id:
                continue
            return data
        return None

    def list_documents(
        self,
        uid: str,
        limit: int = 100,
        start_after_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(limit, 200))
        query = (
            self._docs_col(uid)
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(safe_limit)
        )
        if start_after_id:
            cursor_snap = self._docs_col(uid).document(start_after_id).get()
            if cursor_snap.exists:
                query = query.start_after(cursor_snap)

        results: List[Dict[str, Any]] = []
        for snap in query.stream():
            data = snap.to_dict() or {}
            if data.get("status") != "deleting":
                results.append(data)
        return results

    def update_document(self, uid: str, doc_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        ref = self._docs_col(uid).document(doc_id)
        payload = {**updates, "updated_at": firestore.SERVER_TIMESTAMP}
        ref.set(payload, merge=True)
        return self.get_document(uid, doc_id)

    def claim_document_for_processing(self, uid: str, doc_id: str) -> Optional[Dict[str, Any]]:
        """Atomically claim a document for processing with bounded retry guard."""
        ref = self._docs_col(uid).document(doc_id)
        transaction = self.db.transaction()
        max_attempts = max(1, int(settings.MAX_PROCESSING_ATTEMPTS or 3))

        @firestore.transactional
        def _txn(txn, doc_ref):
            snap = doc_ref.get(transaction=txn)
            if not snap.exists:
                return None
            data = snap.to_dict() or {}
            if data.get("user_id") != uid or data.get("status") == "deleting":
                return None
            attempts = int(data.get("attempt_count", 0) or 0)
            if attempts >= max_attempts:
                txn.update(
                    doc_ref,
                    {
                        "status": "failed",
                        "indexing_status": "failed",
                        "error_message": f"Exceeded maximum processing attempts ({max_attempts}). Click Retry to try again.",
                        "processing_error": f"Exceeded maximum processing attempts ({max_attempts}).",
                        "updated_at": firestore.SERVER_TIMESTAMP,
                    },
                )
                return None

            next_attempt = attempts + 1
            txn.update(
                doc_ref,
                {
                    "status": "processing",
                    "processing_progress": 20,
                    "extraction_status": "extracting",
                    "indexing_status": "indexing",
                    "error_message": None,
                    "processing_error": None,
                    "attempt_count": next_attempt,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                },
            )
            data["status"] = "processing"
            data["attempt_count"] = next_attempt
            return data

        return _txn(transaction, ref)

    def list_interrupted_documents(self, limit: int = 15) -> List[Dict[str, Any]]:
        """Find interrupted uploaded/queued/processing documents for bounded startup recovery."""
        results: List[Dict[str, Any]] = []
        max_attempts = max(1, int(settings.MAX_PROCESSING_ATTEMPTS or 3))
        for target_status in ("uploaded", "queued", "processing"):
            try:
                snaps = (
                    self.db.collection_group("documents")
                    .where(filter=FieldFilter("status", "==", target_status))
                    .limit(limit)
                    .stream()
                )
                for snap in snaps:
                    data = snap.to_dict() or {}
                    attempts = int(data.get("attempt_count", 0) or 0)
                    if data.get("id") and data.get("user_id") and attempts < max_attempts:
                        results.append(data)
            except FailedPrecondition as exc:
                logger.info("Interrupted job scan waiting on documents.status collection-group index: %s", exc)
                break
            except Exception as exc:
                logger.warning("Interrupted document scan skipped (%s): %s", target_status, exc)
                break
        return results[:limit]

    def delete_document_record(self, uid: str, doc_id: str, file_size: int = 0) -> None:
        self._docs_col(uid).document(doc_id).delete()
        self.adjust_user_usage(uid, doc_delta=-1, storage_delta=-max(0, int(file_size or 0)))

    # ------------------------------------------------------------------
    # Document Chunks & Native Firestore Vector Search
    # ------------------------------------------------------------------
    def _chunks_col(self):
        return self.db.collection("document_chunks")

    def replace_document_chunks(
        self,
        uid: str,
        doc_id: str,
        chunks: List[Dict[str, Any]],
    ) -> int:
        """Idempotently store chunks with Vector embeddings and remove excess stale chunks."""
        col = self._chunks_col()
        existing_snaps = list(
            col.where(filter=FieldFilter("user_id", "==", uid))
            .where(filter=FieldFilter("document_id", "==", doc_id))
            .stream()
        )
        new_ids = {c["id"] for c in chunks}
        stale_refs = [s.reference for s in existing_snaps if s.id not in new_ids]

        ops: List[Tuple[str, Any, Optional[Dict[str, Any]]]] = []
        for chunk in chunks:
            doc_payload = {
                "id": chunk["id"],
                "user_id": uid,
                "document_id": doc_id,
                "filename": chunk["filename"],
                "chunk_index": int(chunk["chunk_index"]),
                "page_number": int(chunk["page_number"]),
                "total_pages": int(chunk["total_pages"]),
                "text": chunk["text"],
                "embedding": Vector(chunk["embedding"]),
                "embedding_model": chunk["embedding_model"],
                "embedding_dimension": int(chunk["embedding_dimension"]),
                "created_at": firestore.SERVER_TIMESTAMP,
            }
            ops.append(("set", col.document(chunk["id"]), doc_payload))

        for ref in stale_refs:
            ops.append(("delete", ref, None))

        for start in range(0, len(ops), _MAX_BATCH_OPS):
            batch = self.db.batch()
            for kind, ref, payload in ops[start : start + _MAX_BATCH_OPS]:
                if kind == "set":
                    batch.set(ref, payload)
                else:
                    batch.delete(ref)
            batch.commit()

        return len(chunks)

    def rename_document_chunks(self, uid: str, doc_id: str, new_filename: str) -> None:
        snaps = list(
            self._chunks_col()
            .where(filter=FieldFilter("user_id", "==", uid))
            .where(filter=FieldFilter("document_id", "==", doc_id))
            .stream()
        )
        for start in range(0, len(snaps), _MAX_BATCH_OPS):
            batch = self.db.batch()
            for snap in snaps[start : start + _MAX_BATCH_OPS]:
                batch.update(snap.reference, {"filename": new_filename})
            batch.commit()

    def delete_document_chunks(
        self,
        uid: str,
        document_id: Optional[str] = None,
        filename: Optional[str] = None,
    ) -> int:
        if not uid:
            return 0
        query = self._chunks_col().where(filter=FieldFilter("user_id", "==", uid))
        if document_id:
            query = query.where(filter=FieldFilter("document_id", "==", document_id))
        elif filename:
            query = query.where(filter=FieldFilter("filename", "==", filename))

        snaps = list(query.stream())
        for start in range(0, len(snaps), _MAX_BATCH_OPS):
            batch = self.db.batch()
            for snap in snaps[start : start + _MAX_BATCH_OPS]:
                batch.delete(snap.reference)
            batch.commit()
        return len(snaps)

    def vector_search_chunks(
        self,
        uid: str,
        query_embedding: List[float],
        n_results: int = 6,
        document_id: Optional[str] = None,
    ) -> List[Tuple[str, float]]:
        """Run Firestore native COSINE nearest-neighbor vector search scoped strictly to user_id."""
        if not uid or not query_embedding:
            return []

        base_query = self._chunks_col().where(filter=FieldFilter("user_id", "==", uid))
        if document_id:
            base_query = base_query.where(filter=FieldFilter("document_id", "==", document_id))

        vector_query = base_query.find_nearest(
            vector_field="embedding",
            query_vector=Vector(query_embedding),
            distance_measure=DistanceMeasure.COSINE,
            limit=max(1, min(int(n_results), 30)),
            distance_result_field="vector_distance",
        )

        try:
            docs = vector_query.get()
            results: List[Tuple[str, float]] = []
            seen_texts: set[str] = set()
            for snap in docs:
                data = snap.to_dict() or {}
                if data.get("user_id") != uid:
                    continue
                if document_id and data.get("document_id") != document_id:
                    continue
                text = (data.get("text") or "").strip()
                dist = float(data.get("vector_distance", 0.0) or 0.0)
                if text and text not in seen_texts:
                    seen_texts.add(text)
                    results.append((text, dist))
            return results
        except (FailedPrecondition, InvalidArgument) as exc:
            err_lower = str(exc).lower()
            is_building = "building" in err_lower or "not ready" in err_lower
            cmd = _build_missing_index_command(has_document_filter=bool(document_id))
            logger.error("Firestore vector index error for document_chunks: %s", exc)
            msg = (
                "Firestore vector index is still building. Please wait 1-2 minutes and retry."
                if is_building
                else (
                    "Firestore vector index is missing for document search. "
                    "Deploy indexes with `npx firebase-tools deploy --only firestore:indexes --project ai-doc-c5de0`."
                )
            )
            raise VectorIndexMissingError(message=msg, gcloud_command=cmd, is_building=is_building) from exc

    def fetch_page_chunks(
        self,
        uid: str,
        target_page: int,
        document_id: Optional[str] = None,
        limit: int = 12,
    ) -> List[str]:
        query = (
            self._chunks_col()
            .where(filter=FieldFilter("user_id", "==", uid))
            .where(filter=FieldFilter("page_number", "==", int(target_page)))
        )
        if document_id:
            query = query.where(filter=FieldFilter("document_id", "==", document_id))
        try:
            snaps = list(query.order_by("chunk_index").limit(limit).stream())
        except FailedPrecondition:
            snaps = list(query.limit(limit).stream())
            snaps.sort(key=lambda s: int((s.to_dict() or {}).get("chunk_index", 0) or 0))
        return [(s.to_dict() or {}).get("text", "") for s in snaps if (s.to_dict() or {}).get("text")]

    def fetch_recent_user_chunks(
        self,
        uid: str,
        document_id: Optional[str] = None,
        limit: int = 10,
    ) -> List[str]:
        query = self._chunks_col().where(filter=FieldFilter("user_id", "==", uid))
        if document_id:
            query = query.where(filter=FieldFilter("document_id", "==", document_id))
        try:
            snaps = list(
                query.order_by("chunk_index", direction=firestore.Query.ASCENDING)
                .limit(limit)
                .stream()
            )
        except FailedPrecondition:
            snaps = list(query.limit(limit).stream())
        return [(s.to_dict() or {}).get("text", "") for s in snaps if (s.to_dict() or {}).get("text")]

    # ------------------------------------------------------------------
    # Chats & Messages (users/{uid}/chats/{chatId}/messages/{messageId})
    # ------------------------------------------------------------------
    def _chats_col(self, uid: str):
        return self._user_ref(uid).collection("chats")

    def _messages_col(self, uid: str, chat_id: str):
        return self._chats_col(uid).document(chat_id).collection("messages")

    def list_conversations(
        self,
        uid: str,
        limit: int = 100,
        start_after_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(limit, 200))
        query = (
            self._chats_col(uid)
            .order_by("updated_at", direction=firestore.Query.DESCENDING)
            .limit(safe_limit)
        )
        if start_after_id:
            cursor_snap = self._chats_col(uid).document(start_after_id).get()
            if cursor_snap.exists:
                query = query.start_after(cursor_snap)
        return [s.to_dict() for s in query.stream() if s.exists]

    def create_conversation(
        self,
        uid: str,
        title: str = "New Conversation",
        document_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        conv_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        payload = {
            "id": conv_id,
            "user_id": uid,
            "title": (title or "New Conversation").strip()[:255] or "New Conversation",
            "document_id": document_id,
            "message_count": 0,
            "created_at": firestore.SERVER_TIMESTAMP,
            "updated_at": firestore.SERVER_TIMESTAMP,
        }
        self._chats_col(uid).document(conv_id).set(payload)
        self.adjust_user_usage(uid, chat_delta=1)
        result = dict(payload)
        result["created_at"] = now
        result["updated_at"] = now
        return result

    def get_conversation(self, uid: str, chat_id: str) -> Optional[Dict[str, Any]]:
        snap = self._chats_col(uid).document(chat_id).get()
        if not snap.exists:
            return None
        data = snap.to_dict() or {}
        if data.get("user_id") != uid:
            return None
        return data

    def update_conversation(self, uid: str, chat_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        ref = self._chats_col(uid).document(chat_id)
        if not ref.get().exists:
            return None
        payload = {**updates, "updated_at": firestore.SERVER_TIMESTAMP}
        ref.set(payload, merge=True)
        return self.get_conversation(uid, chat_id)

    def delete_conversation(self, uid: str, chat_id: str) -> bool:
        conv_ref = self._chats_col(uid).document(chat_id)
        if not conv_ref.get().exists:
            return False

        msg_snaps = list(self._messages_col(uid, chat_id).stream())
        for start in range(0, len(msg_snaps), _MAX_BATCH_OPS):
            batch = self.db.batch()
            for snap in msg_snaps[start : start + _MAX_BATCH_OPS]:
                batch.delete(snap.reference)
            batch.commit()

        conv_ref.delete()
        self.adjust_user_usage(uid, chat_delta=-1)
        return True

    def list_messages(self, uid: str, chat_id: str, limit: int = 200) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(limit, 500))
        snaps = (
            self._messages_col(uid, chat_id)
            .order_by("created_at", direction=firestore.Query.ASCENDING)
            .limit(safe_limit)
            .stream()
        )
        return [s.to_dict() for s in snaps if s.exists]

    def save_message(
        self,
        uid: str,
        chat_id: str,
        role: str,
        content: str,
        sources: Optional[List[str]] = None,
        document_id: Optional[str] = None,
        document_filename: Optional[str] = None,
        duration: Optional[str] = None,
        is_error: bool = False,
        message_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        msg_id = message_id or str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        payload = {
            "id": msg_id,
            "conversation_id": chat_id,
            "user_id": uid,
            "role": role,
            "content": content,
            "sources": list(sources or []),
            "document_id": document_id,
            "document_filename": document_filename,
            "feedback": None,
            "duration": duration,
            "is_error": bool(is_error),
            "created_at": firestore.SERVER_TIMESTAMP,
        }
        msg_ref = self._messages_col(uid, chat_id).document(msg_id)
        existing = msg_ref.get().exists
        msg_ref.set(payload, merge=True)

        conv_updates: Dict[str, Any] = {"updated_at": firestore.SERVER_TIMESTAMP}
        if not existing:
            conv_updates["message_count"] = firestore.Increment(1)
        self._chats_col(uid).document(chat_id).set(conv_updates, merge=True)

        result = dict(payload)
        result["created_at"] = now
        return result

    def _find_owned_message_ref(self, uid: str, message_id: str):
        try:
            snaps = list(
                self.db.collection_group("messages")
                .where(filter=FieldFilter("user_id", "==", uid))
                .where(filter=FieldFilter("id", "==", message_id))
                .limit(1)
                .stream()
            )
            if snaps:
                return snaps[0].reference
        except FailedPrecondition:
            logger.debug("messages collection_group index unavailable; using per-chat lookup.")

        chat_snaps = (
            self._chats_col(uid)
            .order_by("updated_at", direction=firestore.Query.DESCENDING)
            .limit(50)
            .stream()
        )
        for chat_snap in chat_snaps:
            msg_ref = self._messages_col(uid, chat_snap.id).document(message_id)
            msg_snap = msg_ref.get()
            if msg_snap.exists and (msg_snap.to_dict() or {}).get("user_id") == uid:
                return msg_ref
        return None

    def update_message_feedback(self, uid: str, message_id: str, feedback: Optional[str]) -> Optional[Dict[str, Any]]:
        ref = self._find_owned_message_ref(uid, message_id)
        if not ref:
            return None
        ref.update({"feedback": feedback})
        return {"id": message_id, "feedback": feedback}

    def delete_message(self, uid: str, message_id: str) -> bool:
        ref = self._find_owned_message_ref(uid, message_id)
        if not ref:
            return False
        conv_ref = ref.parent.parent
        ref.delete()
        if conv_ref is not None:
            conv_ref.set(
                {
                    "message_count": firestore.Increment(-1),
                    "updated_at": firestore.SERVER_TIMESTAMP,
                },
                merge=True,
            )
        return True

    def clear_user_document_references_in_chats(self, uid: str, doc_id: Optional[str] = None) -> None:
        query = self._chats_col(uid)
        if doc_id:
            query = query.where(filter=FieldFilter("document_id", "==", doc_id))
        snaps = list(query.limit(200).stream())
        for snap in snaps:
            data = snap.to_dict() or {}
            if data.get("document_id") and (doc_id is None or data.get("document_id") == doc_id):
                snap.reference.update({"document_id": None})


firestore_repo = FirestoreRepository()
