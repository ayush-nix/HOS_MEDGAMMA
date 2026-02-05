from fastapi import FastAPI
import asyncio
from fastapi.middleware.cors import CORSMiddleware
from endpoint import router, SESSION_DS
from ds import MultiCollectionQueryManager
from fastapi_offline import FastAPIOffline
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
    attempts = 5
    delay_seconds = 1
    for attempt in range(1, attempts + 1):
        try:
            SESSION_DS["admin"] = MultiCollectionQueryManager("db")
            # If initialized with at least empty dict, consider success
            return
        except Exception:
            if attempt == attempts:
                # Last attempt failed; keep empty admin to allow lazy loading
                SESSION_DS["admin"] = MultiCollectionQueryManager("db")
                return
            await asyncio.sleep(delay_seconds)
