# 📊 Ekam (CSV-to-Dashboard) End-to-End Architecture & Study Guide

This document is the master architectural and technical study guide for the Ekam platform. It covers the entire end-to-end lifecycle of a dataset, the role of every module in the codebase, the philosophical decisions behind the math engines, and how the frontend orchestrates data without heavy frameworks like React.

---

## 🏗️ 1. High-Level Architecture Flow

The platform is designed to be **Air-Gapped, Offline-First, and Secure**. It performs heavy automated analytics using strictly local processing.

```mermaid
graph TD
    User([User uploads CSV]) --> |POST /api/upload<br>or POST /api/v1/analyze| API
    
    subgraph FastAPI Backend Core
        API[app.py Request Handler + CORS]
        DB[(SQLite state.db)]
        Parquet[(Compressed Parquet Storage)]
        
        API --> Ingest[processing/ingest.py]
        Ingest --> Schema[processing/schema_infer.py]
        Schema --> StatsMaster[processing/dashboard_builder.py]
        StatsMaster --> DB
        Ingest --> Parquet
    end

    subgraph Mathematical Analytical Engines
        StatsMaster --> DQ[data_quality.py]
        StatsMaster --> DS[descriptive_stats.py]
        StatsMaster --> Corr[correlation.py]
        StatsMaster --> Insight[insights.py]
        API --> |On-Demand| ML[clustering.py / forecast.py]
    end

    subgraph Vanilla JS Frontend
        Dashboard[templates/dashboard.html] --> |fetch| JS[static/js/app.js]
        JS --> |Render Cards| DOM[HTML DOM Manipulation]
        JS --> |Render Canvas| ChartJS[Chart.js Library]
        DOM --> Output([Beautiful UI / PDF Report])
    end

    subgraph Parent App Integration
        ParentApp([Parent Application]) --> |POST /api/v1/analyze| API
        API --> |JSON dataset_id| ParentApp
        ParentApp --> |GET /api/v1/report/id| PDFExport[Playwright PDF Export]
        PDFExport --> |PDF file| ParentApp
    end

    DB --> |Pre-computed stats_json| API
    API --> |Returns JSON| Dashboard
```

---

## ⚙️ 2. Step-by-Step System Workflow
*How an uploaded CSV transforms into a premium dashboard.*

### A. Data Ingestion (`processing/ingest.py`)
1.  **File Upload:** A file arrives via `app.py`. `ingest.py` reads it in chunks to avoid blowing up system RAM.
2.  **Sanitization:** It mathematically strips whitespace from column headers, forces them to lowercase, and replaces spaces with underscores (e.g. `Product ID ` -> `product_id`). This saves the database from crashing on missing keys later.
3.  **Compression:** The raw `.csv` is converted to a highly optimized Apache `.parquet` file in the `/data/` folder. Parquet allows columnar reads (e.g., "Give me the average Age" takes 1 second instead of parsing the entire 1GB CSV string).
4.  **Database Registration (`storage/db.py`):** The system generates a UUID (`dataset_id`) and stores the metadata (filename, row count, parquet path) in `data/state.db` (SQLite).

### B. Schema Inference (`processing/schema_infer.py`)
*The platform must know "what" the data is before doing math.*
1.  **Type Detection:** Instead of trusting Pandas types (which often categorize text as `object`), the engine dynamically calculates column entropy and cardinality.
2.  **The Ruleset:**
    *   *Numeric:* Ints, Floats.
    *   *Boolean:* 2 unique values.
    *   *Datetime:* Uses `pd.to_datetime` coercion limits.
    *   *Categorical:* Strings with < 100 unique values (e.g. "Male", "Female", "Unknown").
    *   *High Cardinality Categorical:* Strings with > 100 unique values (e.g. "First Name", "UUID"). These are intentionally ignored during mathematical grouping to prevent crashes.

### C. The Core Math Engines (`processing/dashboard_builder.py`)
`dashboard_builder.py` is the orchestrator. It calls dedicated statistical modules immediately after ingestion so the dashboard loads instantly on the frontend.
1.  `data_quality.py`: Scores missing values ($NaNs$) and exact duplicate rows. Produces a 0-100% "Data Health Score".
2.  `descriptive_stats.py`: Calculates $\mu$ (Mean), Median, Standard Deviation ($\sigma$), and quantiles for Numrics. Finds `Modes` for texts.
3.  `correlation.py`: Runs a Pearson Correlation Matrix ($r$) on numeric columns. It ignores diagonal self-comparisons ($1.0$) and surfaces only mathematically significant relationships ($|r| > 0.4$) (e.g. "Age is strongly correlated with Salary").
4.  `insights.py`: Takes the raw stats and translates them into semantic English (e.g. "We found massive outliers in column X").

### D. Advanced / On-Demand Analytics (Phase 2 Additions)
These are mathematically heavy and run *only* when the user clicks specific tabs.
1.  `clustering.py` (K-Means & PCA): Replaces blanks with medians, One-Hot Encodes text (e.g., turning `Color_Red` into 1/0), and mathematically discovers hidden customer segments (Best K found via Silhouette Score). Uses Principal Component Analysis to reduce 50 columns into 2D axes for a 4-Quadrant Scatter Plot.
2.  `forecast.py` (Time-Series): Slices data by Datetime, aggregates by Day/Month, and runs Holt-Winters Exponential Smoothing to predict the next 15 temporal steps. It catches "flat line" failures and reverts to Safe Moving Averages.

---

## 🖥️ 3. The Frontend Pipeline (`static/js/app.js`)
*How the math becomes a glassmorphism dashboard.*

We do **not** use React or Vue. The frontend is a singular, masterfully organized `app.js` file relying on pure Javascript asynchronous ES6 modules.

