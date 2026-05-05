import os
from datetime import timezone
from motor.motor_asyncio import AsyncIOMotorClient


# Mongo configuration (env overrides with sensible defaults)
MONGO_HOST = os.getenv("MONGO_HOST_LLM", "mongodb")
MONGO_PORT = int(os.getenv("MONGO_PORT_LLM", "27017"))
MONGO_USER = os.getenv("MONGO_USER_LLM", "")
MONGO_PASSWORD = os.getenv("MONGO_PASSWORD_LLM", "")
MONGO_DB = os.getenv("MONGO_DB_LLM", "llm_chatbot_db")
MONGO_AUTH_DB = os.getenv("MONGO_AUTH_DB_LLM", "admin")
MONGO_URI_OVERRIDE = os.getenv("MONGODB_CONNECTION_STRING_LLM", "")


def _build_mongo_uri() -> str:
    if MONGO_URI_OVERRIDE:
        return MONGO_URI_OVERRIDE
    if MONGO_USER and MONGO_PASSWORD:
        return (
            f"mongodb://{MONGO_USER}:{MONGO_PASSWORD}@{MONGO_HOST}:{MONGO_PORT}/"
            f"{MONGO_DB}?authSource={MONGO_AUTH_DB}"
        )
    return f"mongodb://{MONGO_HOST}:{MONGO_PORT}/{MONGO_DB}"


_mongo_client: AsyncIOMotorClient | None = None


def _get_client() -> AsyncIOMotorClient:
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = AsyncIOMotorClient(
            _build_mongo_uri(),
            tz_aware=True,
            tzinfo=timezone.utc,
        )
    return _mongo_client


async def get_db():
    client = _get_client()
    db = client[MONGO_DB]
    try:
        yield db
    finally:
        # Keep global client alive; FastAPI will handle shutdown
        pass
