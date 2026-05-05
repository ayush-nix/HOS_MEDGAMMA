"""Chat repository for managing chat sessions across different domains."""
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid
from enum import Enum

from .base import BaseRepository
from schemas.chat import Chat, File, Query


class ChatDomain(str, Enum):
    """Supported chat domains."""
    DOCUMENT = "doc"
    SOP = "sop"


class ChatRepository(BaseRepository):
    """Repository for chat operations across different domains."""
    
    def __init__(self, domain: ChatDomain):
        self.domain = domain
        collection_name = f"{domain.value}_chats"
        super().__init__(collection_name)
    
    async def get_chat_by_id(self, chat_id: str) -> Optional[Dict[str, Any]]:
        """Get chat session by ID."""
        return await self.find_by_id(chat_id, "chat_id")
    
    async def create_chat(self, user_id: str) -> str:
        """Create a new chat session."""
        chat_id = str(uuid.uuid4())
        chat_session = Chat(user_id=user_id, chat_id=chat_id)
        document = chat_session.dict()
        await self.create(document)
        return chat_id
    
    async def add_file_to_chat(self, chat_id: str, file_summary: File) -> bool:
        """Add file to chat session."""
        filter_query = {"chat_id": chat_id}
        update_query = {"$push": {"files": file_summary.dict()}}
        return await self.update_one(filter_query, update_query)

    async def remove_file_from_chat(self, chat_id: str, filename: str) -> bool:
        """Remove a file entry from the chat session's files array."""
        filter_query = {"chat_id": chat_id}
        update_query = {"$pull": {"files": {"filename": filename}}}
        return await self.update_one(filter_query, update_query)

    async def add_query_to_chat(self, chat_id: str, query_history: Query) -> bool:
        """Add query to chat history."""
        filter_query = {"chat_id": chat_id}
        update_query = {"$push": {"history": query_history.dict()}}
        return await self.update_one(filter_query, update_query)
    
    async def list_user_chats(
        self,
        user_id: int,
        limit: int = 100,
        domain: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List all chats for a user, optionally filtered by bot/domain name."""
        filter_query: Dict[str, Any] = {"user_id": str(user_id)}
        if domain:
            # Match sessions that contain at least one history entry for this domain.
            # MongoDB dot-notation traverses array elements automatically.
            filter_query["history.domain.name"] = domain
        # Sort by creation time in descending order (newest first)
        sort_order = [("created_at", -1)]
        return await self.find_many(filter_query, limit, sort_order)
    
    async def delete_all_user_chats(self, user_id: int) -> int:
        """Delete all chats for a user."""
        filter_query = {"user_id": str(user_id)}
        return await self.delete_many(filter_query)
    
    async def delete_empty_chat(self, chat_id: str) -> bool:
        """Delete chat if it has no history."""
        chat = await self.get_chat_by_id(chat_id)
        if chat and (not chat.get("history") or len(chat.get("history", [])) == 0):
            filter_query = {"chat_id": chat_id}
            return await self.delete_one(filter_query)
        return False
    
    async def rename_chat(self, chat_id: str, name: str) -> bool:
        """Rename a chat session."""
        filter_query = {"chat_id": chat_id}
        update_query = {"$set": {"name": name}}
        return await self.update_one(filter_query, update_query)

    async def delete_chat(self, chat_id: str) -> bool:
        """Delete a chat session."""
        filter_query = {"chat_id": chat_id}
        return await self.delete_one(filter_query)


# Factory functions for different domains
def get_document_chat_repository() -> ChatRepository:
    """Get document chat repository."""
    return ChatRepository(ChatDomain.DOCUMENT)


def get_sop_chat_repository() -> ChatRepository:
    """Get SOP chat repository."""
    return ChatRepository(ChatDomain.SOP)
