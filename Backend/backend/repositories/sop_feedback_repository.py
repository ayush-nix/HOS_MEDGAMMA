"""Repository for SOP feedback operations."""
from typing import Optional, Dict, Any, List
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from db.models import SOPFeedback, SOPQueryExpansion


class SOPFeedbackRepository:
    """Repository for managing SOP feedback in PostgreSQL."""
    
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session
    
    async def create_feedback(self, feedback_data: Dict[str, Any]) -> SOPFeedback:
        """Create a new feedback entry."""
        feedback = SOPFeedback(**feedback_data)
        self.db_session.add(feedback)
        await self.db_session.commit()
        await self.db_session.refresh(feedback)
        return feedback
    
    async def get_feedback_by_query_id(self, query_id: str) -> Optional[SOPFeedback]:
        """Get feedback by query_id."""
        stmt = select(SOPFeedback).where(SOPFeedback.query_id == query_id)
        result = await self.db_session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def update_feedback(self, query_id: str, feedback_value: int) -> Optional[SOPFeedback]:
        """Update feedback value (1 for like, -1 for dislike, 0 for neutral)."""
        stmt = (
            update(SOPFeedback)
            .where(SOPFeedback.query_id == query_id)
            .values(feedback=feedback_value)
        )
        await self.db_session.execute(stmt)
        await self.db_session.commit()
        
        # Fetch the updated record
        return await self.get_feedback_by_query_id(query_id)
    
    async def get_user_feedback_history(self, user_id: str, limit: int = 50):
        """Get feedback history for a user."""
        stmt = (
            select(SOPFeedback)
            .where(SOPFeedback.user_id == user_id)
            .order_by(SOPFeedback.created_at.desc())
            .limit(limit)
        )
        result = await self.db_session.execute(stmt)
        return result.scalars().all()
    
    async def get_feedback_by_id(self, feedback_id: int) -> Optional[SOPFeedback]:
        """Get feedback by id."""
        stmt = select(SOPFeedback).where(SOPFeedback.id == feedback_id)
        result = await self.db_session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_feedback_with_expansions(self, query_id: str) -> Optional[SOPFeedback]:
        """Get feedback by query_id with query expansions eagerly loaded."""
        stmt = (
            select(SOPFeedback)
            .where(SOPFeedback.query_id == query_id)
            .options(selectinload(SOPFeedback.query_expansions))
        )
        result = await self.db_session.execute(stmt)
        return result.scalar_one_or_none()


class SOPQueryExpansionRepository:
    """Repository for managing SOP query expansions in PostgreSQL."""
    
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session
    
    async def create_expansions(self, feedback_id: int, expansions: List[str]) -> List[SOPQueryExpansion]:
        """Create multiple query expansion entries."""
        expansion_objects = []
        for order, expansion_text in enumerate(expansions):
            expansion = SOPQueryExpansion(
                feedback_id=feedback_id,
                expansion_text=expansion_text,
                expansion_order=order
            )
            self.db_session.add(expansion)
            expansion_objects.append(expansion)
        
        await self.db_session.commit()
        
        # Refresh all objects
        for expansion in expansion_objects:
            await self.db_session.refresh(expansion)
        
        return expansion_objects
    
    async def get_expansions_by_feedback_id(self, feedback_id: int) -> List[SOPQueryExpansion]:
        """Get all query expansions for a feedback entry, ordered by expansion_order."""
        stmt = (
            select(SOPQueryExpansion)
            .where(SOPQueryExpansion.feedback_id == feedback_id)
            .order_by(SOPQueryExpansion.expansion_order)
        )
        result = await self.db_session.execute(stmt)
        return result.scalars().all()
    
    async def delete_expansions_by_feedback_id(self, feedback_id: int) -> None:
        """Delete all query expansions for a feedback entry."""
        stmt = select(SOPQueryExpansion).where(SOPQueryExpansion.feedback_id == feedback_id)
        result = await self.db_session.execute(stmt)
        expansions = result.scalars().all()
        
        for expansion in expansions:
            await self.db_session.delete(expansion)
        
        await self.db_session.commit()

