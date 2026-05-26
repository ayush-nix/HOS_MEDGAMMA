from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = "default"
    use_cache: Optional[bool] = True


class QueryResponse(BaseModel):
    query: str
    sql: Optional[str] = None
    answer: str
    data: Optional[dict] = None


class ChatSession(BaseModel):
    chat_id: str
    user_id: str
    name: str
    created_at: datetime
    updated_at: datetime
    message_count: int


class ChatMessage(BaseModel):
    session_id: str
    user_id: str
    role: str
    content: str
    timestamp: datetime
    sql_query: Optional[str] = None
    query_result: Optional[dict] = None


class HospitalUser(BaseModel):
    id: str
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None


# Fallback User model used when backend auth is not available
class User(BaseModel):
    id: str
    role: str
    is_active: bool = True

    def is_admin(self):
        return self.role == "admin"
