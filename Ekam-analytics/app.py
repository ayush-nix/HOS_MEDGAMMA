"""
Prototype — Air-Gapped Analytics Dashboard
FastAPI Application Entry Point with all API routes.
"""
import os
import json
import asyncio
import logging
import time
import base64
from logging.handlers import RotatingFileHandler
import httpx

import pandas as pd
from fastapi import FastAPI, UploadFile, File, HTTPException, Request, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional

from config import BASE_DIR, LOG_DIR, PARQUET_DIR, UPLOAD_DIR
from storage.db import save_dataset, get_dataset, list_datasets, update_dataset, delete_dataset
from processing.ingest import process_upload
from processing.schema_infer import infer_schema
from processing.descriptive_stats import compute_descriptive_stats
from processing.correlation import compute_correlations
from processing.aggregation import aggregate
from processing.data_quality import compute_quality_score
from processing.anomaly_detector import detect_anomalies
from processing.key_drivers import analyze_key_drivers
from processing.intel_brief import generate_intel_brief
from processing.insights import generate_insights
from processing.chart_scorer import score_all_charts
from processing.forecast import detect_time_series, run_forecast, run_trend_analysis
from processing.data_cleaner import clean_for_charting, get_cleaning_summary
from processing.dashboard_builder import build_dashboard
from processing.analyst_llm import ask_analyst_unified, get_llm_status, warmup_model

# ── Logging Setup ──────────────────────────────────────────────
log_file = os.path.join(LOG_DIR, 'c2d.log')
handler = RotatingFileHandler(log_file, maxBytes=5_000_000, backupCount=3)
handler.setFormatter(logging.Formatter(
    '%(asctime)s %(name)s %(levelname)s %(message)s'
))
logging.basicConfig(level=logging.INFO, handlers=[handler])
logger = logging.getLogger('c2d')

# ── FastAPI App ────────────────────────────────────────────────
app = FastAPI(
    title="Ekam Analytics Dashboard",
    description="Air-gapped, offline analytics platform for any dataset",
    version="2.0.0",
)

# ── CORS (allows parent application to call Ekam APIs) ────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files & templates
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))

# ── Centralized Logging Helpers ────────────────────────────────
LOGGER_URL = os.getenv("LOGGER_URL", "http://logger:9000/log")
_logger_client = None


def _get_logger_client():
    global _logger_client
    if _logger_client is None:
        _logger_client = httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0))
    return _logger_client


def _extract_user_id(request: Request) -> str:
    # Check X-User-Id header first (set by internal services like Celery)
    header_uid = request.headers.get("x-user-id")
    if header_uid:
        return str(header_uid)
    token = request.cookies.get("access_token")
    if not token:
        return "anonymous"
    try:
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
        return str(payload.get("sub", "anonymous"))
    except Exception:
        return "anonymous"


async def _log_request(
    user_id: str,
    service_name: str,
    request_data: str,
    response_data: str,
    execution_time: float | None = None,
):
    try:
        await _get_logger_client().post(LOGGER_URL, json={
            "user_id": str(user_id),
            "service_name": service_name,
            "request": request_data,
            "response": response_data,
            "execution_time": execution_time,
        })
    except Exception:
        pass


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled app error: {str(exc)}")
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": "Internal Server Error", "detail": str(exc)}
        )
    return templates.TemplateResponse("index.html", {
        "request": request,
        "datasets": list_datasets(),
        "error_message": "An unexpected error occurred. Please try again."
    }, status_code=500)

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=exc.status_code,
            content={"success": False, "error": exc.detail, "detail": exc.detail}
        )
    return templates.TemplateResponse("index.html", {
        "request": request,
        "datasets": list_datasets(),
        "error_message": exc.detail
    }, status_code=exc.status_code)


# ── Pydantic Models ────────────────────────────────────────────
class AggregateRequest(BaseModel):
    x_col: str
    y_col: Optional[str] = None
    agg_func: str = "count"
    top_k: int = 20
    sort_order: str = "desc"


