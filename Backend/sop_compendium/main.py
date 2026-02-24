from fastapi import FastAPI
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from fastapi.middleware.cors import CORSMiddleware
from endpoint import router, SESSION_DS
from ds import MultiCollectionQueryManager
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
    # Robust initialization with retries to avoid race conditions on cold start
    logger.info("Initializing admin SOP collection")
    attempts = 5
    delay_seconds = 1
    for attempt in range(1, attempts + 1):
        try:
            SESSION_DS["admin"] = MultiCollectionQueryManager("db")
            # If initialized with at least empty dict, consider success
            logger.info("Admin SOP collection initialized", extra={"attempt": attempt})
            return
        except Exception as e:
            if attempt == attempts:
                # Last attempt failed; keep empty admin to allow lazy loading
                logger.exception("Admin SOP collection initialization failed after retries", extra={"attempts": attempts, "error": str(e)})
                SESSION_DS["admin"] = MultiCollectionQueryManager("db")
                return
            logger.warning("Admin SOP collection initialization failed; retrying", extra={"attempt": attempt, "error": str(e)})
            await asyncio.sleep(delay_seconds)
