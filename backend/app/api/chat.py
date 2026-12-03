from fastapi import APIRouter, HTTPException
import uuid

from app.schemas.chat import ChatRequest, ChatResponse
from app.models.conversation import conversation_store
from app.services.rag_service import rag_service

router = APIRouter()


@router.post("/", response_model=ChatResponse)
def chat(request: ChatRequest):
    """Handle chat messages with RAG (runs in threadpool so event loop stays responsive)."""
    try:
        conversation_id = request.conversation_id or str(uuid.uuid4())
        history = conversation_store.get_history(conversation_id)
        current_history = history + [{"role": "user", "content": request.message}]

        response, sources = rag_service.query(
            request.message,
            history=current_history,
            document_id=request.document_id,
        )

        conversation_store.append_turn(conversation_id, request.message, response)

        return ChatResponse(
            response=response,
            conversation_id=conversation_id,
            sources=sources,
        )
    except Exception as e:
        print(f"Chat Error: {e}")
        raise HTTPException(status_code=500, detail=f"Error processing chat: {str(e)}")


@router.get("/conversation/{conversation_id}")
async def get_conversation(conversation_id: str):
    """Get conversation history."""
    return {"messages": conversation_store.get_history(conversation_id)}
