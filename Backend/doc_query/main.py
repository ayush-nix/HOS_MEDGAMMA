from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from endpoint import router
from fastapi_offline import FastAPIOffline

app = FastAPIOffline()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, tags=["/ai-doc-query"])
