"""
C2D Configuration — Air-Gapped Analytics Dashboard
All paths, limits, and constants used across the application.
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ── Storage Paths ──────────────────────────────────────────────
UPLOAD_DIR = os.path.join(BASE_DIR, 'data', 'uploads')
PARQUET_DIR = os.path.join(BASE_DIR, 'data', 'parquet')
CACHE_DIR = os.path.join(BASE_DIR, 'data', 'cache')
LOG_DIR = os.path.join(BASE_DIR, 'logs')
DB_PATH = os.path.join(BASE_DIR, 'data', 'c2d.db')

# ── Upload Limits ──────────────────────────────────────────────
MAX_UPLOAD_SIZE_MB = 500
MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024
ALLOWED_EXTENSIONS = {
    'csv', 'tsv', 'txt',
    'xls', 'xlsx', 'xlsb', 'ods',
    'json',
    'parquet', 'pq',
    'zip', 'tar', 'gz', 'tar.gz',
}

# ── Parsing Configuration ─────────────────────────────────────
ENCODING_CASCADE = ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252', 'iso-8859-1']
DELIMITER_CASCADE = [',', ';', '\t', '|']
CHUNK_SIZE = 100_000  # rows per chunk for large files
LARGE_FILE_THRESHOLD = 50_000_000  # 50MB — switch to chunked mode

# ── Schema Inference ──────────────────────────────────────────
SAMPLE_SIZE_FOR_INFERENCE = 5000
NUMERIC_THRESHOLD = 0.90       # >90% parseable as number → numeric
DATETIME_THRESHOLD = 0.60      # >60% parseable as date → datetime
BOOLEAN_THRESHOLD = 0.95       # >95% match boolean patterns
ID_UNIQUE_RATIO = 0.95         # unique_ratio > 95% → likely ID
CONSTANT_THRESHOLD = 0.98      # top value >98% → near-constant
LEADING_ZERO_THRESHOLD = 0.20  # >20% leading zeros → not numeric, likely code

DATE_FORMATS = [
    '%Y-%m-%d', '%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S',
    '%Y/%m/%d', '%Y/%m/%d %H:%M:%S',
    '%d-%m-%Y', '%d/%m/%Y', '%d-%m-%Y %H:%M:%S',
    '%m-%d-%Y', '%m/%d/%Y', '%m/%d/%Y %H:%M:%S',
    '%d-%b-%Y', '%d %b %Y', '%d %B %Y',
    '%b %d, %Y', '%B %d, %Y',
    '%Y%m%d',
]

BOOLEAN_VALUES = {
    'true', 'false', 'yes', 'no', 'y', 'n', 't', 'f',
    '1', '0', 'on', 'off',
}

# ── Chart Relevance ────────────────────────────────────────────
SHOWCASE_THRESHOLD = 75
RECOMMENDED_THRESHOLD = 50
AVAILABLE_THRESHOLD = 30
HIDDEN_THRESHOLD = 15

MAX_PIE_SLICES = 8
MAX_BAR_CATEGORIES = 20
MAX_SCATTER_POINTS = 5000
HEXBIN_THRESHOLD = 50000
TOP_K_DEFAULT = 20

CRAMERS_V_SHOWCASE = 0.20
CRAMERS_V_AVAILABLE = 0.10

# ── Correlation ────────────────────────────────────────────────
MAX_CORRELATION_COLUMNS = 30
STRONG_CORRELATION = 0.70
MODERATE_CORRELATION = 0.50
WEAK_CORRELATION = 0.30

# ── Forecasting ────────────────────────────────────────────────
MIN_FORECAST_POINTS = 50
FORECAST_HORIZON_RATIO = 0.20
MAX_FORECAST_HORIZON = 60
NOISE_LOW = 0.3
NOISE_HIGH = 0.7
SEASONALITY_STRENGTH_THRESHOLD = 0.40
FORECAST_TIMEOUT_SECONDS = 120

# Model tier thresholds (research-backed minimums)
TIER_BASIC = 50        # Naive, Moving Average, SES
TIER_INTERMEDIATE = 100 # + ARIMA, + Holt-Winters (needs 2 seasonal cycles)
TIER_ADVANCED = 200     # + SARIMA, + RandomForest

# Frequency options for user selection
FREQUENCY_OPTIONS = ['auto', 'daily', 'weekly', 'monthly', 'quarterly', 'annually']

# ── Data Quality ───────────────────────────────────────────────
NULL_MINOR = 0.05        # <5%
NULL_MODERATE = 0.15     # 5-15%
NULL_SIGNIFICANT = 0.30  # 15-30%
NULL_SEVERE = 0.50       # 30-50%
NULL_EXTREME = 0.80      # >80%

# ── Performance ────────────────────────────────────────────────
TIMEOUT_PARSE = 60
TIMEOUT_STATS = 30
TIMEOUT_CORRELATION = 30
TIMEOUT_AGGREGATION = 10
DOWNSAMPLE_THRESHOLD = 10000

# ── Name Patterns for Bonus Scoring ───────────────────────────
BUSINESS_NAMES = {
    'revenue', 'sales', 'profit', 'cost', 'price', 'amount', 'total',
    'income', 'expense', 'budget', 'payment', 'fee', 'discount', 'tax',
}
QUANTITY_NAMES = {
    'count', 'quantity', 'volume', 'weight', 'size', 'number', 'qty',
}
TIME_NAMES = {
    'date', 'time', 'year', 'month', 'week', 'day', 'hour', 'timestamp',
    'created', 'updated', 'modified',
}
CATEGORY_NAMES = {
    'category', 'type', 'status', 'region', 'city', 'country', 'state',
    'department', 'group', 'class', 'segment', 'tier', 'level', 'grade',
}
DEMOGRAPHIC_NAMES = {
    'age', 'gender', 'salary', 'score', 'rating', 'rank', 'experience',
}
ID_NAMES = {
    'id', 'uuid', 'key', 'index', 'pk', 'fk', 'code', 'identifier',
    'unnamed', '_id',
}

# Ensure all directories exist
for d in [UPLOAD_DIR, PARQUET_DIR, CACHE_DIR, LOG_DIR]:
    os.makedirs(d, exist_ok=True)
