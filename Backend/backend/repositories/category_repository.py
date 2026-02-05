from typing import Optional, List, Dict, Any
from .base import BaseRepository


class CategoryRepository(BaseRepository):
    """Repository for managing categories in MongoDB."""

    def __init__(self):
        super().__init__("sop_categories")

    async def get_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        db = await self.get_database()
        return await getattr(db, self.collection_name).find_one({"name": name})

    async def list_categories(self, limit: int = 1000) -> List[Dict[str, Any]]:
        return await self.find_many({}, limit)

    async def create_category(self, document: Dict[str, Any]) -> str:
        return await self.create(document)

    async def delete_category(self, name: str) -> bool:
        return await self.delete_one({"name": name})

    async def update_category(self, name: str, new_name: str) -> bool:
        db = await self.get_database()
        collection = getattr(db, self.collection_name)
        result = await collection.update_one({"name": name}, {"$set": {"name": new_name}})
        return result.modified_count > 0


