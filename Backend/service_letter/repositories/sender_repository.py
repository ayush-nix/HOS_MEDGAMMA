"""Sender repository for managing sender information."""
from typing import List, Optional, Dict, Any
from datetime import datetime

from .base import BaseRepository
from schemas.sender import SenderInfo
from utils.serializers import make_json_serializable

ist_tz = __import__('pytz').timezone('Asia/Kolkata')

def get_ist_now():
    """Get current time in IST as naive datetime"""
    return datetime.now(ist_tz).replace(tzinfo=None)


class SenderRepository(BaseRepository):
    """Repository for sender information operations."""
    
    def __init__(self):
        super().__init__("sender_info")
    
    async def get_sender_by_id(self, sender_id: str) -> Optional[Dict[str, Any]]:
        """Get sender information by ID."""
        doc = await self.find_by_id(sender_id, "sender_id")
        return make_json_serializable(doc) if doc else None
    
    async def create_sender(self, sender_info: SenderInfo) -> str:
        """Create a new sender information record."""
        document = sender_info.dict()
        await self.create(document)
        return sender_info.sender_id
    
    async def update_sender(self, sender_id: str, sender_info: SenderInfo) -> bool:
        """Update sender information."""
        filter_query = {"sender_id": sender_id}
        update_data = sender_info.dict(exclude={"sender_id", "created_at"})
        update_data["updated_at"] = get_ist_now()
        update_query = {"$set": update_data}
        return await self.update_one(filter_query, update_query)
    
    async def list_all_senders(self, limit: int = 100) -> List[Dict[str, Any]]:
        """List all sender information records."""
        # Sort by creation time in descending order (newest first)
        sort_order = [("created_at", -1)]
        docs = await self.find_many({}, limit, sort_order)
        return make_json_serializable(docs)
    
    async def delete_sender(self, sender_id: str) -> bool:
        """Delete a sender information record."""
        filter_query = {"sender_id": sender_id}
        return await self.delete_one(filter_query)
    
    async def get_latest_sender(self) -> Optional[Dict[str, Any]]:
        """Get the most recently created sender information."""
        sort_order = [("created_at", -1)]
        docs = await self.find_many({}, 1, sort_order)
        if docs:
            return make_json_serializable(docs[0])
        return None
    
    async def get_sender_by_user_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get the most recently created sender information for a specific user."""
        filter_query = {"user_id": str(user_id)}
        sort_order = [("created_at", -1)]
        docs = await self.find_many(filter_query, 1, sort_order)
        if docs:
            return make_json_serializable(docs[0])
        return None
    
    async def list_user_senders(self, user_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        """List all sender information records for a specific user."""
        filter_query = {"user_id": str(user_id)}
        sort_order = [("created_at", -1)]
        docs = await self.find_many(filter_query, limit, sort_order)
        return make_json_serializable(docs)


def get_sender_repository() -> SenderRepository:
    """Get sender repository."""
    return SenderRepository()