class ForecastRequest(BaseModel):
    datetime_col: str
    value_col: str
    periods: Optional[int] = None
    frequency: str = 'auto'


# ═══════════════════════════════════════════════════════════════
# PAGE ROUTES
# ═══════════════════════════════════════════════════════════════

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Redirect to dashboard if datasets exist, else show upload page."""
    from fastapi.responses import RedirectResponse
    datasets = list_datasets()
    if datasets:
        return RedirectResponse(url=f"/dashboard/{datasets[0]['id']}", status_code=302)
    return templates.TemplateResponse("index.html", {
        "request": request,
        "datasets": datasets,
    })


@app.get("/dashboard/{dataset_id}", response_class=HTMLResponse)
async def dashboard(request: Request, dataset_id: str):
    """Main analytics dashboard."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "dataset": ds,
    })


# ═══════════════════════════════════════════════════════════════
# API ROUTES
# ═══════════════════════════════════════════════════════════════

@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...), request: Request = None, background_tasks: BackgroundTasks = None):
    """Upload and process a file."""
    request_start_time = time.perf_counter()
    try:
        # Save uploaded file to disk (FastAPI UploadFile → disk)
        import uuid as _uuid
        temp_id = _uuid.uuid4().hex[:8]
        saved_path = os.path.join(UPLOAD_DIR, f"{temp_id}_{file.filename}")
        contents = await file.read()
        with open(saved_path, "wb") as f:
            f.write(contents)

        file_id, parquet_path, df, warnings = process_upload(saved_path, file.filename)

        # Schema inference
        schema = infer_schema(df)

        # Descriptive stats
        stats = compute_descriptive_stats(df, schema)

        # Correlations
        corr = compute_correlations(df, schema)

        # Data quality
        quality = compute_quality_score(df, schema)

        # Insights
        insights = generate_insights(stats, corr, schema, quality)

        # Chart scoring
        chart_scores = score_all_charts(df, schema, stats, corr)

        # Time series detection
        ts_info = detect_time_series(df, schema)

        row_count = len(df)
        col_count = len(df.columns)

        # Save to DB
        save_dataset(
            dataset_id=file_id,
            filename=file.filename,
            original_name=file.filename,
            rows=row_count,
            cols=col_count,
            memory_bytes=int(df.memory_usage(deep=True).sum()),
            parquet_path=parquet_path,
            schema_info=schema,
            stats_info={
                'descriptive': stats,
                'correlations': corr,
                'quality': quality,
                'insights': insights,
                'chart_scores': {
                    'showcase': chart_scores.get('showcase', []),
                    'recommended': chart_scores.get('recommended', []),
                    'available': chart_scores.get('available', []),
                    'total_possible': chart_scores.get('total_possible', 0),
                    'showcase_count': chart_scores.get('showcase_count', 0),
                },
                'ts_info': ts_info,
            },
            status='ready',
        )

        # Log the upload
        if request and background_tasks:
            user_id = _extract_user_id(request)
            prompt_text = (
                f"**Analytics Upload**\n"
                f"**Filename:** {file.filename}\n"
                f"**Rows:** {row_count:,}\n"
                f"**Columns:** {col_count}"
            )
            grade = quality.get('grade', 'N/A') if isinstance(quality, dict) else 'N/A'
            answer_text = (
                f"**Analysis Complete**\n"
                f"**Dataset ID:** {file_id}\n"
                f"**Quality Grade:** {grade}"
            )
            background_tasks.add_task(
                _log_request,
                user_id,
                "ekam_analytics_upload",
                prompt_text,
                answer_text,
                time.perf_counter() - request_start_time,
            )

        return JSONResponse({
            'success': True,
            'file_id': file_id,
            'rows': row_count,
            'cols': col_count,
            'warnings': warnings,
        })

    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.exception("Upload failed")
        raise HTTPException(500, f"Processing failed: {str(e)}")


@app.get("/api/datasets")
async def api_list_datasets():
    """List all uploaded datasets."""
    return list_datasets()


