from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class ChatMessageSchema(BaseModel):
    id: str
    role: str
    content: str
    sources: Optional[List[str]] = []
    document_id: Optional[str] = None
    document_filename: Optional[str] = None
    feedback: Optional[str] = None
    duration: Optional[str] = None
    is_error: bool = False
    created_at: Optional[datetime] = None


class ConversationSummary(BaseModel):
    id: str
    title: str
    document_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ConversationCreateRequest(BaseModel):
    title: Optional[str] = Field(default="New Conversation", max_length=255)
    document_id: Optional[str] = None


class ConversationRenameRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)


class ConversationDetailResponse(BaseModel):
    id: str
    title: str
    document_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    messages: List[ChatMessageSchema]


class MessageFeedbackRequest(BaseModel):
    feedback: Optional[str] = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    conversation_id: Optional[str] = None
    document_id: Optional[str] = None
    regenerate: bool = False
    replace_message_id: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    conversation_id: str
    title: str
    sources: Optional[List[str]] = []
    user_message_id: Optional[str] = None
    assistant_message_id: str
    duration: Optional[str] = None
