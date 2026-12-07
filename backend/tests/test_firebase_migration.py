from contextlib import ExitStack
from io import BytesIO
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

from docx import Document as DocxDocument
from fastapi.testclient import TestClient
import pymupdf as fitz
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.repositories.firestore_repo import VectorIndexMissingError  # noqa: E402
from app.services.document_processor import get_document_processor  # noqa: E402
from app.services.gemini_service import GeminiQuotaError  # noqa: E402
from app.services.storage_service import StorageConnectionError, StorageQuotaError  # noqa: E402


class InMemoryFirestoreRepo:
    """Isolated in-memory mirror of FirestoreRepository for unit & ownership tests."""

    def __init__(self) -> None:
        self.users = {}
        self.settings = {}
        self.docs = {}
        self.chunks = {}
        self.chats = {}
        self.messages = {}
        self.activity = []

    def upsert_user_from_claims(self, uid, email, display_name, photo_url, email_verified, sign_in_provider):
        user = {
            "id": uid,
            "firebase_uid": uid,
            "email": email,
            "display_name": display_name,
            "photo_url": photo_url,
            "email_verified": email_verified,
            "sign_in_provider": sign_in_provider,
            "usage": self.users.get(uid, {}).get("usage", {"document_count": 0, "chat_count": 0, "total_storage_bytes": 0}),
        }
        self.users[uid] = user
        self.settings.setdefault(uid, {"theme": "dark", "default_document_scope": "active"})
        return user

    def get_user_settings(self, uid):
        return dict(self.settings.get(uid, {"theme": "dark", "default_document_scope": "active"}))

    def update_user_settings(self, uid, updates):
        cur = self.get_user_settings(uid)
        cur.update(updates)
        self.settings[uid] = cur
        return cur

    def get_user_usage(self, uid):
        return dict(self.users.get(uid, {}).get("usage", {"document_count": 0, "chat_count": 0, "total_storage_bytes": 0}))

    def record_activity(self, uid, action, resource_type, resource_id=None, details=None):
        self.activity.append({"user_id": uid, "action": action, "resource_type": resource_type, "resource_id": resource_id})

    def list_activity(self, uid, limit=30):
        return [a for a in self.activity if a["user_id"] == uid][:limit]

    def create_document(self, uid, doc_data):
        d = {**doc_data, "user_id": uid}
        self.docs[(uid, d["id"])] = d
        return d

    def get_document(self, uid, doc_id):
        d = self.docs.get((uid, doc_id))
        return dict(d) if d and d.get("user_id") == uid else None

    def find_document_by_ref(self, uid, file_ref):
        direct = self.get_document(uid, file_ref)
        if direct:
            return direct
        for (u, _), d in self.docs.items():
            if u == uid and d.get("filename") == file_ref:
                return dict(d)
        return None

    def find_document_by_filename(self, uid, filename, exclude_doc_id=None):
        for (u, did), d in self.docs.items():
            if u == uid and did != exclude_doc_id and d.get("filename") == filename:
                return dict(d)
        return None

    def list_documents(self, uid, limit=100, start_after_id=None):
        return [dict(d) for (u, _), d in self.docs.items() if u == uid and d.get("status") != "deleting"][:limit]

    def update_document(self, uid, doc_id, updates):
        if (uid, doc_id) not in self.docs:
            return None
        self.docs[(uid, doc_id)].update(updates)
        return dict(self.docs[(uid, doc_id)])

    def claim_document_for_processing(self, uid, doc_id):
        doc = self.docs.get((uid, doc_id))
        if not doc or doc.get("status") == "deleting":
            return None
        doc["status"] = "processing"
        doc["attempt_count"] = int(doc.get("attempt_count", 0)) + 1
        return dict(doc)

    def delete_document_record(self, uid, doc_id, file_size=0):
        self.docs.pop((uid, doc_id), None)

    def replace_document_chunks(self, uid, doc_id, chunks):
        for cid in [k for k, v in list(self.chunks.items()) if v["user_id"] == uid and v["document_id"] == doc_id]:
            del self.chunks[cid]
        for c in chunks:
            self.chunks[c["id"]] = {**c, "user_id": uid, "document_id": doc_id}
        return len(chunks)

    def rename_document_chunks(self, uid, doc_id, new_filename):
        for c in self.chunks.values():
            if c["user_id"] == uid and c["document_id"] == doc_id:
                c["filename"] = new_filename

    def delete_document_chunks(self, uid, document_id=None, filename=None):
        removed = 0
        for cid in list(self.chunks.keys()):
            c = self.chunks[cid]
            if c["user_id"] != uid:
                continue
            if document_id and c["document_id"] != document_id:
                continue
            if filename and not document_id and c["filename"] != filename:
                continue
            del self.chunks[cid]
            removed += 1
        return removed

    def vector_search_chunks(self, uid, query_embedding, n_results=6, document_id=None):
        out = []
        for c in self.chunks.values():
            if c["user_id"] != uid:
                continue
            if document_id and c["document_id"] != document_id:
                continue
            out.append((c["text"], 0.12))
        return out[:n_results]

    def fetch_page_chunks(self, uid, target_page, document_id=None, limit=12):
        return [
            c["text"]
            for c in self.chunks.values()
            if c["user_id"] == uid
            and int(c["page_number"]) == int(target_page)
            and (not document_id or c["document_id"] == document_id)
        ][:limit]

    def fetch_recent_user_chunks(self, uid, document_id=None, limit=10):
        return [
            c["text"]
            for c in self.chunks.values()
            if c["user_id"] == uid and (not document_id or c["document_id"] == document_id)
        ][:limit]

    def list_conversations(self, uid, limit=100, start_after_id=None):
        return [dict(c) for (u, _), c in self.chats.items() if u == uid][:limit]

    def create_conversation(self, uid, title="New Conversation", document_id=None):
        cid = str(uuid.uuid4())
        c = {"id": cid, "user_id": uid, "title": title, "document_id": document_id, "message_count": 0}
        self.chats[(uid, cid)] = c
        return dict(c)

    def get_conversation(self, uid, chat_id):
        c = self.chats.get((uid, chat_id))
        return dict(c) if c and c.get("user_id") == uid else None

    def update_conversation(self, uid, chat_id, updates):
        if (uid, chat_id) not in self.chats:
            return None
        self.chats[(uid, chat_id)].update(updates)
        return dict(self.chats[(uid, chat_id)])

    def delete_conversation(self, uid, chat_id):
        if (uid, chat_id) not in self.chats:
            return False
        del self.chats[(uid, chat_id)]
        self.messages = {k: v for k, v in self.messages.items() if not (v["user_id"] == uid and v["conversation_id"] == chat_id)}
        return True

    def list_messages(self, uid, chat_id, limit=200):
        return [dict(m) for m in self.messages.values() if m["user_id"] == uid and m["conversation_id"] == chat_id][:limit]

    def save_message(self, uid, chat_id, role, content, sources=None, document_id=None, document_filename=None, duration=None, is_error=False, message_id=None):
        mid = message_id or str(uuid.uuid4())
        m = {
            "id": mid,
            "conversation_id": chat_id,
            "user_id": uid,
            "role": role,
            "content": content,
            "sources": list(sources or []),
            "document_id": document_id,
            "document_filename": document_filename,
            "feedback": None,
            "duration": duration,
            "is_error": is_error,
        }
        self.messages[mid] = m
        return dict(m)

    def update_message_feedback(self, uid, message_id, feedback):
        m = self.messages.get(message_id)
        if not m or m["user_id"] != uid:
            return None
        m["feedback"] = feedback
        return {"id": message_id, "feedback": feedback}

    def delete_message(self, uid, message_id):
        m = self.messages.get(message_id)
        if not m or m["user_id"] != uid:
            return False
        del self.messages[message_id]
        return True

    def clear_user_document_references_in_chats(self, uid, doc_id=None):
        for (u, _), c in self.chats.items():
            if u == uid and (doc_id is None or c.get("document_id") == doc_id):
                c["document_id"] = None


