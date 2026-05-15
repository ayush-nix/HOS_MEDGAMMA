"""Request/response models for the SLM service API."""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class NewChatResponse(BaseModel):
    chat_id: str


class QueryRequest(BaseModel):
    chat_id: str
    prompt: str = Field(..., min_length=1)


class QueryResponseModel(BaseModel):
    answer: str
    chat_id: str
    meta: dict[str, Any] = Field(default_factory=dict)


class Message(BaseModel):
    role: str
    content: str
    ts: datetime | None = None
    meta: dict[str, Any] | None = None


class ChatSummary(BaseModel):
    chat_id: str
    user_id: str
    slm_type: str
    title: str
    messages: list[Message] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class HistoryResponse(BaseModel):
    chats: list[ChatSummary]


class RenameRequest(BaseModel):
    chat_id: str
    name: str = Field(..., min_length=1, max_length=200)


class SimpleOk(BaseModel):
    ok: bool = True
