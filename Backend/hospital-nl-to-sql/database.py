import logging
import asyncpg

from config import USER_DB_DSN, USERS_DB_DSN, MONGODB_URL

logger = logging.getLogger("medical")

# ── MongoDB ────────────────────────────────────────────────────
try:
    from motor.motor_asyncio import AsyncIOMotorClient
    MONGODB_AVAILABLE = True
except ImportError:
    MONGODB_AVAILABLE = False
    logger.warning("MongoDB not available, chat features will be limited")

_mongo_client = None


def get_mongo_client():
    """Lazy-initialize async MongoDB client on first use."""
    global _mongo_client

    if _mongo_client is not None:
        return _mongo_client

    if not MONGODB_AVAILABLE:
        logger.warning("MongoDB driver not available")
        return None

    try:
        _mongo_client = AsyncIOMotorClient(MONGODB_URL, serverSelectionTimeoutMS=5000)
        logger.info("MongoDB async client initialized successfully")
        return _mongo_client
    except Exception as e:
        logger.error(f"MongoDB client initialization failed: {e}")
        return None


# ── asyncpg connection pools ───────────────────────────────────
# Pools are initialized once at application startup via init_pools().
# Every route acquires a connection with `async with pool.acquire()`,
# which guarantees the connection is returned even on exceptions —
# eliminating the connection-leak problem entirely.

_hospital_pool: asyncpg.Pool | None = None
_users_pool: asyncpg.Pool | None = None


async def init_pools(min_size: int = 2, max_size: int = 10) -> None:
    """Create asyncpg pools for both databases. Call once on app startup."""
    global _hospital_pool, _users_pool

    _hospital_pool = await asyncpg.create_pool(
        dsn=USER_DB_DSN, min_size=min_size, max_size=max_size
    )
    _users_pool = await asyncpg.create_pool(
        dsn=USERS_DB_DSN, min_size=min_size, max_size=max_size
    )
    logger.info("asyncpg connection pools initialized")


async def close_pools() -> None:
    """Gracefully close both pools on app shutdown."""
    if _hospital_pool:
        await _hospital_pool.close()
    if _users_pool:
        await _users_pool.close()
    logger.info("asyncpg connection pools closed")


def get_hospital_pool() -> asyncpg.Pool:
    if _hospital_pool is None:
        raise RuntimeError("Hospital DB pool not initialized — call init_pools() at startup")
    return _hospital_pool


def get_users_pool() -> asyncpg.Pool:
    if _users_pool is None:
        raise RuntimeError("Users DB pool not initialized — call init_pools() at startup")
    return _users_pool


# ── Initialization ─────────────────────────────────────────────
async def init_hospital_db() -> None:
    """Create required hospital database tables if they don't exist."""
    async with get_hospital_pool().acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS hospital_chat_permissions (
                id SERIAL PRIMARY KEY,
                user_id VARCHAR(255) UNIQUE NOT NULL,
                has_access BOOLEAN DEFAULT FALSE,
                granted_by VARCHAR(255),
                granted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS hospital_processed_files (
                id SERIAL PRIMARY KEY,
                filename VARCHAR(255) UNIQUE NOT NULL,
                rows_processed INTEGER,
                ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                ingested_by VARCHAR(255)
            );
        """)
    logger.info("Hospital database tables initialized successfully")


# ── File-processing helpers ────────────────────────────────────
async def is_file_processed(filename: str) -> bool:
    """Return True if the filename has already been ingested."""
    async with get_hospital_pool().acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id FROM hospital_processed_files WHERE filename = $1",
            filename,
        )
        return row is not None


async def mark_file_as_processed(filename: str, rows: int, user_id: str) -> None:
    """Upsert a processed-file record."""
    async with get_hospital_pool().acquire() as conn:
        await conn.execute(
            """
            INSERT INTO hospital_processed_files (filename, rows_processed, ingested_by)
            VALUES ($1, $2, $3)
            ON CONFLICT (filename) DO UPDATE SET
                rows_processed = EXCLUDED.rows_processed,
                ingested_at    = CURRENT_TIMESTAMP,
                ingested_by    = EXCLUDED.ingested_by
            """,
            filename, rows, user_id,
        )