from pydantic import BaseModel, Field
from typing import List, Optional, Any
from schemas.domain import Domain, Category
from schemas.file import File
from datetime import datetime
import pytz
import uuid

ist_tz = pytz.timezone('Asia/Kolkata')

def get_ist_now():
    """Get current time in IST as naive datetime"""
    return datetime.now(ist_tz).replace(tzinfo=None)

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