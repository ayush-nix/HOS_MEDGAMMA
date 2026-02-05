"""SOC document schemas."""
from pydantic import BaseModel
from typing import List, Optional, Dict, Any


class Point(BaseModel):
    """Schema for a single point with nested subpoints."""
    number: str  # e.g., "1", "1.1", "1.2.1"
    text: str
    subpoints: List['Point'] = []


# Enable forward reference for recursive Point model
Point.model_rebuild()


class SectionContent(BaseModel):
    """Schema for section content with nested points."""
    points: List[Point]


class SOCData(BaseModel):
    """Schema for SOC document data."""
    session_id: str
    title: Optional[str] = None
    comprehensive_answer: Optional[str] = None  # Single answer containing all information
    user_introduction_answer: Optional[str] = None
    user_proposal_answer: Optional[str] = None
    user_justification_answer: Optional[str] = None
    user_financial_answer: Optional[str] = None
    user_summary_answer: Optional[str] = None
    introduction_content: Optional[SectionContent] = None
    proposal_content: Optional[SectionContent] = None
    justification_content: Optional[SectionContent] = None
    financial_content: Optional[SectionContent] = None
    summary_content: Optional[SectionContent] = None


class ChatMessage(BaseModel):
    """Schema for chat message."""
    message: str
    session_id: str


class SessionResponse(BaseModel):
    """Schema for session response."""
    session_id: str
    message: str
    data_collected: Dict[str, Any]
    next_questions: List[str]
    is_complete: bool







