from typing import Dict, List


class ConversationStore:
    """In-memory conversation history store keyed by conversation_id."""

    def __init__(self) -> None:
        self._conversations: Dict[str, List[Dict[str, str]]] = {}

    def get_history(self, conversation_id: str) -> List[Dict[str, str]]:
        return self._conversations.get(conversation_id, [])

    def append_turn(self, conversation_id: str, user_message: str, assistant_message: str) -> None:
        if conversation_id not in self._conversations:
            self._conversations[conversation_id] = []
        self._conversations[conversation_id].append({"role": "user", "content": user_message})
        self._conversations[conversation_id].append({"role": "assistant", "content": assistant_message})


conversation_store = ConversationStore()
