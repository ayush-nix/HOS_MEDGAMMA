"""FastAPI entry point for the SLM service."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import chat_repo
from .routes import router as slm_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("slm_service")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("SLM service starting up")
    await chat_repo.connect_to_mongo()
    logger.info("MongoDB connection established")
    try:
        yield
    finally:
        await chat_repo.close_mongo_connection()
        logger.info("SLM service shutdown complete")


app = FastAPI(title="EKAM SLM Service", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok", "service": "slm_service"}


app.include_router(slm_router)
