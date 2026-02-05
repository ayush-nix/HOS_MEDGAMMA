from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from core.config import settings

DATABASE_URL = settings.POSTGRES_CONNECTION_STRING.strip()

engine = None
SessionLocal = None
sync_engine = None
SyncSessionLocal = None

if DATABASE_URL: 
    # Async engine for FastAPI endpoints
    engine = create_async_engine(DATABASE_URL, echo=True, pool_size=70, max_overflow=30, pool_timeout=30)

    SessionLocal = sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )
    
    # Sync engine for Celery tasks
    sync_database_url = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    sync_engine = create_engine(sync_database_url, echo=True)
    
    SyncSessionLocal = sessionmaker(
        bind=sync_engine,
        class_=Session,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )

Base = declarative_base()


async def get_db():
    if not SessionLocal:
        raise RuntimeError(
            "Database is not configured. POSTGRES_CONNECTION_STRING is empty."
        )
    async with SessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
