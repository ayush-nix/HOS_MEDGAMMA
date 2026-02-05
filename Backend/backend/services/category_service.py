from typing import List, Optional, Dict, Any
from repositories.category_repository import CategoryRepository
from services.domain_service import DomainService
from schemas.domain import Category


class CategoryService:
    """Business logic for managing categories."""

    def __init__(self, repository: Optional[CategoryRepository] = None):
        self.repository = repository or CategoryRepository()

    async def create_category(self, name: str) -> Dict[str, Any]:
        name = (name or "").strip()
        if not name:
            raise ValueError("Category name is required")
        existing = await self.repository.get_by_name(name)
        if existing:
            raise ValueError("Category already exists")
        doc = Category(name=name).dict()
        await self.repository.create_category(doc)
        return doc

    async def delete_category(self, name: str) -> bool:
        name = (name or "").strip()
        if not name:
            raise ValueError("Category name is required")
        # Get all domains in this category first
        ds = DomainService()
        domains = await ds.get_domains_by_category(name)
        # Clean up files for each domain from sop_compendium service
        sop_compendium_url = "http://sop_compendium:8009"
        for domain in domains:
            domain_name = domain.get("name")
            if domain_name:
                try:
                    # Call sop_compendium service to delete domain files
                    async with httpx.AsyncClient(timeout=600) as client:
                        response = await client.post(
                            f"{sop_compendium_url}/delete-domain",
                            data={"domain": domain_name}
                        )
                        response.raise_for_status()
                except Exception as e:
                    # Log error but continue with other domains
                    print(f"Warning: Failed to clean up files for domain '{domain_name}': {str(e)}")
        # Delete all domains from database
        try:
            await ds.delete_domains_by_category(name)
        except Exception as e:
            print(f"Warning: Failed to delete domains for category '{name}': {str(e)}")
        # Finally delete the category
        deleted = await self.repository.delete_category(name)
        return deleted

    async def list_categories(self, limit: int = 1000) -> List[Dict[str, Any]]:
        return await self.repository.list_categories(limit)

    async def ensure_exists(self, name: str) -> bool:
        if not name:
            return False
        return bool(await self.repository.get_by_name(name))

    async def update_category(self, name: str, new_name: str) -> bool:
        name = (name or "").strip()
        new_name = (new_name or "").strip()
        if not name or not new_name:
            raise ValueError("Both current and new category names are required")
        if await self.repository.get_by_name(new_name):
            raise ValueError("Category with new name already exists")
        return await self.repository.update_category(name, new_name)


def get_category_service() -> CategoryService:
    return CategoryService()


