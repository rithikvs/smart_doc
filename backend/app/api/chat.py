from datetime import datetime, timezone
import logging
import time
from typing import Any, Dict, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import settings
from app.repositories.firestore_repo import VectorIndexMissingError, firestore_repo
from app.schemas.chat import (
    ChatMessageSchema,
    ChatRequest,
    ChatResponse,
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationRenameRequest,
    ConversationSummary,
    MessageFeedbackRequest,
)
from app.services.rag_service import rag_service

logger = logging.getLogger(__name__)
router = APIRouter()


def _serialize_message(msg: Dict[str, Any]) -> ChatMessageSchema:
    return ChatMessageSchema(
        id=msg["id"],
        role=msg["role"],
        content=msg["content"],
        sources=msg.get("sources") or [],
        document_id=msg.get("document_id"),
        document_filename=msg.get("document_filename"),
        feedback=msg.get("feedback"),
        duration=msg.get("duration"),
        is_error=bool(msg.get("is_error", False)),
        created_at=msg.get("created_at"),
    )


def _serialize_conv_summary(c: Dict[str, Any]) -> ConversationSummary:
    now = datetime.now(timezone.utc)
    return ConversationSummary(
        id=c["id"],
        title=c.get("title") or "New Conversation",
        document_id=c.get("document_id"),
        created_at=c.get("created_at") or now,
        updated_at=c.get("updated_at") or c.get("created_at") or now,
        message_count=int(c.get("message_count", 0) or 0),
    )


