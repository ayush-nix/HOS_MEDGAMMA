"""Sender service for service_letter business logic operations."""
from typing import List, Optional, Dict, Any
from repositories.sender_repository import SenderRepository, get_sender_repository
from schemas.sender import SenderInfo


class SenderService:
    """Service class for sender information business logic."""
    
    def __init__(self, repository: Optional[SenderRepository] = None):
        self.repository = repository or get_sender_repository()
    
    async def get_sender_by_id(self, sender_id: str) -> Optional[Dict[str, Any]]:
        """Get sender by ID with business logic validation."""
        return await self.repository.get_sender_by_id(sender_id)
    
    async def create_sender(self, sender_info: SenderInfo) -> str:
        """Create new sender with validation."""
        if not sender_info.name or not sender_info.rank:
            raise ValueError("Name and rank are required")
        if not sender_info.address or len(sender_info.address) == 0:
            raise ValueError("Address is required")
        return await self.repository.create_sender(sender_info)
    
    async def update_sender(self, sender_id: str, sender_info: SenderInfo) -> bool:
        """Update sender with validation."""
        if not sender_id:
            raise ValueError("Sender ID is required")
        
        # Check if sender exists
        existing = await self.repository.get_sender_by_id(sender_id)
        if not existing:
            raise ValueError(f"Sender {sender_id} not found")
        
        return await self.repository.update_sender(sender_id, sender_info)
    
    async def list_all_senders(self, limit: int = 100) -> List[Dict[str, Any]]:
        """List all senders with pagination."""
        if limit > 1000:
            limit = 1000  # Prevent excessive data retrieval
        return await self.repository.list_all_senders(limit)
    
    async def delete_sender(self, sender_id: str) -> bool:
        """Delete a sender."""
        return await self.repository.delete_sender(sender_id)
    
    async def get_latest_sender(self) -> Optional[Dict[str, Any]]:
        """Get the most recently created sender information."""
        return await self.repository.get_latest_sender()
    
    async def get_sender_by_user_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get the most recently created sender information for a specific user."""
        if not user_id:
            raise ValueError("User ID is required")
        return await self.repository.get_sender_by_user_id(user_id)
    
    async def list_user_senders(self, user_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        """List all sender information records for a specific user."""
        if limit > 1000:
            limit = 1000  # Prevent excessive data retrieval
        return await self.repository.list_user_senders(user_id, limit)


def get_sender_service() -> SenderService:
    """Get sender service."""
    return SenderService()

