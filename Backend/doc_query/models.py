"""Pydantic models for AI document query service."""
from typing import Optional, List
from pydantic import BaseModel

class HistoryItem(BaseModel):
    """A single query-answer pair from chat history."""
    query: str
    answer: str


class QueryRequest(BaseModel):
    """Request model for document queries."""
    user_id: str
    session_id: str
    query: str
    history: Optional[List[HistoryItem]] = []


class SessionSummaryResponse(BaseModel):
    """Response model for session summary and questions."""
    user_id: str
    session_id: str
    summary: str
    suggested_questions: List[str]