class InMemoryAppwriteStorageService:
    """In-memory mock matching AppwriteStorageService contract."""

    def __init__(self) -> None:
        self.files = {}
        self.bucket_id = "mock_appwrite_bucket"

    def is_configured(self):
        return True

    @staticmethod
    def new_file_id():
        return f"doc_{uuid.uuid4().hex[:28]}"

    def upload_from_path(self, local_path, storage_filename, mime_type=None, file_id=None):
        fid = file_id or self.new_file_id()
        data = Path(local_path).read_bytes()
        self.files[fid] = {"bytes": data, "name": storage_filename, "mime": mime_type}
        return {
            "appwrite_file_id": fid,
            "appwrite_bucket_id": self.bucket_id,
            "size_original": len(data),
            "mime_type": mime_type,
        }

    def file_exists(self, file_id):
        return file_id in self.files

    def download_bytes(self, file_id):
        return self.files[file_id]["bytes"]

    def download_to_temp_file(self, file_id, suffix=""):
        fd, name = tempfile.mkstemp(prefix="test_aazhi_", suffix=suffix)
        os.close(fd)
        p = Path(name)
        p.write_bytes(self.files[file_id]["bytes"])
        return p

    def iter_download_chunks(self, file_id, chunk_size=65536):
        data = self.files[file_id]["bytes"]
        for i in range(0, len(data), chunk_size):
            yield data[i : i + chunk_size]

    def delete_file(self, file_id):
        self.files.pop(file_id, None)


