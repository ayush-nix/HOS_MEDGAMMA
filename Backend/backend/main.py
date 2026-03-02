from fastapi_offline import FastAPIOffline
from contextlib import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware
import logging
from datetime import datetime, timedelta, timezone

from api.v1.api_router import api_router
from core.config import settings
from db.connection import connect_to_mongo, close_mongo_connection
from db.session import engine, Base
# from core.model_loader import preload_models, MODELS_TO_PRELOAD

from fastapi import HTTPException, Form
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
import os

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

@asynccontextmanager
async def lifespan(app: FastAPIOffline):
    # PostgreSQL: Create tables
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            logger.info("PostgreSQL tables created")
    except Exception as e:
        logger.exception("PostgreSQL init failed", extra={"error": str(e)})

    # MongoDB: Connect
    try:
        await connect_to_mongo()
        logger.info("MongoDB connected")
    except Exception as e:
        logger.exception("MongoDB connection failed", extra={"error": str(e)})

    # Clear stale publish locks from unclean shutdown
    try:
        from services.domain_service import get_domain_service
        ds = get_domain_service()
        all_domains = await ds.list_domains()
        for d in all_domains:
            if d.get("is_publishing"):
                domain_name = d.get("name", "")
                await ds.clear_publishing(domain_name)
                await ds.update_publish_status(domain_name, "failed", error="Stale lock cleared on startup")
                logger.warning("Cleared stale publish lock", extra={"domain": domain_name})
    except Exception as e:
        logger.warning("Stale publish lock recovery skipped", extra={"error": str(e)})

    # Preload ML models into VRAM
    # try:
    #     await preload_models(MODELS_TO_PRELOAD)
    #     print("Model preloading completed")
    # except Exception as e:
    #     print(f"Model preloading warning: {e}")

    yield

    try:
        await close_mongo_connection()
        logger.info("MongoDB connection closed")
    except Exception as e:
        logger.exception("Error closing MongoDB connection", extra={"error": str(e)})

    try:
        from api.v1.endpoints.sop_compendium import close_http_clients

        await close_http_clients()
        logger.info("Shared SOP endpoint HTTP clients closed")
    except Exception as e:
        logger.exception("Error closing shared SOP endpoint HTTP clients", extra={"error": str(e)})


app = FastAPIOffline(
    title=settings.PROJECT_NAME,
     lifespan=lifespan
)

# CORS
origins = ["http://localhost:3000", "http://127.0.0.1:3000","https://iam2.army.mil"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)

APP_FILE_MAP = {
    'Chitra AI': r'standalone/Psychological_App.tar',
    'Document Query': r'standalone/AI_Doc_App.tar',
    'Psychological Assessment': r'standalone/Psychological_App.tar',
    'Medical Assessment': r'standalone/Medical_App.tar',
    'News Aggregator': r'standalone/news-agg.zip'
    # 'Virtual Clerk': r'C:\Users\Idex\Desktop\standalone\Psychological_App.tar',
    # 'AI File Organiser': r'C:\Users\Idex\Desktop\standalone\AI_Doc_App.tar',
    # 'X Face': r'C:\Users\Idex\Desktop\standalone\Psychological_App.tar',
    # 'Avekshan': r'C:\Users\Idex\Desktop\standalone\AI_Doc_App.tar',
    # 'RDDS': r'C:\Users\Idex\Desktop\standalone\Medical_App.tar',
    # 'VTS': r'C:\Users\Idex\Desktop\standalone\Psychological_App.tar',
}

HELPBOOK_FILENAME = "EKAM Helpbook.docx"
HELPBOOK_PATH = os.path.join(os.path.dirname(__file__), "help", HELPBOOK_FILENAME)

@app.get("/helpbook/download")
async def download_app():
    return FileResponse(
        path=HELPBOOK_PATH,
        filename=HELPBOOK_FILENAME,
        media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )

@app.post("/download")
async def download_app(app: str = Form(...)):
    """Download app file by name sent in FormData"""
    if not app:
        raise HTTPException(status_code=400, detail="App name is required")
    
    file_path = APP_FILE_MAP.get(app)
    logger.info("Standalone app download requested", extra={"app_name": app})
    if not file_path:
        raise HTTPException(status_code=404, detail="App not found")
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    
    filename = os.path.basename(file_path)
    logger.info("Standalone app download resolved", extra={"app_name": app, "file_name": filename})
    return FileResponse(
        path=file_path,
        filename=filename,
        media_type='application/x-tar'
    )
