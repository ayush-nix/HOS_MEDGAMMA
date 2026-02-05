"""Main FastAPI application for SOC Simple service."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from endpoint import router

app = FastAPI(title="SOC Simple Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/soc-simple", tags=["soc_simple"])

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "soc_simple"}
