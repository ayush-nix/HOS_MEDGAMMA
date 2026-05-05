"""Chat service for business logic operations."""
from typing import List, Optional, Dict, Any
from repositories.chat_repository import (
    ChatRepository, 
    ChatDomain, 
    get_document_chat_repository, 
    get_sop_chat_repository
)
from schemas.chat import File, Query


class ChatService:
    """Service class for chat business logic."""
    
    def __init__(self, repository: ChatRepository):
        self.repository = repository
    
    async def get_chat_by_id(self, chat_id: str) -> Optional[Dict[str, Any]]:
        """Get chat by ID with business logic validation."""
        return await self.repository.get_chat_by_id(chat_id)
    
    async def create_chat(self, user_id: str) -> str:
        """Create new chat with validation."""
        if not user_id:
            raise ValueError("User ID is required")
        return await self.repository.create_chat(user_id)
    
    async def add_file_to_chat(self, chat_id: str, file_summary: File) -> bool:
        """Add file to chat with validation."""
        if not chat_id or not file_summary.filename:
            raise ValueError("Chat ID and filename are required")
        
        # Check if chat exists
        chat = await self.repository.get_chat_by_id(chat_id)
        if not chat:
            raise ValueError(f"Chat {chat_id} not found")
        
        return await self.repository.add_file_to_chat(chat_id, file_summary)

    async def remove_file_from_chat(self, chat_id: str, filename: str) -> bool:
        """Remove a file from chat metadata."""
        if not chat_id or not filename:
            raise ValueError("Chat ID and filename are required")
        chat = await self.repository.get_chat_by_id(chat_id)
        if not chat:
            raise ValueError(f"Chat {chat_id} not found")
        return await self.repository.remove_file_from_chat(chat_id, filename)

    async def add_query_to_chat(self, chat_id: str, query_history: Query) -> bool:
        """Add query to chat with validation."""
        if not chat_id or not query_history.query:
            raise ValueError("Chat ID and query are required")
        
        # Check if chat exists
        chat = await self.repository.get_chat_by_id(chat_id)
        if not chat:
            raise ValueError(f"Chat {chat_id} not found")
        
        return await self.repository.add_query_to_chat(chat_id, query_history)
    
    async def list_user_chats(
        self,
        user_id: int,
        limit: int = 100,
        domain: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List user chats with pagination, optionally filtered by bot/domain name."""
        return await self.repository.list_user_chats(user_id, limit, domain=domain)

    async def delete_chat(self, chat_id: str) -> bool:
        """Delete a specific chat session."""
        if not chat_id:
            raise ValueError("Chat ID is required")
        return await self.repository.delete_chat(chat_id)
    
    async def rename_chat(self, chat_id: str, name: str) -> bool:
        """Rename a chat session."""
        if not chat_id or not name:
            raise ValueError("Chat ID and name are required")
        chat = await self.repository.get_chat_by_id(chat_id)
        if not chat:
            raise ValueError(f"Chat {chat_id} not found")
        return await self.repository.rename_chat(chat_id, name)

    async def delete_all_user_chats(self, user_id: int) -> int:
        """Delete all user chats."""
        return await self.repository.delete_all_user_chats(user_id)
    
    async def delete_empty_chat(self, chat_id: str) -> bool:
        """Delete empty chat."""
        return await self.repository.delete_empty_chat(chat_id)


# Factory functions for different domains
def get_document_chat_service() -> ChatService:
    """Get document chat service."""
    return ChatService(get_document_chat_repository())


def get_sop_chat_service() -> ChatService:
    """Get SOP chat service."""
    return ChatService(get_sop_chat_repository())
