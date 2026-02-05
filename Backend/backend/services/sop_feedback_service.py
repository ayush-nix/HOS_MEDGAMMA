"""Service layer for SOP feedback operations."""
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from repositories.sop_feedback_repository import SOPFeedbackRepository, SOPQueryExpansionRepository


class SOPFeedbackService:
    """Service for managing SOP feedback."""
    
    def __init__(self, db_session: AsyncSession):
        self.repository = SOPFeedbackRepository(db_session)
        self.expansion_repository = SOPQueryExpansionRepository(db_session)
    
    async def create_feedback(
        self,
        user_id: str,
        session_id: str,
        query_id: str,
        domain: str,
        user_question: str,
        reformulated_question: Optional[str] = None,
        query_expansions: Optional[List[str]] = None,
        context_relevance: Optional[str] = None,
        answer_relevance: Optional[str] = None,
        safety: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a new feedback entry with query expansions."""
        feedback_data = {
            "user_id": user_id,
            "session_id": session_id,
            "query_id": query_id,
            "domain": domain,
            "user_question": user_question,
            "reformulated_question": reformulated_question,
            "context_relevance": context_relevance,
            "answer_relevance": answer_relevance,
            "safety": safety,
            "model_name": model_name,
            "feedback": 0,  # Default neutral
        }
        
        # Create feedback entry
        feedback = await self.repository.create_feedback(feedback_data)
        
        # Create query expansions if provided
        if query_expansions:
            await self.expansion_repository.create_expansions(feedback.id, query_expansions)
        
        return {
            "id": feedback.id,
            "query_id": feedback.query_id,
            "feedback": feedback.feedback,
        }
    
    async def update_feedback(self, query_id: str, feedback_value: int) -> Optional[Dict[str, Any]]:
        """Update feedback value (1 for like, -1 for dislike, 0 for neutral)."""
        if feedback_value not in [1, -1, 0]:
            raise ValueError("Feedback value must be 1 (like), -1 (dislike), or 0 (neutral)")
        
        feedback = await self.repository.update_feedback(query_id, feedback_value)
        if feedback:
            return {
                "id": feedback.id,
                "query_id": feedback.query_id,
                "feedback": feedback.feedback,
                "updated_at": feedback.updated_at,
            }
        return None
    
    async def get_feedback_by_query_id(self, query_id: str) -> Optional[Dict[str, Any]]:
        """Get feedback by query_id."""
        feedback = await self.repository.get_feedback_by_query_id(query_id)
        if feedback:
            return {
                "id": feedback.id,
                "query_id": feedback.query_id,
                "user_id": feedback.user_id,
                "feedback": feedback.feedback,
                "user_question": feedback.user_question,
            }
        return None
    
    async def get_feedback_with_expansions(self, query_id: str) -> Optional[Dict[str, Any]]:
        """Get feedback by query_id with query expansions."""
        feedback = await self.repository.get_feedback_with_expansions(query_id)
        if feedback:
            expansions = [exp.expansion_text for exp in feedback.query_expansions]
            return {
                "id": feedback.id,
                "query_id": feedback.query_id,
                "user_id": feedback.user_id,
                "feedback": feedback.feedback,
                "user_question": feedback.user_question,
                "query_expansions": expansions,
            }
        return None
    
    async def get_query_expansions(self, feedback_id: int) -> List[str]:
        """Get query expansions for a feedback entry."""
        expansions = await self.expansion_repository.get_expansions_by_feedback_id(feedback_id)
        return [exp.expansion_text for exp in expansions]


def get_sop_feedback_service(db_session: AsyncSession) -> SOPFeedbackService:
    """Factory function to get SOPFeedbackService instance."""
    return SOPFeedbackService(db_session)