@app.get("/api/dataset/{dataset_id}/overview")
async def api_overview(dataset_id: str):
    """Dataset overview: rows, cols, types, memory."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    schema = ds.get('schema_json', {})
    return {
        'overview': schema.get('overview', {}),
        'columns': schema.get('columns', {}),
        'separated': schema.get('separated', {}),
    }


@app.get("/api/dataset/{dataset_id}/stats")
async def api_stats(dataset_id: str):
    """Full descriptive statistics."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    stats_json = ds.get('stats_json', {})
    return stats_json.get('descriptive', {})


@app.get("/api/dataset/{dataset_id}/correlations")
async def api_correlations(dataset_id: str):
    """Correlation matrices."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    stats_json = ds.get('stats_json', {})
    return stats_json.get('correlations', {})


@app.get("/api/dataset/{dataset_id}/quality")
async def api_quality(dataset_id: str):
    """Data quality score."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    stats_json = ds.get('stats_json', {})
    return stats_json.get('quality', {})


@app.get("/api/dataset/{dataset_id}/insights")
async def api_insights(dataset_id: str):
    """Generated insights."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    stats_json = ds.get('stats_json', {})
    return stats_json.get('insights', [])


def _json_safe(obj):
    """Recursively convert numpy types to native Python for JSON serialization."""
    import numpy as np
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj) if not np.isnan(obj) else None
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return obj


@app.get("/api/dataset/{dataset_id}/intel-brief")
async def api_intel_brief(dataset_id: str):
    """Intelligence Brief — anomaly detection, key drivers, subgroup comparison."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    stats_json = ds.get('stats_json', {})

    # Return cached version if already computed
    if 'intel_brief' in stats_json:
        return stats_json['intel_brief']

    parquet_path = ds.get('parquet_path', '')
    if not os.path.exists(parquet_path):
        raise HTTPException(404, "Data file not found")

    df = pd.read_parquet(parquet_path)
    schema = ds.get('schema_json', {})
    descriptive = stats_json.get('descriptive', {})
    correlations = stats_json.get('correlations', {})
    quality = stats_json.get('quality', {})

    try:
        # Run anomaly detection
        anomalies = detect_anomalies(df, schema)

        # Run key driver analysis
        drivers = analyze_key_drivers(df, schema, descriptive)

        # Generate full intelligence brief
        brief = generate_intel_brief(
            df, schema, descriptive, correlations,
            quality, anomalies, drivers
        )

        # Include raw anomaly and driver data — sanitize numpy types for JSON
        payload = _json_safe({
            'brief': brief,
            'anomalies': anomalies,
            'drivers': drivers,
        })

        # Cache in database
        stats_json['intel_brief'] = payload
        update_dataset(dataset_id, stats_json=stats_json)

        return payload
    except Exception as e:
        logger.exception("Intel brief generation failed")
        return {
            'brief': {
                'bluf': f'Intelligence brief generation failed: {str(e)}',
                'key_metrics': [],
                'anomaly_summary': {},
                'subgroup_comparison': {'available': False},
                'trend_summary': {'available': False},
                'data_readiness': {'readiness_pct': 0, 'status': 'error', 'verdict': 'Error', 'checks': []},
            },
            'anomalies': {'summary': {'total_flags': 0, 'severity': 'clean'}, 'numeric_anomalies': [], 'categorical_anomalies': [], 'row_flags': []},
            'drivers': {'targets': [], 'warnings': [str(e)]},
        }


class AskRequest(BaseModel):
    question: str
    conversation_history: Optional[list] = None


