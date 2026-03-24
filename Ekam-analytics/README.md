# Ekam — Air-Gapped Analytics Dashboard

> Upload **any dataset** (CSV, Excel, JSON, Parquet, ZIP) → Get instant **descriptive statistics**, **correlations**, **interactive charts**, **forecasting**, and **auto-generated insights** — all **100% offline**.

## 🔒 Air-Gapped by Design

- Zero internet dependencies at runtime
- All JS/CSS served from local static files
- All Python libraries pre-bundled via pip wheels
- No CDN calls, no external APIs, no telemetry

---

## 🚀 Quick Start

```bash
# 1. Create virtual environment
python -m venv venv
venv\Scripts\activate      # Windows
# source venv/bin/activate  # Linux/Mac

# 2. Install dependencies (pre-download wheels for air-gapped deployment)
pip install -r requirements.txt

# 3. Run the server
uvicorn app:app --host 0.0.0.0 --port 8000 --reload

# 4. Open in browser
# http://localhost:8000

# 5. (Optional) Install Ollama for AI-powered Q&A
#    Download from https://ollama.com — runs 100% locally
#    Then pull a model:
#    ollama pull phi3:mini
```

---

## 📁 Project Structure

```
C2D/
├── app.py                        # FastAPI entry point (20+ API routes + CORS)
├── config.py                     # All configuration, thresholds, constants
├── requirements.txt              # Offline-safe Python dependencies
│
├── processing/                   # Analytics Engine
│   ├── ingest.py                 # File parsing (CSV/Excel/JSON/Parquet/ZIP)
│   ├── schema_infer.py           # Column type inference + confidence scoring
│   ├── descriptive_stats.py      # Numeric/categorical/datetime statistics
│   ├── correlation.py            # Pearson, Spearman, Cramér's V, missingness
│   ├── aggregation.py            # Dynamic groupby with smart defaults
│   ├── chart_scorer.py           # Chart relevance scoring (0-100)
│   ├── data_quality.py           # Data health score (0-100, grade A-F)
│   ├── data_cleaner.py           # Auto-cleaning for chart-ready data
│   ├── insights.py               # Rule-based textual insights
│   ├── intel_brief.py            # Executive intelligence brief generator
│   ├── dashboard_builder.py      # Dashboard orchestrator (KPI scoring, summary)
│   ├── forecast.py               # Time-series detection + multi-model forecasting
│   ├── anomaly_detector.py       # Statistical anomaly detection
│   ├── key_drivers.py            # Key driver analysis
│   └── analyst_llm.py            # AI Q&A engine (guardrails + Ollama + template fallback)
│
├── storage/
│   └── db.py                     # SQLite metadata + CRUD operations
│
├── static/                       # Frontend assets (ALL LOCAL)
│   ├── js/
│   │   ├── chart.min.js          # Chart.js v4 (bundled, local)
│   │   ├── app.js                # Dashboard controller (8 tabs + PDF report)
│   │   ├── charts.js             # Chart.js wrapper (bar/line/scatter/pie/forecast)
│   │   ├── upload.js             # Drag-and-drop file upload
│   │   └── utils.js              # Shared utilities
│   └── css/
│       └── style.css             # Premium dark theme + responsive PDF print styles
│
├── templates/                    # Jinja2 HTML templates
│   ├── base.html                 # Base layout (Ekam branded)
│   ├── index.html                # Upload + landing page (5 most recent datasets)
│   └── dashboard.html            # Multi-tab analytics dashboard
│
├── tests/                        # Test suite
│   ├── fixtures/                 # Test datasets (9 edge-case CSVs)
│   ├── scripts/                  # Manual test scripts
│   └── test_api_regression.py    # Automated API regression tests (pytest)
│
├── data/                         # Runtime data
│   ├── uploads/                  # Raw uploaded files
│   ├── parquet/                  # Processed parquet files
│   └── cache/                    # Aggregation cache
│
└── logs/                         # Rotating log files
```

---

## 📊 Features

### Ingestion Engine
- **Smart CSV parsing**: tries 4 delimiters × 5 encodings automatically
- **Header detection**: auto-detects missing headers, renames duplicates
- **Multi-format**: CSV, TSV, XLS, XLSX, JSON, Parquet, ZIP archives
- **Security**: rejects executables in archives, path traversal protection

### Schema Intelligence
- **Auto type inference**: numeric, categorical, boolean, datetime, ID, email, URL
- **Confidence scoring**: 0–100% confidence per column
- **Role classification**: FEATURE, ID, CONSTANT, NEAR_CONSTANT, FREE_TEXT, EXCLUDE
- **Special detection**: zip codes, phone numbers, currency strings, percentages

