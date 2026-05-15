"""Async MongoDB repository for SLM chat documents.

One collection, `slm_chats`, holds every SLM's per-user chats. The shape is:

    {
      chat_id, user_id, slm_type, title,
      messages: [{role, content, ts, meta?}],
      provider_state: {...},        # opaque per-provider blob
      created_at, updated_at,
    }
"""
import os
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None
SLM_COLLECTION = os.getenv("SLM_COLLECTION", "slm_chats")


async def connect_to_mongo() -> None:
    global _client, _db
    if _client is not None:
        return
    mongodb_connection_string = os.getenv("MONGODB_CONNECTION_STRING", "")
    database_name = os.getenv("MONGO_INITDB_DATABASE", "aiaas")
    if not mongodb_connection_string:
        raise RuntimeError("MONGODB_CONNECTION_STRING is not configured")
    _client = AsyncIOMotorClient(mongodb_connection_string)
    await _client.admin.command("ping")
    _db = _client[database_name]
    col = _db[SLM_COLLECTION]
    await col.create_index([("chat_id", ASCENDING)], unique=True, name="uniq_chat_id")
    await col.create_index(
        [("user_id", ASCENDING), ("slm_type", ASCENDING), ("updated_at", DESCENDING)],
        name="user_type_updated",
    )


async def close_mongo_connection() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client = None
    _db = None


def _collection() -> AsyncIOMotorCollection:
    if _db is None:
        raise RuntimeError("MongoDB is not connected")
    return _db[SLM_COLLECTION]


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def create_session(chat_id: str, user_id: str, slm_type: str) -> dict[str, Any]:
    now = _now()
    doc = {
        "chat_id": chat_id,
        "user_id": user_id,
        "slm_type": slm_type,
        "title": "New Chat",
        "messages": [],
        "provider_state": {},
        "created_at": now,
        "updated_at": now,
    }
    await _collection().insert_one(doc)
    return doc


async def assert_ownership(chat_id: str, user_id: str, slm_type: str) -> dict[str, Any]:
    doc = await _collection().find_one(
        {"chat_id": chat_id, "user_id": user_id, "slm_type": slm_type}
    )
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    return doc


async def append_message(
    chat_id: str,
    message: dict[str, Any],
    auto_title: bool = False,
) -> None:
    message = {**message, "ts": message.get("ts") or _now()}
    update: dict[str, Any] = {
        "$push": {"messages": message},
        "$set": {"updated_at": _now()},
    }
    if auto_title and message.get("role") == "user":
        raw = str(message.get("content") or "")
        title = raw[:50] + ("..." if len(raw) > 50 else "")
        if title:
            update["$set"]["title"] = title
    await _collection().update_one({"chat_id": chat_id}, update)


async def finalize_turn(
    chat_id: str,
    assistant_message: dict[str, Any],
    provider_state: dict[str, Any],
) -> None:
    """Atomic: push assistant message + update provider_state + bump updated_at."""
    assistant_message = {**assistant_message, "ts": assistant_message.get("ts") or _now()}
    await _collection().update_one(
        {"chat_id": chat_id},
        {
            "$push": {"messages": assistant_message},
            "$set": {
                "provider_state": provider_state,
                "updated_at": _now(),
            },
        },
    )


async def list_by_user_and_type(user_id: str, slm_type: str) -> list[dict[str, Any]]:
    cursor = (
        _collection()
        .find(
            {"user_id": user_id, "slm_type": slm_type},
            projection={"provider_state": 0},
        )
        .sort("updated_at", DESCENDING)
    )
    results: list[dict[str, Any]] = []
    async for doc in cursor:
        doc.pop("_id", None)
        results.append(doc)
    return results


async def rename(chat_id: str, user_id: str, slm_type: str, name: str) -> bool:
    res = await _collection().update_one(
        {"chat_id": chat_id, "user_id": user_id, "slm_type": slm_type},
        {"$set": {"title": name, "updated_at": _now()}},
    )
    return res.matched_count > 0


async def delete(chat_id: str, user_id: str, slm_type: str) -> bool:
    res = await _collection().delete_one(
        {"chat_id": chat_id, "user_id": user_id, "slm_type": slm_type}
    )
    return res.deleted_count > 0