def _build_analysis_data(ds: dict) -> dict:
    """Build the analysis_data dict from a stored dataset record."""
    stats_json = ds.get('stats_json', {})
    analysis_data = {
        'overview': {
            'overview': ds.get('schema_json', {}).get('overview', {}),
            'columns': ds.get('schema_json', {}).get('columns', {}),
            'separated': ds.get('schema_json', {}).get('separated', {}),
        },
        'stats': stats_json.get('descriptive', {}),
        'quality': stats_json.get('quality', {}),
        'correlations': stats_json.get('correlations', {}),
        'intel_brief': stats_json.get('intel_brief', {}).get('brief', {}),
        'anomalies': stats_json.get('anomalies', {}),
        'trends': stats_json.get('trends', {}),
        'chart_scores': stats_json.get('chart_scores', {}),
    }
    # Add sample rows — critical for member/category questions and Data Engine evaluation
    try:
        pq_path = ds.get('parquet_path', '')
        analysis_data['parquet_path'] = pq_path  # Propagated to LLM for Data Engine pandas-evals
        if pq_path and os.path.exists(pq_path):
            df_sample = pd.read_parquet(pq_path).head(10)
            analysis_data['sample_rows'] = df_sample.astype(str).to_dict(orient='records')
    except Exception:
        pass
    return analysis_data


@app.post("/api/dataset/{dataset_id}/ask")
async def api_ask(dataset_id: str, req: AskRequest, request: Request = None, background_tasks: BackgroundTasks = None):
    """Non-blocking dual-answer Q&A. Crash-proof: any LLM failure returns graceful error."""
    request_start_time = time.perf_counter()
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    analysis_data = _build_analysis_data(ds)

    try:
        # Run synchronous LLM call in executor so it doesn't block the event loop.
        # asyncio.wait_for ensures the whole call is bounded — won't hang forever.
        loop = asyncio.get_event_loop()
        result = await asyncio.wait_for(
            loop.run_in_executor(
                None,
                lambda: ask_analyst_unified(
                    question=req.question,
                    analysis_data=analysis_data,
                    conversation_history=req.conversation_history,
                )
            ),
            timeout=600.0  # 10-minute hard cap — allows Mistral inference on CPU
        )
        # Log the question and answer
        if request and background_tasks:
            user_id = _extract_user_id(request)
            dataset_name = ds.get("original_name", ds.get("filename", dataset_id))
            prompt_text = (
                f"**Analytics Question**\n"
                f"**Dataset:** {dataset_name}\n"
                f"**Question:** {req.question}"
            )
            answer_str = ""
            if isinstance(result, dict):
                answer_str = str(result.get("answer", ""))[:1000]
            else:
                answer_str = str(result)[:1000]
            answer_text = f"**AI Answer**\n{answer_str}"
            background_tasks.add_task(
                _log_request,
                user_id,
                "ekam_analytics_ask",
                prompt_text,
                answer_text,
                time.perf_counter() - request_start_time,
            )

        return _json_safe(result)

    except asyncio.TimeoutError:
        # LLM took too long — return graceful timeout message, never crash
        fallback = {
            'answer': '⏱️ The AI took too long to respond. This usually means the model is busy or loading. Please try again in a moment.',
            'intent': 'general',
            'in_scope': True,
            'source': 'timeout_fallback'
        }
        return _json_safe(fallback)

    except Exception as exc:
        # Any other error (OOM, thread crash, etc.) — log it, return graceful message
        import logging
        logging.getLogger('ekam.app').error(f'LLM endpoint error: {exc}', exc_info=True)
        fallback = {
            'answer': '⚠️ The AI encountered an error. Other dashboard features are unaffected. Please try again or check the Ollama service.',
            'intent': 'general',
            'in_scope': True,
            'source': 'error_fallback'
        }
        return _json_safe(fallback)



@app.get("/api/dataset/{dataset_id}/ask/status")
async def api_ask_status(dataset_id: str):
    """Check LLM availability."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    return get_llm_status()


@app.get("/api/dataset/{dataset_id}/ask/warmup")
async def api_ask_warmup(dataset_id: str):
    """
    Pre-load the LLM model into VRAM.
    Call this when the user first opens the AI tab (lazy loading).
    Returns {status: 'ready'|'loading'|'unavailable', model: str|null}
    """
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    return warmup_model()


@app.get("/api/dataset/{dataset_id}/charts")
async def api_chart_scores(dataset_id: str):
    """Chart relevance scores."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    stats_json = ds.get('stats_json', {})
    return stats_json.get('chart_scores', {})