def _make_pdf_bytes(text: str = "Aazhi AI invoice total is $420.50 on page 1.") -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    return doc.tobytes()


def _make_docx_bytes(text: str = "Quarterly revenue report from DOCX.") -> bytes:
    d = DocxDocument()
    d.add_paragraph(text)
    tbl = d.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Item"
    tbl.cell(0, 1).text = "Amount"
    tbl.cell(1, 0).text = "Subscription"
    tbl.cell(1, 1).text = "$199"
    buf = BytesIO()
    d.save(buf)
    return buf.getvalue()


def _make_jpg_bytes() -> bytes:
    img = Image.new("RGB", (64, 48), color=(24, 90, 180))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


class TestAazhiProductionArchitecture(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = InMemoryFirestoreRepo()
        self.storage = InMemoryAppwriteStorageService()

    def _fake_verify(self, token: str):
        from fastapi import HTTPException

        if token == "expired-token":
            raise HTTPException(status_code=401, detail="Authentication token has expired. Please sign in again.")
        if token == "invalid-token":
            raise HTTPException(status_code=401, detail="Invalid authentication token.")
        if token == "unverified-token":
            return {
                "uid": "user_unverified",
                "email": "pending@example.com",
                "name": "Pending",
                "email_verified": False,
                "firebase": {"sign_in_provider": "password"},
            }
        if token == "user-beta-token":
            return {
                "uid": "user_beta",
                "email": "beta@example.com",
                "name": "Beta User",
                "email_verified": True,
                "firebase": {"sign_in_provider": "password"},
            }
        if token == "user-alpha-token":
            return {
                "uid": "user_alpha",
                "email": "alpha@example.com",
                "name": "Alpha User",
                "email_verified": True,
                "firebase": {"sign_in_provider": "google.com"},
            }
        raise HTTPException(status_code=401, detail="Invalid token")

    def _patch_backends(self):
        stack = ExitStack()
        processor = get_document_processor()

        def sync_enqueue(uid, doc_id):
            processor.process_stored_document(uid, doc_id)

        stack.enter_context(patch("app.core.auth.verify_firebase_token", side_effect=self._fake_verify))
        stack.enter_context(patch("app.core.auth.is_firestore_configured", return_value=True))
        for target in (
            "app.core.auth.firestore_repo",
            "app.api.auth.firestore_repo",
            "app.api.documents.firestore_repo",
            "app.api.chat.firestore_repo",
            "app.services.document_processor.firestore_repo",
            "app.services.rag_service.firestore_repo",
        ):
            stack.enter_context(patch(target, self.repo))
        for target in (
            "app.api.documents.storage_service",
            "app.services.document_processor.storage_service",
            "app.services.rag_service.storage_service",
        ):
            stack.enter_context(patch(target, self.storage))
        stack.enter_context(patch.object(processor, "enqueue_document", side_effect=sync_enqueue))
        return stack

    def test_no_legacy_sql_firebase_storage_or_ml_imports(self):
        forbidden = [
            "sqlalchemy",
            "alembic",
            "psycopg2",
            "psycopg",
            "pgvector",
            "chromadb",
            "boto3",
            "sentence_transformers",
            "torch",
            "firebase_admin.storage",
            "google.cloud.storage",
        ]
        loaded = [mod for mod in forbidden if mod in sys.modules]
        self.assertEqual(loaded, [], f"Forbidden legacy modules loaded: {loaded}")

    def test_health_and_cors_preflight(self):
        client = TestClient(app)
        res = client.get("/api/health")
        self.assertIn(res.status_code, (200, 503))
        body = res.json()
        self.assertEqual(body["database"], "firestore")
        self.assertEqual(body["storage"], "appwrite")
        self.assertNotIn("GOOGLE_API_KEY", res.text)
        self.assertNotIn("APPWRITE_API_KEY", res.text)
        self.assertNotIn("private_key", res.text)

        for origin in (
            "https://smart-doc-hl9y.vercel.app",
            "https://smart-doc-sigma-lake.vercel.app",
            "http://localhost:3000",
            "http://localhost:3001",
        ):
            opt = client.options(
                "/api/documents/upload",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Authorization, Content-Type",
                },
            )
            self.assertEqual(opt.status_code, 200)
            self.assertEqual(opt.headers.get("access-control-allow-origin"), origin)
            self.assertEqual(opt.headers.get("access-control-allow-credentials"), "true")

    def test_auth_token_enforcement(self):
        client = TestClient(app)
        with self._patch_backends():
            self.assertEqual(client.get("/api/documents/list").status_code, 401)
            self.assertEqual(
                client.get("/api/documents/list", headers={"Authorization": "Bearer invalid-token"}).status_code,
                401,
            )
            self.assertEqual(
                client.get("/api/documents/list", headers={"Authorization": "Bearer expired-token"}).status_code,
                401,
            )
            self.assertEqual(
                client.get("/api/auth/me", headers={"Authorization": "Bearer unverified-token"}).status_code,
                200,
            )
            self.assertEqual(
                client.get("/api/documents/list", headers={"Authorization": "Bearer unverified-token"}).status_code,
                403,
            )

    def test_upload_formats_rag_isolation_and_delete(self):
        client = TestClient(app)
        dim = int(settings.EMBEDDING_DIMENSION)

        with self._patch_backends(), \
             patch("app.services.document_processor.gemini_service.is_configured", return_value=True), \
             patch("app.services.document_processor.gemini_service.embed_texts", side_effect=lambda texts, task_type="RETRIEVAL_DOCUMENT": [[0.1] * dim for _ in texts]), \
             patch("app.services.document_processor.gemini_service.generate_content", return_value="Category: Invoice\nSummary: Total amount is $420.50."), \
             patch("app.services.rag_service.gemini_service.is_configured", return_value=True), \
             patch("app.services.rag_service.gemini_service.embed_query", return_value=[0.1] * dim), \
             patch("app.services.rag_service.gemini_service.generate_content", return_value="Total amount is $420.50 (Page 1/1)."):

            headers_a = {"Authorization": "Bearer user-alpha-token"}
            headers_b = {"Authorization": "Bearer user-beta-token"}

            # Rejected formats & spoofed payloads
            self.assertEqual(
                client.post(
                    "/api/documents/upload",
                    headers=headers_a,
                    files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
                ).status_code,
                400,
            )
            self.assertEqual(
                client.post(
                    "/api/documents/upload",
                    headers=headers_a,
                    files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
                ).status_code,
                400,
            )

            # PDF upload
            up_pdf = client.post(
                "/api/documents/upload",
                headers=headers_a,
                files={"file": ("My Invoice 2026.pdf", _make_pdf_bytes(), "application/pdf")},
            )
            self.assertEqual(up_pdf.status_code, 200, up_pdf.text)
            pdf_id = up_pdf.json()["document_id"]
            st_pdf = client.get(f"/api/documents/{pdf_id}", headers=headers_a)
            self.assertEqual(st_pdf.status_code, 200)
            self.assertEqual(st_pdf.json()["status"], "ready")
            self.assertEqual(st_pdf.json()["storage_provider"], "appwrite")

            # Streaming preview & download
            dl = client.get(f"/api/documents/file/{pdf_id}?download=1", headers=headers_a)
            self.assertEqual(dl.status_code, 200)
            self.assertTrue(dl.content.startswith(b"%PDF-"))

            # DOCX, TXT, CSV, JPG uploads
            for fname, payload, mime in (
                ("report.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
                ("notes.txt", b"Meeting notes for Aazhi AI.", "text/plain"),
                ("metrics.csv", b"month,revenue\njan,1000\n", "text/csv"),
                ("photo.jpg", _make_jpg_bytes(), "image/jpeg"),
            ):
                res = client.post(
                    "/api/documents/upload",
                    headers=headers_a,
                    files={"file": (fname, payload, mime)},
                )
                self.assertEqual(res.status_code, 200, f"{fname}: {res.text}")
                did = res.json()["document_id"]
                self.assertEqual(client.get(f"/api/documents/{did}", headers=headers_a).json()["status"], "ready")

            # Chat + persistence
            chat_res = client.post(
                "/api/chat/",
                headers=headers_a,
                json={"message": "What is the total amount shown in this invoice?", "document_id": pdf_id},
            )
            self.assertEqual(chat_res.status_code, 200, chat_res.text)
            self.assertIn("$420.50", chat_res.json()["response"])
            conv_id = chat_res.json()["conversation_id"]
            self.assertEqual(len(client.get(f"/api/chat/conversation/{conv_id}", headers=headers_a).json()["messages"]), 2)

            # Cross-user isolation enforcement
            self.assertEqual(client.get(f"/api/documents/{pdf_id}", headers=headers_b).status_code, 404)
            self.assertEqual(client.get(f"/api/documents/file/{pdf_id}", headers=headers_b).status_code, 404)
            self.assertEqual(client.delete(f"/api/documents/file/{pdf_id}", headers=headers_b).status_code, 404)
            self.assertEqual(
                client.post("/api/chat/", headers=headers_b, json={"message": "Leak", "document_id": pdf_id}).status_code,
                404,
            )
            self.assertEqual(client.get(f"/api/chat/conversation/{conv_id}", headers=headers_b).status_code, 404)

            # Deletion cleans both Appwrite and Firestore
            appwrite_fid = self.repo.get_document("user_alpha", pdf_id)["appwrite_file_id"]
            self.assertTrue(self.storage.file_exists(appwrite_fid))
            self.assertEqual(client.delete(f"/api/documents/file/{pdf_id}", headers=headers_a).status_code, 200)
            self.assertFalse(self.storage.file_exists(appwrite_fid))
            self.assertFalse(any(c["document_id"] == pdf_id for c in self.repo.chunks.values()))

    def test_error_differentiation_storage_vector_quota(self):
        client = TestClient(app)
        with self._patch_backends():
            headers_a = {"Authorization": "Bearer user-alpha-token"}

            with patch.object(self.storage, "upload_from_path", side_effect=StorageQuotaError("Appwrite quota exceeded")):
                r1 = client.post(
                    "/api/documents/upload",
                    headers=headers_a,
                    files={"file": ("doc.txt", b"hello world", "text/plain")},
                )
                self.assertEqual(r1.status_code, 507)

            with patch.object(self.storage, "upload_from_path", side_effect=StorageConnectionError("Appwrite unreachable")):
                r2 = client.post(
                    "/api/documents/upload",
                    headers=headers_a,
                    files={"file": ("doc.txt", b"hello world", "text/plain")},
                )
                self.assertEqual(r2.status_code, 503)

            with patch.object(
                self.repo,
                "vector_search_chunks",
                side_effect=VectorIndexMissingError("Missing vector index", "gcloud firestore indexes composite create ..."),
            ), patch("app.services.rag_service.gemini_service.embed_query", return_value=[0.1] * 768):
                r3 = client.post("/api/chat/", headers=headers_a, json={"message": "Summarize"})
                self.assertEqual(r3.status_code, 503)
                self.assertIn("gcloud_command", r3.json()["detail"])

            with patch("app.services.rag_service.gemini_service.is_configured", return_value=True), \
                 patch("app.services.rag_service.gemini_service.embed_query", return_value=[0.1] * 768), \
                 patch("app.services.rag_service.gemini_service.generate_content", side_effect=GeminiQuotaError("429 quota")):
                r4 = client.post("/api/chat/", headers=headers_a, json={"message": "Hello"})
                self.assertEqual(r4.status_code, 200)
                self.assertIn("rate limit reached", r4.json()["response"].lower())


if __name__ == "__main__":
    unittest.main()
