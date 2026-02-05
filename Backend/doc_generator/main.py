"""Main application entry point for document generator service."""
import os
from contextlib import asynccontextmanager
from fastapi_offline import FastAPIOffline
from fastapi.middleware.cors import CORSMiddleware
from endpoint import router
from config import Config

app = FastAPIOffline(title=Config.APP_TITLE, version="1.0.0")

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure with specific origins in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include router
app.include_router(router, prefix="/api", tags=["doc_generator"])
