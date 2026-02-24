from pydantic import BaseModel, Field
from typing import List, Optional, Any
from schemas.domain import Domain, Category
from schemas.file import File
from datetime import datetime, timezone
import uuid


def get_ist_now():
    """Get current time in UTC (timezone-aware) so serialization is unambiguous."""
    return datetime.now(timezone.utc)

class File(File):
    pass

class Query(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    query: str
    context: Optional[List[Any]] = None
    answer: str
    timestamp: datetime = Field(default_factory=get_ist_now)
    domain: Optional[Domain] = None
    category: Optional[Category] = None
    is_synopsis: Optional[bool] = False

class Chat(BaseModel):
    user_id: str
    chat_id: str
    created_at: datetime = Field(default_factory=get_ist_now)
    files: List[File] = []
    history: List[Query] = []