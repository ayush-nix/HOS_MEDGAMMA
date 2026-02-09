"""Pydantic models for SOP compendium service."""
from typing import Optional, List
from pydantic import BaseModel

class QueryRequest(BaseModel):
    """Request model for SOP document queries."""
    user_id: str
    session_id: str
    query: str
    history: Optional[List[str]] = []
    domain: str
    custom_prompt: Optional[str] = None
    summary: Optional[str] = None


class DomainSummaryResponse(BaseModel):
    """Response model for domain summary and questions."""
    domain: str
    summary: str
    suggested_questions: List[str]
