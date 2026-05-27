import logging
import os

from config import UPLOAD_DIR, CLEANED_DATA_DIR, STATIC_DIR
from database import init_pools, close_pools, init_hospital_db
from routes.chat import db_executor, schema_introspector, schema_pruner

logger = logging.getLogger("medical")

# Ensure required directories exist
UPLOAD_DIR.mkdir(exist_ok=True)
CLEANED_DATA_DIR.mkdir(exist_ok=True)
STATIC_DIR.mkdir(exist_ok=True)


async def on_startup():
    """Run all initialisation tasks when the app starts."""
    logger.info("=" * 50)
    logger.info("Medical NL2SQL API Started - Complete Hospital Pipeline")
    logger.info(f"Upload directory:       {UPLOAD_DIR}")
    logger.info(f"Cleaned data directory: {CLEANED_DATA_DIR}")
    logger.info(f"Static directory:       {STATIC_DIR}")

    # Initialize database connection pools
    logger.info("Initializing asyncpg connection pools...")
    await init_pools()

    # Connect the SQL executor
    db_dsn = os.getenv(
        "POSTGRES_CONNECTION_HOSPITAL",
        "postgresql://postgres:postgres@hospital-db:5432/military_hospital",
    )
    logger.info("Connecting to PostgreSQL...")
    db_executor.set_connection(db_dsn)

    # Initialise DB tables
    try:
        logger.info("Initializing hospital database tables...")
        await init_hospital_db()
        logger.info("Hospital database tables ready.")
    except Exception as e:
        logger.error(f"Failed to initialize hospital database: {e}", exc_info=True)

    # Introspect schema
    try:
        logger.info(
            "Introspecting schema profiles for admissions_v2 from PostgreSQL..."
        )
        result = schema_introspector.introspect_postgres(db_executor, "admissions_v2")
        profiles = result["profiles"]

        if not schema_pruner.columns:
            schema_pruner.columns = result["metadata"]
        schema_pruner.column_profiles = profiles
        logger.info("Schema loaded successfully.")
    except Exception as e:
        logger.error(f"Failed to load schema: {e}", exc_info=True)

    logger.info("=" * 50)


async def on_shutdown():
    """Run cleanup tasks when the app shuts down."""
    logger.info("Shutting down Medical NL2SQL API...")
    await close_pools()
    logger.info("Database pools closed.")