@app.get("/api/dataset/{dataset_id}/columns")
async def api_columns(dataset_id: str):
    """Column list with types and roles."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    schema = ds.get('schema_json', {})
    return schema.get('columns', {})


@app.delete("/api/dataset/{dataset_id}")
async def api_delete_dataset(dataset_id: str):
    """Delete a dataset and its associated files."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    # Remove parquet file
    parquet_path = ds.get('parquet_path', '')
    if parquet_path and os.path.exists(parquet_path):
        os.remove(parquet_path)
    # Remove DB record
    delete_dataset(dataset_id)
    return {"status": "deleted"}


@app.get("/api/dataset/{dataset_id}/sample")
async def api_sample(dataset_id: str, n: int = 5):
    """First N rows of the dataset."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    parquet_path = ds.get('parquet_path', '')
    if not os.path.exists(parquet_path):
        raise HTTPException(404, "Data file not found")

    df = pd.read_parquet(parquet_path)
    sample = df.head(min(n, 100))
    return {
        'columns': sample.columns.tolist(),
        'data': sample.fillna('').astype(str).values.tolist(),
        'total_rows': len(df),
    }


@app.post("/api/dataset/{dataset_id}/aggregate")
async def api_aggregate(dataset_id: str, req: AggregateRequest):
    """Dynamic aggregation."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    parquet_path = ds.get('parquet_path', '')
    if not os.path.exists(parquet_path):
        raise HTTPException(404, "Data file not found")

    df = pd.read_parquet(parquet_path)
    schema = ds.get('schema_json', {})

    try:
        result = aggregate(
            df, req.x_col, req.y_col, req.agg_func,
            req.top_k, req.sort_order, schema
        )
        return result
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/dataset/{dataset_id}/forecast")
async def api_forecast(dataset_id: str, req: ForecastRequest):
    """Run forecasting."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    parquet_path = ds.get('parquet_path', '')
    if not os.path.exists(parquet_path):
        raise HTTPException(404, "Data file not found")

    df = pd.read_parquet(parquet_path)
    try:
        result = run_forecast(df, req.datetime_col, req.value_col, req.periods, req.frequency)
        return result
    except Exception as e:
        logger.exception("Forecast failed")
        raise HTTPException(500, f"Forecasting failed: {str(e)}")


class TrendRequest(BaseModel):
    datetime_col: str
    value_col: str


@app.post("/api/dataset/{dataset_id}/trend-analysis")
async def api_trend_analysis(dataset_id: str, req: TrendRequest):
    """Run comprehensive trend analysis."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    parquet_path = ds.get('parquet_path', '')
    if not os.path.exists(parquet_path):
        raise HTTPException(404, "Data file not found")

    df = pd.read_parquet(parquet_path)
    try:
        result = run_trend_analysis(df, req.datetime_col, req.value_col)
        return _json_safe(result)
    except Exception as e:
        logger.exception("Trend analysis failed")
        raise HTTPException(500, f"Trend analysis failed: {str(e)}")


