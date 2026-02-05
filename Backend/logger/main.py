from fastapi import FastAPI
from db import Base, engine
from routes import router
from fastapi.middleware.cors import CORSMiddleware
import models  

app = FastAPI(title="Logger Service")

@app.on_event("startup")
async def on_startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # or ["https://localhost"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
