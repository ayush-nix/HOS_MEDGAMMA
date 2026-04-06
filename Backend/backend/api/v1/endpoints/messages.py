import json
import logging
from pathlib import Path
from typing import List, Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.auth.dependencies import admin_required
from db.session import get_db
from services import notification_service

logger = logging.getLogger(__name__)


class MessageCreate(BaseModel):
    """Payload for creating a new in-memory message."""

    text: str
    


class MessageUpdate(BaseModel):
    """Payload for updating an existing in-memory message."""

    text: Optional[str] = None



class Message(BaseModel):
    """Message model returned by the API."""

    id: str
    text: str



router = APIRouter(prefix="/api/v1/messages", tags=["messages"])

_MESSAGE_FILE = Path(__file__).parent / "messages.json"


def _load_messages() -> List[Message]:
    """Read messages from the JSON file; return empty list when file missing."""
    if not _MESSAGE_FILE.exists():
        return []
    with _MESSAGE_FILE.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return [Message(**item) for item in data]


def _save_messages(messages: List[Message]) -> None:
    """Persist messages to the JSON file."""
    # Serialize Pydantic models to plain dicts to keep the file human-readable.
    payload = [message.dict() for message in messages]
    with _MESSAGE_FILE.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def _get_message_index(messages: List[Message], message_id: str) -> int:
    for idx, message in enumerate(messages):
        if message.id == message_id:
            return idx
    return -1


@router.get("/", response_model=List[Message])
async def list_messages() -> List[Message]:
    """
    Return all messages persisted in the JSON file.
    """
    print('chala')
    return _load_messages()


@router.get("/{message_id}", response_model=Message)
async def get_message(message_id: str) -> Message:
    """
    Get a single message by its ID.
    """

    messages = _load_messages()
    idx = _get_message_index(messages, message_id)
    if idx == -1:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    return messages[idx]


@router.post("/", response_model=Message, status_code=status.HTTP_201_CREATED)
async def create_message(
    payload: MessageCreate,
    admin=Depends(admin_required),
    db: AsyncSession = Depends(get_db),
) -> Message:
    """
    Create a new message and persist it to the JSON file.
    Broadcasts a notification to all active users.
    """
    messages = _load_messages()
    message = Message(id=str(uuid4()), **payload.dict())
    messages.append(message)
    _save_messages(messages)

    try:
        await notification_service.notify_admin_message(db, payload.text)
    except Exception as e:
        logger.warning("Failed to send admin message notification: %s", e)

    return message


@router.post("/{message_id}", response_model=Message)
async def update_message(message_id: str, payload: MessageUpdate, admin=Depends(admin_required)) -> Message:
    """
    Update an existing message in the JSON file.
    Only provided fields will be updated.
    """

    messages = _load_messages()
    idx = _get_message_index(messages, message_id)
    if idx == -1:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )

    stored = messages[idx]
    # Use .dict(exclude_unset=True) and .copy for compatibility with Pydantic v1.
    update_data = payload.dict(exclude_unset=True)
    updated = stored.copy(update=update_data)
    messages[idx] = updated
    _save_messages(messages)
    return updated


@router.delete("/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_message(message_id: str, admin=Depends(admin_required)) -> None:
    """
    Delete a message by its ID.
    """

    messages = _load_messages()
    idx = _get_message_index(messages, message_id)
    if idx == -1:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )

    messages.pop(idx)
    _save_messages(messages)