@app.get("/api/dataset/{dataset_id}/ts_info")
async def api_ts_info(dataset_id: str):
    """Time-series detection info."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    stats_json = ds.get('stats_json', {})
    return stats_json.get('ts_info', {})


@app.get("/api/dataset/{dataset_id}/export-pdf")
async def api_export_pdf(dataset_id: str, request: Request, background_tasks: BackgroundTasks):
    """Export the dashboard as a PDF using Playwright."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
        
    try:
        from playwright.async_api import async_playwright
        import tempfile
        import os
        
        base_url = str(request.base_url).rstrip('/')
        url = f"{base_url}/dashboard/{dataset_id}"
        
        pdf_path = os.path.join(tempfile.gettempdir(), f"c2d_report_{dataset_id}_{os.urandom(4).hex()}.pdf")
        
        # We need to run playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            
            # Navigate to the dashboard and wait for network to be idle
            await page.goto(url, wait_until="networkidle")
            
            # The dashboard has an animation and JS loading phase, we trigger the PDF report tab logic internally
            # or just print the main view. Actually, the dashboard JS might build a specific printable view 
            # if we switch to the dashboard tab. Let's execute JS to switch to the dashboard tab.
            await page.evaluate('''() => {
                const btn = document.querySelector('[data-tab="dashboard"]');
                if (btn) btn.click();
            }''')
            
            # Wait for any Chart JS animations (usually 500-1000ms) and the PDF tab to finish rendering
            await page.wait_for_timeout(3000)
            
            await page.pdf(
                path=pdf_path,
                format="A4",
                print_background=True,
                margin={"top": "10mm", "right": "10mm", "bottom": "10mm", "left": "10mm"}
            )
            await browser.close()
            
        # Clean up the file after sending
        background_tasks.add_task(os.remove, pdf_path)
        
        org_name = ds.get('original_name', 'dataset').replace('.csv', '')
        return FileResponse(
            path=pdf_path,
            filename=f"{org_name}_Analytics_Report.pdf",
            media_type="application/pdf"
        )
    except Exception as e:
        logger.exception("PDF Export failed")
        raise HTTPException(500, f"PDF Export failed: {str(e)}")


