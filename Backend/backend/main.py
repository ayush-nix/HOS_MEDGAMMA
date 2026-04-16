from fastapi_offline import FastAPIOffline
from contextlib import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request as StarletteRequest
from starlette.responses import JSONResponse as StarletteJSONResponse
import logging
from datetime import datetime, timedelta, timezone

from api.v1.api_router import api_router
from core.config import settings
from db.connection import connect_to_mongo, close_mongo_connection
from db.session import engine, Base
import db.aiaas_models  # noqa: F401 — register AIaaS tables for create_all
# from core.model_loader import preload_models, MODELS_TO_PRELOAD
from core.kafka_producer import kafka_producer
from core.notification_worker import notification_worker
import asyncio

from fastapi import HTTPException, Form
from fastapi.responses import FileResponse
from jose import jwt, JWTError
import os

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
IST_TZ = timezone(timedelta(hours=5, minutes=30), name="IST")

_worker_task: asyncio.Task | None = None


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

# Paths that are always allowed through even during maintenance
_MAINTENANCE_EXEMPT_PREFIXES = (
    "/api/v1/auth/maintenance/status",
    "/api/v1/auth/login",
    "/api/v1/auth/me",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
    "/api/v1/auth/iam/",
    "/api/v1/auth/ws/",
    "/iam/login",
    "/iam/logout",
    "/docs",
    "/redoc",
    "/openapi.json",
)

CORS_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000", "https://iam2.army.mil", "https://ekam.army.mil"]


class MaintenanceModeMiddleware(BaseHTTPMiddleware):
    """
    Blocks all non-admin API requests when maintenance mode is active.
    Uses the in-memory cache from the maintenance module — zero DB overhead.
    Admin identity is verified by decoding the JWT cookie locally.
    """

    async def dispatch(self, request: StarletteRequest, call_next):
        from api.v1.auth.maintenance import is_maintenance_enabled

        if not is_maintenance_enabled():
            return await call_next(request)

        path = request.url.path

        if any(path.startswith(p) for p in _MAINTENANCE_EXEMPT_PREFIXES):
            return await call_next(request)

        token = request.cookies.get("access_token")
        if token:
            try:
                payload = jwt.decode(
                    token,
                    settings.SECRET_KEY,
                    algorithms=[settings.ALGORITHM],
                )
                if payload.get("role") == "admin":
                    return await call_next(request)
            except JWTError:
                pass

        origin = request.headers.get("origin", "")
        cors_origin = origin if origin in CORS_ORIGINS else CORS_ORIGINS[0]
        return StarletteJSONResponse(
            status_code=503,
            content={
                "detail": "Service temporarily unavailable. Maintenance in progress.",
                "maintenance_mode": True,
            },
            headers={
                "Access-Control-Allow-Origin": cors_origin,
                "Access-Control-Allow-Credentials": "true",
            },
        )


@asynccontextmanager
async def lifespan(app: FastAPIOffline):
    # PostgreSQL: Create tables
    try:
        global _worker_task
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            logger.info("PostgreSQL tables created")
    except Exception as e:
        logger.exception("PostgreSQL init failed", extra={"error": str(e)})

    # PostgreSQL: Reset stale presence status for all users
    try:
        from api.v1.auth.models import User, UserSessionHistory
        from sqlalchemy import update
        async with AsyncSession(engine) as db:
            # Mark all as inactive on startup (they will reconnect WebSockets)
            await db.execute(update(User).values(is_active=False))
            # Close any open sessions in history
            await db.execute(update(UserSessionHistory).where(UserSessionHistory.logout_time == None).values(logout_time=datetime.now(timezone.utc)))
            await db.commit()
            logger.info("Stale presence statuses and sessions reset on startup")
    except Exception as e:
        logger.warning("Stale presence reset failed", extra={"error": str(e)})

    # Load maintenance mode from DB into in-memory cache
    try:
        from api.v1.auth.maintenance import load_maintenance_state_from_db
        from sqlalchemy.ext.asyncio import AsyncSession
        async with AsyncSession(engine) as db:
            await load_maintenance_state_from_db(db)
    except Exception as e:
        logger.warning("Maintenance state load skipped", extra={"error": str(e)})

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

    # Kafka: Start producer
    await kafka_producer.start()

    # Kafka: Start Notification Worker (Background Task)
    await notification_worker.start()
    _worker_task =asyncio.create_task(notification_worker.run())

    # Start inactivity timeout checker for user sessions
    try:
        from api.v1.auth.auth import check_inactive_users
        asyncio.create_task(check_inactive_users())
        logger.info("Started inactivity timeout checker (30 minutes)")
    except Exception as e:
        logger.warning("Failed to start inactivity checker", extra={"error": str(e)})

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
        await kafka_producer.stop()
        logger.info("Kafka producer stopped")
    except Exception as e:
        logger.exception("Error stopping Kafka producer", extra={"error": str(e)})

    try:
        from api.v1.endpoints.sop_compendium import close_http_clients

        await close_http_clients()
        logger.info("Shared SOP endpoint HTTP clients closed")
    except Exception as e:
        logger.exception("Error closing shared SOP endpoint HTTP clients", extra={"error": str(e)})

    if _worker_task and not _worker_task.done():
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
    
    try:
        await notification_worker.stop()
        logger.info("Notification worker stopped")
    except Exception as e:
        logger.exception("Error stopping notification worker", extra={"error": str(e)})


app = FastAPIOffline(
    title=settings.PROJECT_NAME,
     lifespan=lifespan
)

# CORS — added first so it wraps inner; MaintenanceModeMiddleware handles its own CORS headers on 503
origins = ["http://localhost:3000", "http://127.0.0.1:3000", "https://iam2.army.mil", "https://ekam.army.mil"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(MaintenanceModeMiddleware)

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
