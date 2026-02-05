from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from endpoint import router

app = FastAPI(title="Service Letter Generator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api", tags=["service_letter"])

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "service_letter"}


