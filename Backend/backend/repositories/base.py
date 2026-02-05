"""Base repository class with common CRUD operations."""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from db.connection import get_database


class BaseRepository(ABC):
    """Base repository class implementing common database operations."""
    
    def __init__(self, collection_name: str):
        self.collection_name = collection_name
    
    async def get_database(self):
        """Get database connection."""
        return await get_database()
    
    async def find_by_id(self, doc_id: str, id_field: str = "_id") -> Optional[Dict[str, Any]]:
        """Find document by ID."""
        db = await self.get_database()
        collection = getattr(db, self.collection_name)
        return await collection.find_one({id_field: doc_id})
    
    async def create(self, document: Dict[str, Any]) -> str:
        """Create a new document."""
        db = await self.get_database()
        collection = getattr(db, self.collection_name)
        result = await collection.insert_one(document)
        return str(result.inserted_id)
    
    async def update_one(self, filter_query: Dict[str, Any], update_query: Dict[str, Any]) -> bool:
        """Update a single document."""
        db = await self.get_database()
        collection = getattr(db, self.collection_name)
        result = await collection.update_one(filter_query, update_query)
        return result.modified_count > 0
    
    async def delete_one(self, filter_query: Dict[str, Any]) -> bool:
        """Delete a single document."""
        db = await self.get_database()
        collection = getattr(db, self.collection_name)
        result = await collection.delete_one(filter_query)
        return result.deleted_count > 0
    
    async def delete_many(self, filter_query: Dict[str, Any]) -> int:
        """Delete multiple documents."""
        db = await self.get_database()
        collection = getattr(db, self.collection_name)
        result = await collection.delete_many(filter_query)
        return result.deleted_count
    
    async def find_many(self, filter_query: Dict[str, Any], limit: int = 100, sort: Optional[List[tuple]] = None) -> List[Dict[str, Any]]:
        """Find multiple documents."""
        db = await self.get_database()
        collection = getattr(db, self.collection_name)
        cursor = collection.find(filter_query)
        if sort:
            cursor = cursor.sort(sort)
        return await cursor.to_list(length=limit)
