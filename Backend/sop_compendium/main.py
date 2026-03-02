from fastapi import FastAPI
import logging
import asyncio
from datetime import datetime, timedelta, timezone
from fastapi.middleware.cors import CORSMiddleware
from endpoint import router, set_admin_dq
from ds import MultiCollectionQueryManager
from config import Config
from fastapi_offline import FastAPIOffline

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
IST_TZ = timezone(timedelta(hours=5, minutes=30), name="IST")


class ISTFormatter(logging.Formatter):
    """Force log timestamps to IST regardless of host timezone settings."""

    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, tz=IST_TZ)
        if datefmt:
            return dt.strftime(datefmt)
        return dt.strftime("%Y-%m-%d %H:%M:%S %Z")


def configure_ist_logging():
    logging.basicConfig(level=logging.INFO, force=True)
    formatter = ISTFormatter(LOG_FORMAT, datefmt="%Y-%m-%d %H:%M:%S %Z")
    root_logger = logging.getLogger()
    for handler in root_logger.handlers:
        handler.setFormatter(formatter)


configure_ist_logging()
logger = logging.getLogger(__name__)

app = FastAPIOffline()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, tags=["/sop_compendium"])


@app.on_event("startup")
async def initialize_admin_collection():
    """Initialize admin MCQ by scanning the db/ directory for existing domains.
    
    No HTTP calls are made — domains are discovered from the filesystem.
    This is fast and doesn't depend on the backend service being up.
    """
    logger.info("Initializing admin SOP collection from filesystem")
    try:
        mcq = MultiCollectionQueryManager("db", load_collections=True)
        set_admin_dq(mcq)
        logger.info(
            "Admin SOP collection initialized",
            extra={"domains_loaded": len(mcq.collections)},
        )
    except Exception as e:
        logger.exception("Admin SOP collection initialization failed", extra={"error": str(e)})
        # Fallback: empty shell — domains will be lazy-loaded per request
        set_admin_dq(MultiCollectionQueryManager("db", load_collections=False))




