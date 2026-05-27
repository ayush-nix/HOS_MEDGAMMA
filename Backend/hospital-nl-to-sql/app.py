import logging

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi_offline import FastAPIOffline

from config import STATIC_DIR
from startup import on_startup, on_shutdown
from routes import chat, admin, upload

# ── Logging ───────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("medical")

# ── App ───────────────────────────────────────────────────────
app = FastAPIOffline(
    title="Medical NL2SQL API - Hospital Service",
    description="Hospital API with complete NL2SQL pipeline and user management",
    version="2.0.0",
)

# ── Middleware ────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "DELETE", "PATCH"],
    allow_headers=["*"],
)

# ── Exception handler ─────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"Unhandled error: {type(exc).__name__}: {exc}")
    return JSONResponse(
        status_code=500,
        content={"error": str(exc), "type": type(exc).__name__},
    )

# ── Static files ──────────────────────────────────────────────
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ── Routers ───────────────────────────────────────────────────
app.include_router(chat.router)
app.include_router(admin.router)
app.include_router(upload.router)

# ── Startup ───────────────────────────────────────────────────
@app.on_event("startup")
async def startup_event():
    await on_startup()


# ── Shutdown ──────────────────────────────────────────────────
@app.on_event("shutdown")
async def shutdown_event():
    await on_shutdown()