def _get_owned_conversation(uid: str, conversation_id: str) -> Dict[str, Any]:
    conv = firestore_repo.get_conversation(uid, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


@router.get("/conversations")
def list_conversations(
    limit: int = Query(default=100, ge=1, le=200),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """List persisted conversations owned strictly by the authenticated Firebase user."""
    convs = firestore_repo.list_conversations(current_user.firebase_uid, limit=limit)
    return {"conversations": [_serialize_conv_summary(c) for c in convs]}


@router.post("/conversations", response_model=ConversationSummary)
def create_conversation(
    payload: ConversationCreateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Create a new persisted conversation in Firestore."""
    doc_id: Optional[str] = None
    if payload.document_id:
        doc = firestore_repo.get_document(current_user.firebase_uid, payload.document_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        doc_id = doc["id"]

    conv = firestore_repo.create_conversation(
        uid=current_user.firebase_uid,
        title=payload.title or "New Conversation",
        document_id=doc_id,
    )
    return _serialize_conv_summary(conv)


@router.get("/conversation/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: str,
    limit: int = Query(default=200, ge=1, le=500),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Fetch conversation metadata and persisted messages for the authenticated owner."""
    conv = _get_owned_conversation(current_user.firebase_uid, conversation_id)
    ordered_messages = firestore_repo.list_messages(
        current_user.firebase_uid,
        conversation_id,
        limit=limit,
    )
    now = datetime.now(timezone.utc)
    return ConversationDetailResponse(
        id=conv["id"],
        title=conv.get("title") or "New Conversation",
        document_id=conv.get("document_id"),
        created_at=conv.get("created_at") or now,
        updated_at=conv.get("updated_at") or conv.get("created_at") or now,
        messages=[_serialize_message(m) for m in ordered_messages],
    )


@router.patch("/conversation/{conversation_id}", response_model=ConversationSummary)
def rename_conversation(
    conversation_id: str,
    payload: ConversationRenameRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Rename an owned conversation in Firestore."""
    _get_owned_conversation(current_user.firebase_uid, conversation_id)
    new_title = payload.title.strip()
    if not new_title:
        raise HTTPException(status_code=400, detail="Conversation title cannot be empty")

    updated = firestore_repo.update_conversation(
        current_user.firebase_uid,
        conversation_id,
        {"title": new_title[:255]},
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return _serialize_conv_summary(updated)


@router.delete("/conversation/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Delete an owned conversation and all its messages in Firestore."""
    deleted = firestore_repo.delete_conversation(current_user.firebase_uid, conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"message": "Conversation deleted successfully"}


@router.patch("/messages/{message_id}/feedback")
def update_message_feedback(
    message_id: str,
    payload: MessageFeedbackRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Persist like/dislike feedback for a message owned by the authenticated user."""
    if payload.feedback not in (None, "like", "dislike"):
        raise HTTPException(status_code=400, detail="Invalid feedback value")

    result = firestore_repo.update_message_feedback(
        current_user.firebase_uid,
        message_id,
        payload.feedback,
    )
    if not result:
        raise HTTPException(status_code=404, detail="Message not found")
    return result


@router.delete("/messages/{message_id}")
def delete_message(
    message_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Delete an owned message in Firestore."""
    ok = firestore_repo.delete_message(current_user.firebase_uid, message_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Message not found")
    return {"message": "Message deleted"}


@router.post("/", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Handle grounded RAG chat with Firestore vector search and Firestore conversation persistence."""
    uid = current_user.firebase_uid
    user_text = request.message.strip()
    if not user_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    target_doc: Optional[Dict[str, Any]] = None
    if request.document_id:
        target_doc = firestore_repo.get_document(uid, request.document_id)
        if not target_doc:
            raise HTTPException(status_code=404, detail="Selected document not found")
        doc_status = str(target_doc.get("status") or "").lower()
        if doc_status == "deleting":
            raise HTTPException(status_code=409, detail="Selected document is being deleted.")
        if doc_status in ("uploaded", "queued", "processing"):
            raise HTTPException(
                status_code=409,
                detail=f'"{target_doc.get("filename")}" is still processing. Please wait a few seconds and try again.',
            )

    if request.conversation_id:
        conv = _get_owned_conversation(uid, request.conversation_id)
    else:
        auto_title = user_text[:36] + "..." if len(user_text) > 36 else user_text
        conv = firestore_repo.create_conversation(
            uid=uid,
            title=auto_title,
            document_id=target_doc["id"] if target_doc else None,
        )

    conv_id = conv["id"]
    try:
        prior_messages = firestore_repo.list_messages(uid, conv_id, limit=50)
        if request.replace_message_id:
            prior_messages = [m for m in prior_messages if m.get("id") != request.replace_message_id]

        history_for_rag = [
            {"role": m.get("role", "user"), "content": m.get("content", "")}
            for m in prior_messages
        ]
        if not request.regenerate:
            history_for_rag.append({"role": "user", "content": user_text})

        start = time.perf_counter()
        response_text, sources = rag_service.query(
            user_text,
            user_id=uid,
            history=history_for_rag,
            document_id=target_doc["id"] if target_doc else None,
            attachment_file_id=target_doc.get("appwrite_file_id") if target_doc else None,
            attachment_filename=target_doc.get("filename") if target_doc else None,
            attachment_content_type=target_doc.get("content_type") if target_doc else None,
        )
        duration_str = f"{(time.perf_counter() - start):.1f}s"

        user_msg_id: Optional[str] = None
        if not request.regenerate:
            saved_user_msg = firestore_repo.save_message(
                uid=uid,
                chat_id=conv_id,
                role="user",
                content=user_text,
                sources=[],
                document_id=target_doc["id"] if target_doc else None,
                document_filename=target_doc.get("filename") if target_doc else None,
            )
            user_msg_id = saved_user_msg["id"]

        replace_id = request.replace_message_id if request.regenerate else None
        saved_assistant_msg = firestore_repo.save_message(
            uid=uid,
            chat_id=conv_id,
            role="assistant",
            content=response_text,
            sources=sources,
            document_id=target_doc["id"] if target_doc else None,
            document_filename=target_doc.get("filename") if target_doc else None,
            duration=duration_str,
            is_error=False,
            message_id=replace_id or str(uuid.uuid4()),
        )

        final_title = conv.get("title") or "New Conversation"
        if final_title == "New Conversation":
            final_title = user_text[:36] + "..." if len(user_text) > 36 else user_text
            firestore_repo.update_conversation(uid, conv_id, {"title": final_title})

        firestore_repo.record_activity(
            uid,
            action="chat_query",
            resource_type="conversation",
            resource_id=conv_id,
            details={"document_id": target_doc["id"] if target_doc else None},
        )

        return ChatResponse(
            response=response_text,
            conversation_id=conv_id,
            title=final_title,
            sources=sources,
            user_message_id=user_msg_id,
            assistant_message_id=saved_assistant_msg["id"],
            duration=duration_str,
        )
    except VectorIndexMissingError as idx_err:
        raise HTTPException(
            status_code=503,
            detail={
                "message": str(idx_err),
                "gcloud_command": idx_err.gcloud_command,
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Chat processing failed for uid=%s conv=%s", uid, conv_id)
        msg = str(exc) if not settings.IS_PRODUCTION else "Failed to process chat request."
        raise HTTPException(status_code=500, detail=msg)