@app.get("/api/dataset/{dataset_id}/dashboard")
async def api_dashboard(dataset_id: str):
    """Dynamic adaptive dashboard content."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    stats_json = ds.get('stats_json', {})
    schema = ds.get('schema_json', {})

    try:
        dashboard = build_dashboard(
            stats=stats_json.get('descriptive', {}),
            correlations=stats_json.get('correlations', {}),
            quality=stats_json.get('quality', {}),
            chart_scores=stats_json.get('chart_scores', {}),
            insights=stats_json.get('insights', []),
            schema=schema,
        )
        return dashboard
    except Exception as e:
        logger.exception("Dashboard build failed")
        return {'items': [], 'layout_type': 'balanced', 'summary_text': 'Dashboard generation failed.'}


@app.post("/api/dataset/{dataset_id}/clean-compare")
async def api_clean_compare(dataset_id: str, req: AggregateRequest):
    """Return aggregation for both raw and cleaned data."""
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    parquet_path = ds.get('parquet_path', '')
    if not os.path.exists(parquet_path):
        raise HTTPException(404, "Data file not found")

    df = pd.read_parquet(parquet_path)
    schema = ds.get('schema_json', {})

    try:
        # Raw aggregation
        raw_result = aggregate(
            df, req.x_col, req.y_col, req.agg_func,
            req.top_k, req.sort_order, schema
        )

        # Cleaned aggregation
        cleaned_df, report = clean_for_charting(df, schema)
        clean_result = aggregate(
            cleaned_df, req.x_col, req.y_col, req.agg_func,
            req.top_k, req.sort_order, schema
        )

        return {
            'raw': raw_result,
            'cleaned': clean_result,
            'cleaning_report': report,
            'cleaning_summary': get_cleaning_summary(report),
        }
    except ValueError as e:
        raise HTTPException(400, str(e))


# ═══════════════════════════════════════════════════════════════
# PARENT APP INTEGRATION APIs  (v1)
# ═══════════════════════════════════════════════════════════════

@app.post("/api/v1/analyze")
async def v1_analyze(file: UploadFile = File(...), request: Request = None, background_tasks: BackgroundTasks = None):
    """
    Upload and fully analyze a dataset — integration endpoint for the parent application.
    Returns dataset_id which can be used to download the PDF report.
    """
    request_start_time = time.perf_counter()
    try:
        import uuid as _uuid
        temp_id = _uuid.uuid4().hex[:8]
        saved_path = os.path.join(UPLOAD_DIR, f"{temp_id}_{file.filename}")
        contents = await file.read()
        with open(saved_path, "wb") as f:
            f.write(contents)

        file_id, parquet_path, df, warnings = process_upload(saved_path, file.filename)

        # Full pipeline: schema → stats → correlations → quality → insights → charts → ts
        schema = infer_schema(df)
        stats = compute_descriptive_stats(df, schema)
        corr = compute_correlations(df, schema)
        quality = compute_quality_score(df, schema)
        insights = generate_insights(stats, corr, schema, quality)
        chart_scores = score_all_charts(df, schema, stats, corr)
        ts_info = detect_time_series(df, schema)

        row_count = len(df)
        col_count = len(df.columns)
        grade = quality.get('grade', 'N/A')

        save_dataset(
            dataset_id=file_id,
            filename=file.filename,
            original_name=file.filename,
            rows=row_count,
            cols=col_count,
            memory_bytes=int(df.memory_usage(deep=True).sum()),
            parquet_path=parquet_path,
            schema_info=schema,
            stats_info={
                'descriptive': stats,
                'correlations': corr,
                'quality': quality,
                'insights': insights,
                'chart_scores': {
                    'showcase': chart_scores.get('showcase', []),
                    'recommended': chart_scores.get('recommended', []),
                    'available': chart_scores.get('available', []),
                    'total_possible': chart_scores.get('total_possible', 0),
                    'showcase_count': chart_scores.get('showcase_count', 0),
                },
                'ts_info': ts_info,
            },
            status='ready',
        )

        # Log the upload
        if request and background_tasks:
            user_id = _extract_user_id(request)
            prompt_text = (
                f"**Analytics Upload**\n"
                f"**Filename:** {file.filename}\n"
                f"**Rows:** {row_count:,}\n"
                f"**Columns:** {col_count}"
            )
            answer_text = (
                f"**Analysis Complete**\n"
                f"**Dataset ID:** {file_id}\n"
                f"**Quality Grade:** {grade}"
            )
            background_tasks.add_task(
                _log_request,
                user_id,
                "ekam_analytics_upload",
                prompt_text,
                answer_text,
                time.perf_counter() - request_start_time,
            )

        return JSONResponse({
            'success': True,
            'dataset_id': file_id,
            'status': 'completed',
            'rows': row_count,
            'cols': col_count,
            'quality_grade': grade,
            'dashboard_url': f'/dashboard/{file_id}',
            'report_url': f'/api/v1/report/{file_id}',
        })

    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.exception("v1/analyze failed")
        raise HTTPException(500, f"Analysis failed: {str(e)}")


@app.get("/api/v1/report/{dataset_id}")
async def v1_report(dataset_id: str, request: Request, background_tasks: BackgroundTasks):
    """
    Download the analytics report as a PDF — integration endpoint for the parent application.
    Uses headless Chromium via Playwright to render the dashboard and export to PDF.
    """
    ds = get_dataset(dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    try:
        from playwright.async_api import async_playwright
        import tempfile

        base_url = str(request.base_url).rstrip('/')
        url = f"{base_url}/dashboard/{dataset_id}"

        pdf_path = os.path.join(tempfile.gettempdir(), f"ekam_report_{dataset_id}_{os.urandom(4).hex()}.pdf")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(url, wait_until="networkidle")

            # Switch to the Dashboard tab to render the printable report
            await page.evaluate('''() => {
                const btn = document.querySelector('[data-tab="dashboard"]');
                if (btn) btn.click();
            }''')
            await page.wait_for_timeout(3000)

            await page.pdf(
                path=pdf_path,
                format="A4",
                print_background=True,
                margin={"top": "10mm", "right": "10mm", "bottom": "10mm", "left": "10mm"}
            )
            await browser.close()

        background_tasks.add_task(os.remove, pdf_path)

        org_name = ds.get('original_name', 'dataset').replace('.csv', '').replace('.zip', '')
        return FileResponse(
            path=pdf_path,
            filename=f"{org_name}_Analytics_Report.pdf",
            media_type="application/pdf"
        )
    except Exception as e:
        logger.exception("v1/report PDF export failed")
        raise HTTPException(500, f"PDF export failed: {str(e)}")


# ═══════════════════════════════════════════════════════════════
# STARTUP
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5000)