### Descriptive Statistics
- **Numeric**: mean, median, std, variance, skewness, kurtosis, IQR, outliers, percentiles
- **Categorical**: entropy, dominance ratio, rare categories, top-K frequencies
- **Datetime**: span, gaps, frequency, monotonicity
- **Boolean**: true/false ratio

### Correlations
- **Pearson** and **Spearman** correlation matrices
- **Cramér's V** for categorical associations (bias-corrected)
- **Top correlated pairs** ranked by strength
- **Missingness pattern** analysis

### Chart Relevance Scoring
- **6-factor scoring formula** (0–100) for every possible chart
- **Type compatibility** + **Statistical interest** + **Cardinality feasibility** + **Data quality** − **Role penalty** + **Name bonus**
- **Tiered output**: Showcase (75+) → Recommended (50+) → Available (30+) → Hidden → Suppressed

### Dynamic Aggregation
- Groupby with **count / sum / mean / median / min / max / std / nunique**
- **Auto-resample** datetime X (daily → weekly → monthly → quarterly)
- **Auto top-K** for high cardinality with "Others" bucket
- **Auto-bin** numeric X axes

### Forecasting
- **Auto time-series detection** (datetime + monotonicity + min data points)
- **Multi-model comparison**: Naive, Moving Average, ARIMA, RandomForest
- **Noise & seasonality detection**
- **Confidence intervals**
- **Model metrics**: MAE, RMSE, MAPE

### Data Quality Score
- **0–100 score** with letter grade (A–F)
- **6 components**: missing data, duplicates, type consistency, outliers, cardinality, date continuity
- **Actionable recommendations**

### Auto Insights
- Rule-based textual findings (skewness, outliers, dominance, correlations, missingness)
- Sorted by severity (warnings first)

### PDF Export
- **In-browser**: Client-side printable dashboard via `window.print()` with `@media print` styles
- **API-driven**: Server-side PDF generation via Playwright headless Chromium
- **Branded output**: Ekam header, KPI cards, Data Health spider chart, Column Overview, charts, footer
- **Anomaly section**: Top 5 anomalies with severity-colored cards and plain-language explanations
- **Trend section**: Data trends with directional arrows and percentage change

### AI Analyst (Ask AI Tab + Floating Chat)
- **Dual-Mode Architecture**:
  - **Mode 1 (Metadata Narrator)**: Uses pre-computed analysis (stats, anomalies, correlations, intel brief) → LLM narrates in human language. For summaries, quality, anomalies, correlations, trend questions.
  - **Mode 2 (Data Engine + Presenter)**: For NLP-style filter/compare/compute questions. 3-layer engine:
    - **Layer 1**: Direct metadata lookup — zero LLM, zero latency, 100% accuracy
    - **Layer 2**: Pandas code generation via Mistral — anti-hallucination column fuzzy matcher + retry-on-failure
    - **Layer 3**: LLM-only fallback with full context
- **100% offline** — uses Ollama with Mistral 7B for local LLM inference
- **Strict guardrails** — blocks off-topic questions (politics, recipes, general knowledge)
- **Intent classification** — keyword-scored routing to correct analysis mode
- **Anti-hallucination** — LLM never does math; all numbers from Pandas or pre-computed analysis
- **Source badges** — 🔢 Computed | 🧠 AI Analysis | 📋 Template | 🛡️ Guardrail
- **Template fallback** — works without Ollama via pre-computed pattern-matching
- **Two interfaces**: Full-page "🧠 Ask AI" tab + floating 💬 chat panel

---

## 🔌 API Routes

### Internal APIs

| Route | Method | Description |
|---|---|---|
| `/` | GET | Upload page |
| `/dashboard/<id>` | GET | Analytics dashboard |
| `/api/upload` | POST | Upload & process file |
| `/api/datasets` | GET | List all datasets |
| `/api/dataset/<id>` | DELETE | Delete a dataset |
| `/api/dataset/<id>/overview` | GET | Dataset overview |
| `/api/dataset/<id>/stats` | GET | Descriptive statistics |
| `/api/dataset/<id>/correlations` | GET | Correlation matrices |
| `/api/dataset/<id>/quality` | GET | Data quality score |
| `/api/dataset/<id>/insights` | GET | Auto-generated insights |
| `/api/dataset/<id>/charts` | GET | Chart relevance scores |
| `/api/dataset/<id>/columns` | GET | Column list with types |
| `/api/dataset/<id>/sample` | GET | First 5 rows preview |
| `/api/dataset/<id>/aggregate` | POST | Dynamic aggregation |
| `/api/dataset/<id>/forecast` | POST | Run forecasting |
| `/api/dataset/<id>/ts_info` | GET | Time-series detection |
| `/api/dataset/<id>/dashboard` | GET | Dashboard builder data |
| `/api/dataset/<id>/intel_brief` | GET | Intelligence brief (anomalies, trends, drivers) |
| `/api/dataset/<id>/ask` | POST | AI Q&A (body: `{question, conversation_history?}`) |
| `/api/dataset/<id>/ask/status` | GET | LLM availability check |
| `/api/dataset/<id>/ask/warmup` | GET | Pre-load Mistral into VRAM |
| `/api/dataset/<id>/trend-analysis` | POST | Trend analysis |
| `/api/dataset/<id>/clean-compare` | POST | Clean vs raw data comparison |
| `/api/dataset/<id>/export-pdf` | GET | Export PDF (Playwright) |