### The Render Loop
1.  **State Loading:** The user loads `http://localhost:5000/dashboard/uuid`.
2.  `loadDashboardData()` fires an async `fetch('/api/dataset/uuid/stats')`.
3.  **UI Hydration:**
    *   Calls `renderTopStats()` to alter the DOM text using `document.getElementById()`.
    *   Calls `renderCharts()` which parses the Correlation Matrix and Descriptive Stats. It uses a predefined color palette (`chartColors`) and initiates `window.Chart(...)` (Chart.js library) to draw Bar charts, Pie charts, and Scatter plots.
4.  **Tab Switching System:** Uses `<div class="tabs">` with associated javascript that changes `display: none` to `display: block` depending on whether the user clicks "Overview", "Segments", or "Report".
5.  **PDF Report Builder (`loadReport`):** This function iterates across all previously fetched JSON endpoints and assembles them into a tight, printable CSS grid (`pdf-dash-row`). Features:
     *   KPI cards with auto-fit grid (`repeat(auto-fit, minmax(140px, 1fr))`) — first two are always Total Records and Total Columns, up to 12 total.
     *   Data Health Overview with spider/radar chart and quality breakdown bars.
     *   Column Overview table with type tags and key insights.
     *   Data Type Distribution pie chart and Data Completeness bars.
     *   Top Correlations divergent bar chart.
     *   Key Insights cards.
     *   Branded Ekam footer with record/column counts.
     *   Standard CSS `@media print` directives render on white A4 when `window.print()` is called.
6.  **Server-Side PDF Export:** The `/api/v1/report/{id}` endpoint uses Playwright headless Chromium to navigate to the dashboard, switch to the Dashboard tab, and export to PDF via `page.pdf()`.

---

## 🚧 4. Outliers, Edge Cases & Mathematical Redundancies
*Why specific code decisions were made to prevent total failure.*

1.  **Memory Protection via Subsampling:**
    *   *Where:* `clustering.py`, `dashboard_builder.py`
    *   *Why:* A 1,000,000 row CSV will crash the server if you try to render all 1M points in a browser Canvas Scatter Plot, or if you calculate pairwise distances for Silhouette Scoring.
    *   *Fix:* We apply `min(1000, len(rows))` for mathematical evaluation, and `min(500, len(rows))` for UI rendering. Mathematical density is conserved without destroying RAM.
2.  **NaN (Not A Number) Resilience:**
    *   *Where:* Everywhere in `processing/`.
    *   *Why:* `StandardScaler()` and Correlation Math instantly throw exceptions if a single empty string `""` or `NaN` exists in the Matrix.
    *   *Fix:* Instead of `df.dropna()` (which might delete 90% of the dataset if every row has just 1 missing value), we defensively use `SimpleImputer(strategy='median')` to bridge gaps.
3.  **Zero-Variance Math Explosions:**
    *   *Where:* `clustering.py`
    *   *Why:* If dividing to find Percentage Difference from the Global Average (`(c_mean - g_mean) / g_mean`), and `g_mean` is exactly `0`, Python throws a `ZeroDivisionError`.
    *   *Fix:* Guard clauses (`if g_mean != 0:`) protect metric formulations across the codebase.
4.  **Frontend Layout Expansion (`app.js` grid constraints):**
     *   *Why:* When building the PDF grid, KPI labels like "EDUCATION_LEVEL — 2 CATEGORIES" and type tags like "HIGH_CARDINALITY_CATEGORICAL" overflow their containers.
     *   *Fix:* KPI grid uses `auto-fit` with `minmax(140px, 1fr)`, labels use `word-wrap: break-word`, type tags have `max-width: 140px` with `text-overflow: ellipsis`, and the Column Overview table uses `table-layout: fixed` with `word-break: break-word`.

5.  **CORS for Parent Application Integration:**
     *   *Why:* When Ekam is deployed as a microservice alongside a parent application, cross-origin requests must be explicitly allowed.
     *   *Fix:* `CORSMiddleware` with `allow_origins=["*"]` and all methods/headers allowed. Two versioned endpoints (`/api/v1/analyze`, `/api/v1/report/{id}`) provide a clean integration contract.

---

## 🤖 5. Future LLM "Talk to Data" Pipeline Strategy
*How to add an AI Assistant without Hallucinations.*

**The Goal:** Embed a chat window where a user can ask *"Summarize the risks in Segment A."*

**The Optimal Architecture (Static Knowledge Injection):**
It is scientifically proven that giving an LLM a raw 50,000-row CSV causes catastrophic hallucinations because they cannot do deterministic math across massive token strings. The pipeline *must* be separated into:
1.  **Deterministic Engine Engine (Done!):** We continue using our highly guarded Pandas/Sklearn Python pipelines (`processing/`) to generate the `stats_json` payload. Python mathematics are 100% accurate.
2.  **Language Interpreter Layer (To Build):**
    *   We load an open-source reasoning model locally via Ollama (`Qwen2.5-7B-Instruct` or `Llama-3.1-8B-Instruct`).
    *   When the user asks a question, we intercept it, intercept the *current active dataset's `stats_json` payload*, and concatenate them into a hidden backend Prompt:
    > "You are an Elite Data Analyst. Use the following guaranteed-accurate statistical JSON to answer the human's query. DO NOT INVENT NUMBERS. Source JSON: {stats_json}. User Question: {question}"
3.  **The Result:** The LLM's vast language capability beautifully reads the existing JSON ("Segment A has high burnout"), correlates it with the user's intent, and outputs stunning, grammatically perfect executive intelligence—all completely grounded in the mathematical truth our Python engines established.
