from typing import Optional, List, Dict, Any
from .base import BaseRepository


class DomainRepository(BaseRepository):
    """Repository for managing SOP domains in MongoDB."""

    def __init__(self):
        super().__init__("sop_domains")

    async def get_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        db = await self.get_database()
        return await getattr(db, self.collection_name).find_one({"name": name})

    async def list_domains(self, limit: int = 1000) -> List[Dict[str, Any]]:
        return await self.find_many({}, limit)

    async def create_domain(self, document: Dict[str, Any]) -> str:
        return await self.create(document)

    async def delete_domain(self, name: str) -> bool:
        return await self.delete_one({"name": name})

    async def get_by_category(self, category_name: str) -> List[Dict[str, Any]]:
        """Get all domains linked to a category name."""
        return await self.find_many({"category.name": category_name}, limit=1000)

    async def add_file(self, name: str, file: Dict[str, Any]) -> bool:
        filter_query = {"name": name}
        update_query = {"$addToSet": {"files": file}}
        return await self.update_one(filter_query, update_query)

    async def remove_file(self, name: str, filename: str) -> bool:
        filter_query = {"name": name}
        update_query = {"$pull": {"files": {"filename": filename}}}
        return await self.update_one(filter_query, update_query)

    async def update_domain(self, name: str, update: Dict[str, Any]) -> bool:
        filter_query = {"name": name}
        update_query = {"$set": update}
        return await self.update_one(filter_query, update_query)

    async def delete_by_category(self, category_name: str) -> int:
        """Delete all domains linked to a category name."""
        return await self.delete_many({"category.name": category_name})

    async def update_summary_and_questions(self, name: str, summary: str, suggested_questions: List[str]) -> bool:
        """Update summary and suggested questions for a domain."""
        filter_query = {"name": name}
        update_query = {"$set": {"summary": summary, "suggested_questions": suggested_questions}}
        return await self.update_one(filter_query, update_query)

    async def add_subadmin(self, name: str, user_id: str) -> bool:
        """Add a user as subadmin for a domain."""
        filter_query = {"name": name}
        update_query = {"$addToSet": {"subadmins": user_id}}
        return await self.update_one(filter_query, update_query)

    async def remove_subadmin(self, name: str, user_id: str) -> bool:
        """Remove a user from subadmins for a domain."""
        filter_query = {"name": name}
        update_query = {"$pull": {"subadmins": user_id}}
        return await self.update_one(filter_query, update_query)

    async def get_subadmins(self, name: str) -> List[str]:
        """Get list of subadmins for a domain."""
        domain = await self.get_by_name(name)
        return domain.get("subadmins", []) if domain else []


