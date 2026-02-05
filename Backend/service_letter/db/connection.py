"""MongoDB connection for service_letter service."""
import os
from motor.motor_asyncio import AsyncIOMotorClient

# MongoDB connection string (industry standard)
MONGODB_CONNECTION_STRING = os.getenv("MONGODB_CONNECTION_STRING", "mongodb://mongodb:27017")
MONGO_DB = os.getenv("MONGO_DB", "aiaas")

_mongo_client: AsyncIOMotorClient | None = None


def _get_client() -> AsyncIOMotorClient:
    """Get MongoDB client instance."""
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = AsyncIOMotorClient(MONGODB_CONNECTION_STRING)
    return _mongo_client


async def get_database():
    """Get database instance."""
    client = _get_client()
    db = client[MONGO_DB]
    return db
