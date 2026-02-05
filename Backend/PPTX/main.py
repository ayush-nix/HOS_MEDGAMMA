from fastapi_offline import FastAPIOffline
from fastapi.middleware.cors import CORSMiddleware
from api.endpoints import router


app = FastAPIOffline(
    title="PPT Generator API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(router)
