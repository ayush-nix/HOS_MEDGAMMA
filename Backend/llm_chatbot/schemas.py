import uuid
from datetime import datetime
from typing import Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel


class NewChatResponse(BaseModel):
    chat_id: uuid.UUID
    user_id: str
    created_at: datetime

class QueryRequest(BaseModel):
    chat_id: uuid.UUID
    model: str
    prompt: str
    user_id: Optional[str] = None
    images: Optional[List[str]] = None  # Changed from images_base64 to match frontend
    # For backward compatibility
    images_base64: Optional[List[str]] = None

class Message(BaseModel):
    role: str
    content: str
    # sources: List[str] = []


class QueryResponse(BaseModel):
    answer: str
    # sources: List[str]
    query_type: str
    history: List[Message]


class StatusResponse(BaseModel):
    status: str
    progress: float


class MessageModel(BaseModel):
    role: str
    content: str
    sources: Optional[str] = None
    
    images: Optional[List[str]] = None  # Added for image attachments


class ChatHistory(BaseModel):
    chat_id: UUID
    created_at: datetime
    name: Optional[str] = None
    messages: List[MessageModel]


class RenameChatRequest(BaseModel):
    name: str


class RenameChatResponse(BaseModel):
    success: bool
    chat_id: str
    name: str


class UserHistoryResponse(BaseModel):
    user_id: str
    chats: List[ChatHistory]


class DeleteChatResponse(BaseModel):
    success: bool
    deleted_session_count: int
    deleted_message_count: int