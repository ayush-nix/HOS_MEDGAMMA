"""
Medical NL2SQL — Configuration
Overrides base config for the military hospital dataset.
"""
import os


class MedicalConfig:
    # ── Ollama LLM Settings ──────────────────────────────────────
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://172.17.0.1:11434")

    REASONING_MODEL = os.getenv("REASONING_MODEL", "llama3.1:8b")
    SQL_MODEL = os.getenv("SQL_MODEL", "llama3.1:8b")
    FALLBACK_REASONING_MODEL = os.getenv("FALLBACK_REASONING_MODEL", "llama3.1:8b")
    FALLBACK_SQL_MODEL = os.getenv("FALLBACK_SQL_MODEL", "llama3.1:8b")

    # ── Generation Parameters ────────────────────────────────────
    COT_TEMPERATURE = 0.1
    SQL_TEMPERATURE = 0.0
    REFINER_TEMPERATURE = 0.0

    COT_NUM_CTX = 8192
    SQL_NUM_CTX = 4096
    REFINER_NUM_CTX = 4096
    CRITIC_NUM_CTX = 2048

    # ── Schema Pruning ───────────────────────────────────────────
    # 67 columns in unified table — need generous budget
    PRUNE_BASE_BUDGET = 35
    PRUNE_MAX_BUDGET = 55
    PRUNE_MANDATORY_COLS = [
        "data_year", "medical_unit", "diagnosis_code1d", "diagnosis",
        "disease_standard_name", "icd_chapter",
        "admsn_date", "dschrg_date", "los_days", "category", "disposal",
        "admsn_type", "relation", "is_death",
    ]

    # ── SQL Execution Safety ─────────────────────────────────────
    QUERY_TIMEOUT_SECONDS = 60  # Larger dataset needs more time
    MAX_RESULT_ROWS = 10_000
    MAX_REFINER_RETRIES = 2

    # ── Input Guardrails ─────────────────────────────────────────
    MAX_QUERY_LENGTH = 500

    # ── Cache Settings ───────────────────────────────────────────
    CACHE_MAX_SIZE = 500
    CACHE_TTL_SECONDS = 3600

    # ── Server Settings ──────────────────────────────────────────
    HOST = os.getenv("HOST", "0.0.0.0")
    PORT = int(os.getenv("PORT", "8001"))


import os
from pathlib import Path

# ── Admin ──────────────────────────────────────────────────────
HOSPITAL_ADMIN_EMAIL = os.getenv("HOSPITAL_ADMIN_EMAIL", "temp@gmail.com")

# ── Auth ───────────────────────────────────────────────────────
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise ValueError("SECRET_KEY environment variable must be set")
ALGORITHM = "HS256"

# ── Database DSNs ──────────────────────────────────────────────
USER_DB_DSN = os.getenv(
    "POSTGRES_CONNECTION_HOSPITAL",
    "postgresql://postgres:postgres@hospital-db:5432/military_hospital"
)

_raw_users_dsn = os.getenv("USERS_DB_DSN", "") or os.getenv(
    "POSTGRES_CONNECTION_STRING",
    "postgresql://user::password@pgbouncer:6432/aiaas"
)
USERS_DB_DSN = _raw_users_dsn.replace("postgresql+asyncpg", "postgresql")

# ── MongoDB ────────────────────────────────────────────────────
MONGODB_URL = os.getenv("MONGODB_CONNECTION_STRING", "mongodb://mongodb:27017")

# ── Filesystem ────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
UPLOAD_DIR = BASE_DIR / "uploads"
CLEANED_DATA_DIR = BASE_DIR / "cleaned_data"
STATIC_DIR = BASE_DIR / "static"
