from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from endpoint import router, update_status
from model_loader import MODELS_TO_PRELOAD, EMBEDMODELS_TO_RELOAD, preload_models

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Yield control to FastAPI after startup
    # Preload ML models into VRAM
    try:
        await preload_models(MODELS_TO_PRELOAD, EMBEDMODELS_TO_RELOAD)
        print("✅ Model preloading completed")
    except Exception as e:
        print(f"⚠️ Model preloading warning: {e}")

    from endpoint import init_shared_dqs
    init_shared_dqs()  # 🔥 Create DQS only after models are ready
    yield

    # You can add any shutdown logic here (optional)


# ----------------------------
# App initialization
# ----------------------------
# app = FastAPI(title="Enhanced LLM Chatbot with RAG")

app = FastAPI(
    # title=settings.PROJECT_NAME,
    title="Enhanced LLM Chatbot with RAG",
    lifespan=lifespan,
)

# Allow frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000"],  # Change in production
    allow_credentials=True,
    allow_methods=["*"],  # GET, PUT, POST, DELETE, etc.
    allow_headers=["*"],
)


# Health check endpoint
@app.get("/")
async def root():
    return {"message": "health ok!"}


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "llm-chatbot-backend-python"}


# ----------------------------
# Routes
# ----------------------------
app.include_router(router, prefix="/api", tags=["llm_chatbot"])

# RAG initialization handled per-session inside endpoint via DocumentQuerySystem
