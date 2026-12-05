from datetime import datetime, timezone
from pathlib import Path
import time
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.db.database import get_db
from app.models.db_models import Conversation, Document, Message, User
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

router = APIRouter()


def _serialize_message(msg: Message) -> ChatMessageSchema:
    return ChatMessageSchema(
        id=msg.id,
        role=msg.role,
        content=msg.content,
        sources=msg.sources or [],
        document_id=msg.document_id,
        document_filename=msg.document_filename,
        feedback=msg.feedback,
        duration=msg.duration,
        is_error=bool(msg.is_error),
        created_at=msg.created_at,
    )


def _get_owned_conversation(db: Session, user_id: str, conversation_id: str) -> Conversation:
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == user_id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


@router.get("/conversations")
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all persisted conversations owned by the authenticated user."""
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )

    counts = dict(
        db.query(Message.conversation_id, func.count(Message.id))
        .join(Conversation, Message.conversation_id == Conversation.id)
        .filter(Conversation.user_id == current_user.id)
        .group_by(Message.conversation_id)
        .all()
    )

    return {
        "conversations": [
            ConversationSummary(
                id=c.id,
                title=c.title,
                document_id=c.document_id,
                created_at=c.created_at,
                updated_at=c.updated_at,
                message_count=counts.get(c.id, 0),
            )
            for c in convs
        ]
    }


@router.post("/conversations", response_model=ConversationSummary)
def create_conversation(
    payload: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new persisted conversation for the authenticated user."""
    doc_id = None
    if payload.document_id:
        doc = (
            db.query(Document)
            .filter(Document.id == payload.document_id, Document.user_id == current_user.id)
            .first()
        )
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        doc_id = doc.id

    now = datetime.now(timezone.utc)
    clean_title = (payload.title or "").strip() or "New Conversation"
    conv = Conversation(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        title=clean_title[:255],
        document_id=doc_id,
        created_at=now,
        updated_at=now,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    return ConversationSummary(
        id=conv.id,
        title=conv.title,
        document_id=conv.document_id,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        message_count=0,
    )


@router.get("/conversation/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get conversation metadata and persisted messages for the authenticated owner."""
    conv = _get_owned_conversation(db, current_user.id, conversation_id)
    ordered_messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        document_id=conv.document_id,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[_serialize_message(m) for m in ordered_messages],
    )


@router.patch("/conversation/{conversation_id}", response_model=ConversationSummary)
def rename_conversation(
    conversation_id: str,
    payload: ConversationRenameRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rename an owned conversation."""
    conv = _get_owned_conversation(db, current_user.id, conversation_id)
    new_title = payload.title.strip()
    if not new_title:
        raise HTTPException(status_code=400, detail="Conversation title cannot be empty")

    conv.title = new_title[:255]
    conv.updated_at = datetime.now(timezone.utc)
    db.add(conv)
    db.commit()
    db.refresh(conv)

    msg_count = db.query(func.count(Message.id)).filter(Message.conversation_id == conv.id).scalar() or 0
    return ConversationSummary(
        id=conv.id,
        title=conv.title,
        document_id=conv.document_id,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        message_count=msg_count,
    )


@router.delete("/conversation/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete an owned conversation and its persisted messages."""
    conv = _get_owned_conversation(db, current_user.id, conversation_id)
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted successfully"}


@router.patch("/messages/{message_id}/feedback")
def update_message_feedback(
    message_id: str,
    payload: MessageFeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Persist like/dislike feedback for a message owned by the authenticated user."""
    if payload.feedback not in (None, "like", "dislike"):
        raise HTTPException(status_code=400, detail="Invalid feedback value")

    msg = (
        db.query(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .filter(Message.id == message_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")

    msg.feedback = payload.feedback
    db.add(msg)
    db.commit()
    return {"id": msg.id, "feedback": msg.feedback}


@router.delete("/messages/{message_id}")
def delete_message(
    message_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a message belonging to the authenticated user."""
    msg = (
        db.query(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .filter(Message.id == message_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")

    db.delete(msg)
    db.commit()
    return {"message": "Message deleted"}


@router.post("/", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Handle chat messages with user-scoped RAG and PostgreSQL persistence."""
    user_text = request.message.strip()
    if not user_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    target_doc = None
    if request.document_id:
        target_doc = (
            db.query(Document)
            .filter(Document.id == request.document_id, Document.user_id == current_user.id)
            .first()
        )
        if not target_doc:
            raise HTTPException(status_code=404, detail="Selected document not found")

    now = datetime.now(timezone.utc)
    if request.conversation_id:
        conv = (
            db.query(Conversation)
            .filter(
                Conversation.id == request.conversation_id,
                Conversation.user_id == current_user.id,
            )
            .first()
        )
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conv = Conversation(
            id=str(uuid.uuid4()),
            user_id=current_user.id,
            title=user_text[:36] + "..." if len(user_text) > 36 else user_text,
            document_id=target_doc.id if target_doc else None,
            created_at=now,
            updated_at=now,
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    try:
        prior_messages = (
            db.query(Message)
            .filter(Message.conversation_id == conv.id)
            .order_by(Message.created_at.asc())
            .all()
        )

        if request.replace_message_id:
            prior_messages = [m for m in prior_messages if m.id != request.replace_message_id]

        history_for_rag = [{"role": m.role, "content": m.content} for m in prior_messages]
        if not request.regenerate:
            history_for_rag.append({"role": "user", "content": user_text})

        start = time.perf_counter()
        response_text, sources = rag_service.query(
            user_text,
            user_id=current_user.id,
            history=history_for_rag,
            document_id=target_doc.id if target_doc else None,
            attachment_path=Path(target_doc.storage_path) if target_doc else None,
            attachment_filename=target_doc.filename if target_doc else None,
        )
        duration_str = f"{(time.perf_counter() - start):.1f}s"

        save_ts = datetime.now(timezone.utc)
        user_msg_id = None

        if not request.regenerate:
            user_msg = Message(
                id=str(uuid.uuid4()),
                conversation_id=conv.id,
                role="user",
                content=user_text,
                sources=[],
                document_id=target_doc.id if target_doc else None,
                document_filename=target_doc.filename if target_doc else None,
                created_at=save_ts,
            )
            db.add(user_msg)
            db.flush()
            user_msg_id = user_msg.id

        if request.regenerate and request.replace_message_id:
            existing_assistant = (
                db.query(Message)
                .filter(
                    Message.id == request.replace_message_id,
                    Message.conversation_id == conv.id,
                )
                .first()
            )
            if existing_assistant:
                existing_assistant.content = response_text
                existing_assistant.sources = sources
                existing_assistant.document_id = target_doc.id if target_doc else None
                existing_assistant.document_filename = target_doc.filename if target_doc else None
                existing_assistant.duration = duration_str
                existing_assistant.is_error = False
                existing_assistant.created_at = datetime.now(timezone.utc)
                assistant_msg_id = existing_assistant.id
            else:
                assistant_msg = Message(
                    id=str(uuid.uuid4()),
                    conversation_id=conv.id,
                    role="assistant",
                    content=response_text,
                    sources=sources,
                    document_id=target_doc.id if target_doc else None,
                    document_filename=target_doc.filename if target_doc else None,
                    duration=duration_str,
                    is_error=False,
                    created_at=datetime.now(timezone.utc),
                )
                db.add(assistant_msg)
                db.flush()
                assistant_msg_id = assistant_msg.id
        else:
            assistant_msg = Message(
                id=str(uuid.uuid4()),
                conversation_id=conv.id,
                role="assistant",
                content=response_text,
                sources=sources,
                document_id=target_doc.id if target_doc else None,
                document_filename=target_doc.filename if target_doc else None,
                duration=duration_str,
                is_error=False,
                created_at=datetime.now(timezone.utc),
            )
            db.add(assistant_msg)
            db.flush()
            assistant_msg_id = assistant_msg.id

        if conv.title == "New Conversation":
            conv.title = user_text[:36] + "..." if len(user_text) > 36 else user_text
        conv.updated_at = datetime.now(timezone.utc)
        db.add(conv)
        db.commit()

        return ChatResponse(
            response=response_text,
            conversation_id=conv.id,
            title=conv.title,
            sources=sources,
            user_message_id=user_msg_id,
            assistant_message_id=assistant_msg_id,
            duration=duration_str,
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        print(f"Chat Error: {e}")
        raise HTTPException(status_code=500, detail=f"Error processing chat: {str(e)}")


@router.post("/transcribe")
async def transcribe_voice_message(
    audio: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
):
    """Transcribe a voice message audio clip using Gemini multimodal."""
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio recording")
    if len(audio_bytes) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio recording exceeds 15 MB limit")

    mime_type = (audio.content_type or "audio/webm").split(";")[0].strip() or "audio/webm"
    try:
        transcript = rag_service.transcribe_audio(audio_bytes, mime_type=mime_type)
        return {"transcript": transcript}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Voice transcription failed: {str(exc)}")
