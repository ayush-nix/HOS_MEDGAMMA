from pydantic import BaseModel, Field
from typing import List, Optional, Any
from schemas.domain import Domain, Category
from schemas.file import File
from datetime import datetime, timezone
import uuid


def utc_now():
    """Return current time in UTC (timezone-aware) so serialization is unambiguous."""
    return datetime.now(timezone.utc)


def _serialize_dt(dt: datetime) -> str:
    """Serialize datetime with explicit 'Z' suffix for UTC."""
    return dt.isoformat().replace("+00:00", "Z")


class File(File):
    pass

class Query(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    query: str
    context: Optional[List[Any]] = None
    answer: str
    timestamp: datetime = Field(default_factory=utc_now)
    domain: Optional[Domain] = None
    category: Optional[Category] = None
    is_synopsis: Optional[bool] = False

    class Config:
        json_encoders = {datetime: _serialize_dt}

class Chat(BaseModel):
    user_id: str
    chat_id: str
    created_at: datetime = Field(default_factory=utc_now)
    files: List[File] = []
    history: List[Query] = []

    class Config:
        json_encoders = {datetime: _serialize_dt}