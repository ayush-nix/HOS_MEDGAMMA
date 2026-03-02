from typing import List, Optional, Dict, Any
from repositories.domain_repository import DomainRepository
from schemas.domain import Domain, Category


class DomainService:
    """Business logic for managing SOP domains."""

    def __init__(self, repository: Optional[DomainRepository] = None):
        self.repository = repository or DomainRepository()

    async def create_domain(self, name: str, description: Optional[str] = None, category: Optional[str] = None, custom_prompt: Optional[str] = None, welcome_prompt: Optional[str] = None) -> Dict[str, Any]:
        name = (name or "").strip()
        if not name:
            raise ValueError("Domain name is required")
        existing = await self.repository.get_by_name(name)
        if existing: 
            raise ValueError("Domain already exists")
        if not category:
            raise ValueError("Category is required")
        doc = Domain(name=name, description=description, category=Category(name=category), files=[], is_published=False, custom_prompt=custom_prompt, welcome_prompt=welcome_prompt).dict()
        await self.repository.create_domain(doc)
        return doc

    async def delete_domain(self, name: str) -> bool:
        name = (name or "").strip()
        if not name:
            raise ValueError("Domain name is required")
        return await self.repository.delete_domain(name)

    async def list_domains(self, limit: int = 1000) -> List[Dict[str, Any]]:
        return await self.repository.list_domains(limit)

    async def list_domains_for_user(
        self, user_id: str, is_admin: bool, limit: int = 1000
    ) -> List[Dict[str, Any]]:
        """List domains with privacy filtering applied."""
        all_domains = await self.repository.list_domains(limit)

        if is_admin:
            return all_domains

        filtered: List[Dict[str, Any]] = []
        for domain in all_domains:
            is_private = domain.get("is_private", False)

            if not is_private:
                filtered.append(domain)
                continue

            whitelisted = domain.get("whitelisted_users", [])
            subadmins = domain.get("subadmins", [])

            if user_id in whitelisted or user_id in subadmins:
                filtered.append(domain)

        return filtered

    async def ensure_exists(self, name: str) -> bool:
        if not name:
            return False
        return bool(await self.repository.get_by_name(name))

    async def set_domain_privacy(
        self,
        domain_name: str,
        is_private: bool,
        whitelisted_users: Optional[List[str]] = None,
    ) -> bool:
        """Update domain privacy settings."""
        domain_name = (domain_name or "").strip()
        if not domain_name:
            raise ValueError("Domain name is required")

        return await self.repository.set_privacy(
            domain_name, is_private, whitelisted_users
        )

    async def add_whitelisted_user(self, domain_name: str, user_id: str) -> bool:
        """Add a user to domain whitelist."""
        domain_name = (domain_name or "").strip()
        if not domain_name:
            raise ValueError("Domain name is required")
        if not user_id:
            raise ValueError("User ID is required")

        return await self.repository.add_whitelisted_user(domain_name, user_id)

    async def remove_whitelisted_user(self, domain_name: str, user_id: str) -> bool:
        """Remove a user from domain whitelist."""
        domain_name = (domain_name or "").strip()
        if not domain_name:
            raise ValueError("Domain name is required")
        if not user_id:
            raise ValueError("User ID is required")

        return await self.repository.remove_whitelisted_user(domain_name, user_id)

    async def update_domain(self, name: str, description: Optional[str] = None, category: Optional[str] = None, new_name: Optional[str] = None, custom_prompt: Optional[str] = None, welcome_prompt: Optional[str] = None) -> bool:
        name = (name or "").strip()
        if not name:
            raise ValueError("Domain name is required")
        update: Dict[str, Any] = {}
        if description is not None:
            update["description"] = description
        if category is not None:
            update["category"] = Category(name=category).dict()
        if new_name is not None:
            new_name = new_name.strip()
            if not new_name:
                raise ValueError("New domain name cannot be empty")
            if new_name != name:
                if await self.repository.get_by_name(new_name):
                    raise ValueError("Domain with new name already exists")
                update["name"] = new_name
        if custom_prompt is not None:
            update["custom_prompt"] = custom_prompt
        if welcome_prompt is not None:
            update["welcome_prompt"] = welcome_prompt 
        if not update:
            raise ValueError("No fields to update")
        return await self.repository.update_domain(name, update)

    async def delete_domains_by_category(self, category_name: str) -> int:
        return await self.repository.delete_by_category(category_name)
    
    async def get_domains_by_category(self, category_name: str) -> List[Dict[str, Any]]:
        """Get all domains for a given category."""
        return await self.repository.get_by_category(category_name)

    async def mark_as_published(self, name: str) -> bool:
        """Mark domain as published and clear publishing flag."""
        return await self.repository.update_domain(name, {
            "is_published": True,
            "is_publishing": False,
            "publish_status": "succeeded",
            "publish_error": None,
        })
    
    async def mark_as_unpublished(self, name: str) -> bool:
        """Mark domain as unpublished."""
        return await self.repository.update_domain(name, {"is_published": False})

    async def try_start_publishing(self, name: str, job_id: str) -> bool:
        """Atomically try to acquire the publishing lock. Returns False if already publishing."""
        result = await self.repository.atomic_set_publishing(name, {
            "is_publishing": True,
            "publish_job_id": job_id,
            "publish_status": "queued",
            "publish_error": None,
        })
        return result is not None
    
    async def clear_publishing(self, name: str) -> bool:
        """Clear publishing lock flag."""
        return await self.repository.update_domain(name, {"is_publishing": False})

    async def update_publish_status(self, name: str, status: str, error: str = None) -> bool:
        """Update publish job status (queued/running/succeeded/failed)."""
        update = {"publish_status": status}
        if error is not None:
            update["publish_error"] = error
        return await self.repository.update_domain(name, update)

    async def update_summary_and_questions(self, name: str, summary: str, suggested_questions: List[str]) -> bool:
        """Update summary and suggested questions for a domain."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Domain name is required")
        return await self.repository.update_summary_and_questions(name, summary, suggested_questions)


def get_domain_service() -> DomainService:
    return DomainService()