### Parent Application Integration APIs (v1)

| Route | Method | Description |
|---|---|---|
| `/api/v1/analyze` | POST | Upload file + full analysis → returns `dataset_id` |
| `/api/v1/report/<id>` | GET | Download PDF analytics report |

#### Integration Flow

```bash
# 1. Upload and analyze
curl -X POST http://localhost:5000/api/v1/analyze \
  -F "file=@data.csv"
# Returns: { dataset_id, quality_grade, dashboard_url, report_url }

# 2. Download the PDF report
curl -o report.pdf http://localhost:5000/api/v1/report/{dataset_id}
```

**CORS** is enabled — the parent application can call these endpoints from any origin.

---

## 🛡️ Edge Cases Handled

- Unknown delimiters, encodings, and date formats
- No-header CSVs, duplicate columns, empty files
- Password-protected Excel (detected and rejected gracefully)
- Mixed types in columns (coerced with confidence tracking)
- Zip codes, phone numbers looking numeric (detected as categorical)
- High-cardinality columns (auto top-K, auto-binning)
- All-null columns (auto-dropped)
- Extreme outliers, skewed distributions, zero-inflated data
- Illogical chart combos (ID×ID, constant columns) suppressed via scoring
- KPI box overflow with long labels (auto-wrapped CSS grid)
- Column Overview table overflow (fixed layout + word-break)

---

## ⚙️ Technology Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI + Uvicorn |
| Analytics | Pandas, NumPy, SciPy |
| Forecasting | Statsmodels (ARIMA), Scikit-learn (RandomForest) |
| PDF Export | Playwright (headless Chromium) |
| Storage | SQLite + Parquet (PyArrow) |
| Frontend | Vanilla JS + Chart.js v4 (local) |
| AI Q&A | Ollama (Mistral 7B) + 3-layer Data Engine + template fallback |
| Styling | Custom CSS (dark theme, no framework) |
| Templates | Jinja2 |
| Cross-Origin | FastAPI CORSMiddleware |
| Testing | pytest + requests |

**All offline. All local. All bundled.**

---

## 🤖 AI Analyst Setup (Optional)

The AI Analyst works in **template mode** by default (no extra setup needed). For enhanced LLM-powered responses:

```bash
# 1. Install Ollama (one-time, requires internet)
#    Download from https://ollama.com or:
#    Windows: winget install Ollama.Ollama
#    Linux:   curl -fsSL https://ollama.com/install.sh | sh

# 2. Pull Mistral 7B (recommended model)
ollama pull mistral

# 3. Restart Ekam — it auto-detects the running Ollama server
```

### Air-Gapped LLM Deployment

For fully air-gapped systems:
1. Download the Ollama binary on an internet-connected machine
2. Run `ollama pull mistral` to download the model (~4.1 GB)
3. Copy the Ollama binary + `~/.ollama/models/` folder to the air-gapped machine
4. Run `ollama serve` on the air-gapped machine
5. Ekam will auto-detect Mistral and switch to LLM mode

### AI Question Types Supported

| Category | Example | Engine |
|---|---|---|
| Dataset summary | "Summarize the dataset" | Mode 1 (Narrator) |
| Anomalies | "What are the main anomalies?" | Mode 1 (Narrator) |
| Correlations | "Which columns are correlated?" | Mode 1 (Narrator) |
| Quality | "What does quality score mean?" | Mode 1 (Narrator) |
| Simple stats | "What is the average of column X?" | Layer 1 (Direct Lookup) |
| Category listing | "What are the unique values in column X?" | Layer 1 (Direct Lookup) |
| Filtered aggregation | "Average productivity where sleep > 7?" | Layer 2 (Pandas) |
| Group comparison | "Which day has highest average productivity?" | Layer 2 (Pandas) |
| Multi-condition filter | "Students with study > 5 AND stress < 5?" | Layer 2 (Pandas) |
| Contradiction detection | "Students with low sleep, low study, high productivity?" | Layer 2 (Pandas) |

### Guardrails

The AI Analyst strictly only answers dataset-related questions:
- ✅ "What are the anomalies?" / "Summarize trends" / "What is an outlier?"
- ❌ "Who is the prime minister?" / "Write a poem" / "How to make a bomb"


