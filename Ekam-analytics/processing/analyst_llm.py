"""
Ekam Analyst LLM — Dual-Mode Industry-Grade Engine
====================================================

Two fundamentally different modes, each optimized for its strength:

  MODE 1 (METADATA NARRATOR):
    For: summaries, anomalies, correlations, quality, explain, stats
    How: Feeds pre-computed analysis as rich context → LLM narrates in human language
    Accuracy: Very high (data already computed, LLM just explains)
    Latency: ~10-30s (single LLM call)

  MODE 2 (DATA ENGINE + LLM PRESENTER):
    For: NLP filter/compare/compute questions
    How: 3-Layer Data Engine produces exact number → LLM presents it
    Accuracy: Very high (math done by Pandas, not LLM)
    Latency: ~15-60s (Data Engine + presenter call)

Anti-hallucination (5 layers):
  1. Pre-computed data used as ground truth
  2. Data Engine does all math (Pandas, not LLM)
  3. Temperature 0.0–0.1 for deterministic output
  4. Fuzzy column name correction prevents wrong-column bugs
  5. Validation layer strips placeholders and AI refusals

100% offline. Air-gapped. Mistral 7B via Ollama.
"""
import logging
import re
import json
import hashlib
import urllib.request
import urllib.error
from typing import Optional, Dict, Any, Tuple

from processing.data_engine import execute_pandas_query

logger = logging.getLogger('ekam.analyst_llm')

# ─── CONFIGURATION ───────────────────────────────────────────────────────────
OLLAMA_URL = 'http://host.docker.internal:11434'
MODEL_NAME = 'mistral'
LLM_TIMEOUT = 300          # 5 minutes — Mistral on CPU needs time
MAX_TOKENS_NARRATOR = 700  # Mode 1: rich context explanation
MAX_TOKENS_PRESENTER = 400 # Mode 2: concise factual presentation

# ─── RESULT CACHE ─────────────────────────────────────────────────────────────
_ANSWER_CACHE: Dict[str, Dict] = {}
MAX_CACHE_SIZE = 50
_RESOLVED_MODEL: Optional[str] = None  # Cached resolved model name from Ollama


# ═══════════════════════════════════════════════════════════════
# GUARDRAIL: Scope Filter
# ═══════════════════════════════════════════════════════════════

_OUT_OF_SCOPE_RE = re.compile(
    r'\b(prime minister|president|capital of|recipe|how to make|bomb|'
    r'hack|password|kill|weapon|drug|sex|politic|election|religion|god|'
    r'movie|song|game|sport|weather forecast|news|stock price|bitcoin|crypto|'
    r'write.*(code|poem|essay|story)|translate|convert.*currency|'
    r'biography)\b',
    re.IGNORECASE
)

_DATASET_SIGNAL_WORDS = [
    'data', 'column', 'row', 'mean', 'average', 'median', 'outlier',
    'anomal', 'correlat', 'distribut', 'trend', 'forecast', 'predict',
    'missing', 'null', 'quality', 'score', 'value', 'count', 'percent',
    'chart', 'graph', 'summary', 'stat', 'standard deviation',
    'std', 'range', 'min', 'max', 'skew', 'categorical', 'numeric',
    'field', 'variable', 'record', 'dataset', 'analysis', 'compare',
    'group', 'difference', 'pattern', 'insight', 'explain',
    'how many', 'which', 'top', 'bottom', 'highest', 'lowest',
    'most common', 'least common', 'unique', 'member', 'distinct',
    'category', 'type', 'list', 'name', 'entries', 'describe',
    'summarize', 'summarise', 'overview', 'tell me', 'show me',
    'who', 'what', 'where', 'when', 'why', 'how',
    'student', 'filter', 'find', 'more than', 'less than',
    'greater', 'lower', 'high', 'low', 'above', 'below',
    'and', 'or', 'between', 'productivity', 'sleep', 'study',
]


def is_in_scope(question: str) -> Tuple[bool, Optional[str]]:
    """Multi-layer guardrail. Returns (in_scope, rejection_message)."""
    q_lower = question.lower().strip()

    if _OUT_OF_SCOPE_RE.search(q_lower):
        return False, (
            "I can only answer questions about your uploaded dataset. "
            "Try questions like:\n"
            "• \"What are the unique values in column X?\"\n"
            "• \"What is the average of column Y?\"\n"
            "• \"Summarize the key findings.\""
        )

    has_signal = any(s in q_lower for s in _DATASET_SIGNAL_WORDS)
    if not has_signal and len(q_lower) > 50:
        return False, (
            "That question doesn't appear to be about your dataset. "
            "I can only answer data-related questions."
        )

    return True, None


# ═══════════════════════════════════════════════════════════════
# INTENT CLASSIFICATION
# ═══════════════════════════════════════════════════════════════

_INTENT_PATTERNS = {
    'data_overview': ['summary', 'summarize', 'summarise', 'overview', 'describe',
                      'tell me about', 'what is this', 'what kind', 'structure',
                      'about the data', 'about this data'],
    'quality':       ['quality', 'missing', 'null', 'clean', 'complete',
                      'completeness', 'grade', 'health', 'score', 'bad data'],
    'statistics':    ['mean', 'average', 'median', 'distribution', 'std',
                      'standard deviation', 'range', 'spread',
                      'variance', 'percentile', 'quartile'],
    'anomalies':     ['outlier', 'anomal', 'unusual', 'suspicious', 'weird',
                      'strange', 'extreme', 'flag', 'red flag', 'concern'],
    'correlations':  ['correlat', 'relationship', 'related', 'connected',
                      'association', 'depend', 'influence', 'driver', 'linked'],
    'comparison':    ['compare', 'difference', 'versus', 'vs', 'between',
                      'group', 'subgroup', 'segment', 'breakdown'],
    'column_detail': ['unique', 'most common', 'least common', 'top values',
                      'category', 'categories', 'members', 'member',
                      'distinct', 'possible values', 'all values', 'types',
                      'values in', 'list all', 'show all'],
    'explain':       ['what does', 'what is', 'explain', 'mean by',
                      'definition', 'why', 'how does'],
    'data_query':    ['filter', 'find', 'who', 'where', 'students',
                      'people', 'more than', 'less than', 'greater',
                      'lower', 'highest', 'lowest', '>', '<', '=',
                      'and', 'above', 'below', 'top', 'bottom',
                      'count', 'how many', 'higher', 'do ',
                       'have', 'than those'],
}


def classify_intent(question: str) -> str:
    """Classify question intent via keyword scoring."""
    q_lower = question.lower()
    scores = {}
    for intent, keywords in _INTENT_PATTERNS.items():
        score = sum(1 for kw in keywords if kw in q_lower)
        if score > 0:
            scores[intent] = score
    if not scores:
        return 'general'
    return max(scores, key=lambda k: scores[k])


def _route_to_mode(intent: str, question: str, analysis_data: Dict) -> int:
    """
    Decide: Mode 1 (narrator) or Mode 2 (data engine).
    
    Mode 1: Questions answerable from pre-computed metadata.
    Mode 2: Questions requiring dynamic computation (filters, groupby, conditions).
    """
    # Mode 1 intents — we have the answers already
    mode1_intents = {'data_overview', 'quality', 'anomalies', 'correlations', 'explain'}
    if intent in mode1_intents:
        return 1
    
    # Check for operators/conditions that need dynamic computation
    q_lower = question.lower()
    has_condition = any(op in q_lower for op in [
        '>', '<', '=', 'more than', 'less than', 'greater', 'lower',
        'above', 'below', 'between', 'who have', 'who has',
        'students who', 'people who', 'records where', 'rows where',
        'filter', 'yet have', 'but have', 'but low', 'but high',
        'higher than', 'lower than', 'do students', 'do people',
        'have higher', 'have lower', 'show higher', 'show lower',
    ])
    has_groupby = any(kw in q_lower for kw in [
        'which day', 'which month', 'which year', 'which group',
        'per day', 'per month', 'by day', 'by month', 'group by',
        'each day', 'each month', 'for each', 'highest average',
        'lowest average', 'which.*has the highest', 'which.*has the lowest',
    ])
    
    if has_condition or has_groupby or intent == 'data_query':
        return 2
    
    # Statistics & column_detail: try direct lookup first (Mode 2 Layer 1),
    # but they also benefit from narrator context
    if intent in ('statistics', 'column_detail', 'comparison'):
        return 2
    
    # Default: Mode 1 (narrator can handle general questions)
    return 1


# ═══════════════════════════════════════════════════════════════
# CONTEXT BUILDERS
# ═══════════════════════════════════════════════════════════════

def _get_all_columns(analysis: Dict) -> list:
    """Extract all column names from the analysis data."""
    cols = []
    # From overview/separated
    overview = analysis.get('overview', {})
    separated = overview.get('separated', {})
    for type_list in separated.values():
        if isinstance(type_list, list):
            cols.extend(type_list)
    
    # Fallback: from stats keys directly (no descriptive wrapper)
    if not cols:
        stats = analysis.get('stats', {})
        cols = list(stats.get('numeric', {}).keys()) + list(stats.get('categorical', {}).keys())
    
    return cols


def _build_narrator_context(analysis: Dict) -> str:
    """
    Build rich context for Mode 1 (Metadata Narrator).
    Includes: dimensions, all numeric stats, all categorical stats,
    correlations, anomalies, quality, intel brief.
    """
    lines = []
    
    # ── Dataset shape ──
    overview = analysis.get('overview', {})
    ov = overview.get('overview', {})
    lines.append(f"## Dataset Dimensions")
    lines.append(f"- Rows: {ov.get('rows', 'Unknown')}")
    lines.append(f"- Columns: {ov.get('cols', 'Unknown')}")
    
    separated = overview.get('separated', {})
    if separated:
        type_parts = [f"{len(v)} {k}" for k, v in separated.items() if v and k not in ('excluded', 'constant')]
        if type_parts:
            lines.append(f"- Types: {', '.join(type_parts)}")
    
    # ── All column names ──
    all_cols = _get_all_columns(analysis)
    if all_cols:
        lines.append(f"- Column names: {', '.join(all_cols)}")
    
    # ── Numeric stats ──
    stats = analysis.get('stats', {})
    num_stats = stats.get('numeric', {})
    if num_stats:
        lines.append("\n## Numeric Column Statistics")
        for col, s in num_stats.items():
            if s and not s.get('error'):
                lines.append(
                    f"- **{col}**: mean={s.get('mean', '?')}, "
                    f"median={s.get('median', '?')}, "
                    f"min={s.get('min', '?')}, max={s.get('max', '?')}, "
                    f"std={s.get('std', '?')}, nulls={s.get('null_count', 0)}, "
                    f"outliers={s.get('outlier_count', 0)}"
                )
    
    # ── Categorical stats ──
    cat_stats = stats.get('categorical', {})
    if cat_stats:
        lines.append("\n## Categorical Column Statistics")
        for col, s in cat_stats.items():
            if s and not s.get('error'):
                uc = s.get('unique_count', '?')
                mode = s.get('mode', '?')
                freq = s.get('mode_frequency', s.get('mode_count', '?'))
                lines.append(f"\n**{col}**: {uc} unique values. Most common: '{mode}' ({freq} occurrences).")
                
                top_values = s.get('top_values', [])
                if isinstance(top_values, list) and top_values:
                    vals = []
                    for item in top_values[:20]:
                        if isinstance(item, dict):
                            vals.append(f"'{item.get('value', '?')}' ({item.get('count', '?')})")
                    if vals:
                        lines.append(f"  All values: {', '.join(vals)}")
    
    # ── Data quality ──
    quality = analysis.get('quality', {})
    if quality:
        lines.append(f"\n## Data Quality")
        lines.append(f"- Score: {quality.get('score', '?')}/100 (Grade {quality.get('grade', '?')})")
        lines.append(f"- Issues: {quality.get('total_flags', 0)} flags")
    
    # ── Correlations ──
    corr = analysis.get('correlations', {})
    top_pairs = corr.get('top_pairs', [])
    if top_pairs:
        lines.append("\n## Top Correlations")
        for p in top_pairs[:10]:
            r = p.get('pearson', 0)
            if r is not None:
                r = round(r, 3)
                strength = 'strong' if abs(r) > 0.7 else 'moderate' if abs(r) > 0.4 else 'weak'
                direction = 'positive' if r > 0 else 'negative'
                lines.append(f"- **{p.get('col_a')}** ↔ **{p.get('col_b')}**: r={r} ({strength} {direction})")
    
    # ── Anomalies (from intel_brief) ──
    ib = analysis.get('intel_brief', {})
    anom = ib.get('anomaly_summary', {})
    findings = anom.get('top_findings', [])
    if findings:
        lines.append("\n## Key Anomalies & Red Flags")
        verdict = anom.get('verdict', '')
        if verdict:
            lines.append(f"- Verdict: {verdict}")
        for f in findings[:8]:
            lines.append(f"- **{f.get('column', '?')}** ({f.get('type', '?')}): {f.get('explanation', '')}")
    
    # ── Trends ──
    trends = ib.get('trend_summary', {})
    if trends and trends.get('available'):
        lines.append(f"\n## Trend Summary")
        lines.append(f"- {trends.get('summary', 'No trend data.')}")
    
    ctx = "\n".join(lines)
    return ctx[:8000]


# ═══════════════════════════════════════════════════════════════
# PROMPTS
# ═══════════════════════════════════════════════════════════════

_NARRATOR_PROMPT = """[INST] You are an expert data analyst presenting pre-computed analysis results.
Your job is to explain the data clearly to a non-technical user.

RULES:
1. Use ONLY the numbers and facts given in the context below. Do NOT invent any values.
2. Start with a BLUF (Bottom Line Up Front) — the key takeaway in 1-2 sentences.
3. Then provide bullet points of key findings.
4. **Bold** all numbers and column names. Keep it highly scannable.
5. If asked about anomalies, correlations, or quality — focus on those sections of the context.
6. Maximum 200 words unless explicitly asked for detail.
7. NEVER use placeholders like [value] or [number]. If data is missing, say so directly.
8. Be direct. No fluffy introductions. No "In this analysis..." or "Let me explain...".[/INST]

[CONTEXT]
{context}
[/CONTEXT]

{history_block}USER QUESTION: {question}

ANALYST ANSWER:"""


_PRESENTER_PROMPT = """[INST] You are presenting a computed data result to the user.
The backend data engine computed the exact answer below.

RULES:
1. State the answer clearly using the EXACT computed value. Do NOT change or round it.
2. Add 1-2 sentences of context explaining what this means.
3. **Bold** the key numbers and column names.
4. If the computed result is Yes/No, explain the supporting data.
5. NEVER use placeholders. NEVER invent numbers. Use only what is given.
6. Be direct and concise. Maximum 3-4 sentences.[/INST]

USER QUESTION: {question}

COMPUTED RESULT FROM DATA ENGINE:
{engine_result}

{context_block}ANALYST ANSWER:"""


_FALLBACK_INFERENCE_PROMPT = """[INST] You are an expert data analyst. Answer the question using ONLY the data context below.

RULES:
1. Use ONLY the numbers in the context. Do NOT invent any values.
2. Be direct and concise. Maximum 100 words.
3. **Bold** key numbers. If data is insufficient, say so.
4. NEVER use placeholders like [value].[/INST]

[CONTEXT]
{context}
[/CONTEXT]

USER QUESTION: {question}

ANALYST ANSWER:"""


# ═══════════════════════════════════════════════════════════════
# OLLAMA CLIENT
# ═══════════════════════════════════════════════════════════════

def _check_ollama() -> Tuple[bool, str, list]:
    """Check if Ollama is running. Returns (running, model_name, all_models)."""
    global _RESOLVED_MODEL
    try:
        req = urllib.request.Request(f'{OLLAMA_URL}/api/tags', method='GET')
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            models = [m.get('name', '') for m in data.get('models', [])]
            # Find mistral
            for m in models:
                if 'mistral' in m.lower():
                    _RESOLVED_MODEL = m
                    return True, m, models
            # Fallback to first available
            if models:
                _RESOLVED_MODEL = models[0]
                return True, models[0], models
            return True, MODEL_NAME, models
    except Exception as e:
        logger.warning(f'Ollama connectivity check failed: {e}')
        return False, MODEL_NAME, []


def _call_ollama(prompt: str, temperature: float = 0.1, max_tokens: int = 600) -> Optional[str]:
    """Call Mistral via Ollama. Returns response text or None."""
    # Use the resolved model name (e.g. 'mistral:7b') instead of bare 'mistral'
    model = _RESOLVED_MODEL or MODEL_NAME
    logger.info(f'Calling Ollama model: {model}')
    try:
        payload = json.dumps({
            'model': model,
            'prompt': prompt,
            'stream': False,
            'options': {
                'temperature': temperature,
                'top_p': 0.9 if temperature > 0 else 1.0,
                'top_k': 40 if temperature > 0 else 1,
                'num_predict': max_tokens,
                'repeat_penalty': 1.1,
                'stop': ['USER QUESTION:', 'User:', 'Human:', '<|im_end|>', '<|end|>', '[INST]'],
            }
        }).encode('utf-8')

        req = urllib.request.Request(
            f'{OLLAMA_URL}/api/generate',
            data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=LLM_TIMEOUT) as resp:
            result = json.loads(resp.read())
            return result.get('response', '').strip()
    except Exception as e:
        logger.warning(f'Ollama call failed: {e}')
        return None


def get_llm_status() -> dict:
    """Check LLM availability. Used by /api/.../ask/status endpoint."""
    running, model, models = _check_ollama()
    return {
        'running': running,
        'model': model,
        'available_models': models,
    }


def warmup_model() -> dict:
    """Pre-load Mistral into VRAM. Used by /api/.../ask/warmup endpoint."""
    running, model, _ = _check_ollama()
    if not running:
        return {'status': 'unavailable', 'model': None}
    try:
        model = _RESOLVED_MODEL or MODEL_NAME
        payload = json.dumps({
            'model': model,
            'prompt': 'ping',
            'stream': False,
            'options': {'num_predict': 1, 'temperature': 0.0}
        }).encode('utf-8')
        req = urllib.request.Request(
            f'{OLLAMA_URL}/api/generate',
            data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            json.loads(resp.read())
            return {'status': 'ready', 'model': model}
    except Exception as e:
        logger.warning(f'Warmup failed: {e}')
        return {'status': 'loading', 'model': model}



# ═══════════════════════════════════════════════════════════════
# RESPONSE VALIDATION
# ═══════════════════════════════════════════════════════════════

def _validate_response(response: str) -> Tuple[bool, str]:
    """
    Validate LLM response. Returns (is_valid, cleaned_text).
    Rejects: empty, AI refusals, placeholder-filled responses.
    """
    if not response or len(response.strip()) < 5:
        return False, ''

    text = response.strip()

    # Trim overly long responses at sentence boundary
    if len(text) > 2000:
        truncated = text[:1800]
        last_period = max(truncated.rfind('.'), truncated.rfind('!'), truncated.rfind('?'))
        text = truncated[:last_period + 1] if last_period > 1200 else truncated + '...'

    # Block AI self-referential refusals
    refusal_patterns = [
        r'as an (AI|language model|artificial)',
        r"I cannot access",
        r"I don't have access",
        r'let me search',
        r'according to (Google|Wikipedia|the internet)',
    ]
    for pattern in refusal_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return False, ''

    # Block placeholder-filled responses
    placeholder_count = len(re.findall(r'\[(?:value|number|score|result|data|column|name)\]', text, re.IGNORECASE))
    if placeholder_count >= 2:
        return False, ''

    return True, text


# ═══════════════════════════════════════════════════════════════
# TEMPLATE FALLBACK (no LLM needed)
# ═══════════════════════════════════════════════════════════════

# Statistical concept explanations
_STAT_EXPLANATIONS = {
    'outlier': (
        'An **outlier** is a value significantly different from most others in a column. '
        'Outliers are detected using the IQR method (values beyond 1.5×IQR from Q1/Q3).'
    ),
    'mean': (
        'The **mean (average)** adds all values and divides by the count. '
        'Compare with the **median** to detect skewness.'
    ),
    'median': (
        'The **median** is the middle value when sorted. '
        'Unlike the mean, it is not affected by extreme values.'
    ),
    'correlation': (
        'A **correlation** measures how two columns move together. '
        '+1 = move together, -1 = move opposite, 0 = no relationship.'
    ),
    'standard deviation': (
        '**Standard deviation (std)** measures value spread from the mean. '
        'Small std = tight cluster, large std = wide spread.'
    ),
    'skewness': (
        '**Skewness** measures distribution asymmetry. '
        'Positive skew = tail to right, negative skew = tail to left.'
    ),
}


def _template_response(intent: str, analysis: Dict, question: str) -> str:
    """Deterministic response from pre-computed data. Zero LLM."""
    q_lower = question.lower()

    # Concept explanations
    for concept, explanation in _STAT_EXPLANATIONS.items():
        if concept in q_lower:
            return explanation

    overview = analysis.get('overview', {})
    ov = overview.get('overview', {})
    stats = analysis.get('stats', {})
    num_stats = stats.get('numeric', {})
    cat_stats = stats.get('categorical', {})

    if intent in ('data_overview', 'general'):
        rows = ov.get('rows', '?')
        cols = ov.get('cols', '?')
        quality = analysis.get('quality', {})
        
        parts = [f"**{rows} rows × {cols} columns**"]
        if quality.get('score'):
            parts.append(f"Quality: **{quality.get('grade', '?')}** ({quality.get('score')}/100)")
        
        highlights = []
        for col, s in list(num_stats.items())[:3]:
            highlights.append(f"**{col}**: mean={s.get('mean', '?')}, range [{s.get('min', '?')}–{s.get('max', '?')}]")
        for col, s in list(cat_stats.items())[:3]:
            highlights.append(f"**{col}**: {s.get('unique_count', '?')} categories, mode='{s.get('mode', '?')}'")
        
        resp = f"Dataset: {', '.join(parts)}."
        if highlights:
            resp += "\n\n" + "\n".join(f"• {h}" for h in highlights)
        return resp

    if intent == 'quality':
        quality = analysis.get('quality', {})
        return f"Quality score: **{quality.get('score', '?')}/100** (Grade {quality.get('grade', '?')})."

    if intent == 'anomalies':
        ib = analysis.get('intel_brief', {})
        anom = ib.get('anomaly_summary', {})
        verdict = anom.get('verdict', 'No anomaly data available.')
        findings = anom.get('top_findings', [])
        resp = f"**{verdict}**"
        for f in findings[:4]:
            resp += f"\n• **{f.get('column', '?')}**: {f.get('explanation', '')}"
        return resp

    if intent == 'correlations':
        corr = analysis.get('correlations', {})
        pairs = corr.get('top_pairs', [])
        if not pairs:
            return "No significant correlations found."
        parts = []
        for p in pairs[:5]:
            r = round(p.get('pearson', 0), 3)
            strength = 'strongly' if abs(r) > 0.7 else 'moderately' if abs(r) > 0.4 else 'weakly'
            parts.append(f"• **{p.get('col_a')}** ↔ **{p.get('col_b')}**: r={r} ({strength} correlated)")
        return "Top correlations:\n" + "\n".join(parts)

    if intent == 'statistics':
        parts = []
        for col, s in list(num_stats.items())[:6]:
            if s and not s.get('error'):
                parts.append(f"• **{col}**: mean={s.get('mean')}, median={s.get('median')}, range=[{s.get('min')}, {s.get('max')}]")
        return "Numeric statistics:\n" + "\n".join(parts) if parts else "No numeric statistics available."

    # General fallback
    rows = ov.get('rows', '?')
    col_list = list(num_stats.keys())[:4] + list(cat_stats.keys())[:4]
    col_str = ", ".join(f"**{c}**" for c in col_list) if col_list else "various columns"
    return f"Dataset has **{rows} rows** with columns: {col_str}. Ask about specific columns, stats, anomalies, or correlations."


# ═══════════════════════════════════════════════════════════════
# MAIN ENTRY POINT
# ═══════════════════════════════════════════════════════════════

def ask_analyst_unified(question: str, analysis_data: Dict[str, Any],
                        conversation_history: Optional[list] = None) -> Dict[str, Any]:
    """
    Full pipeline: guardrail → classify → route → execute → respond.
    
    Returns:
    {
        'answer': str,
        'source': str,         # 'computed' | 'mistral_narrator' | 'mistral_presenter' | 'ai_inference' | 'template'
        'intent': str,
        'in_scope': bool
    }
    """
    # ── Step 1: Guardrail ──
    in_scope, rejection_msg = is_in_scope(question)
    if not in_scope:
        return {
            'answer': rejection_msg,
            'source': 'guardrail',
            'intent': 'out_of_scope',
            'in_scope': False,
        }

    # ── Step 2: Classify intent ──
    intent = classify_intent(question)
    logger.info(f'Intent: {intent} | Question: {question[:60]}')

    # ── Step 3: Route to mode ──
    mode = _route_to_mode(intent, question, analysis_data)
    logger.info(f'Routed to Mode {mode}')

    # ── Step 4: Check cache ──
    cache_key_data = json.dumps({
        'ov': analysis_data.get('overview', {}).get('overview', {}),
    }, sort_keys=True, default=str)
    cache_key = hashlib.md5(f"{question.strip().lower()}|{cache_key_data}".encode()).hexdigest()
    if cache_key in _ANSWER_CACHE:
        logger.info(f'Cache HIT: {question[:40]}')
        return _ANSWER_CACHE[cache_key]

    # ── Step 5: Check Ollama ──
    ollama_running, model, _ = _check_ollama()
    logger.info(f'Ollama: running={ollama_running}, model={model}')

    result = {}

    # ═══════════════════════════════════════
    # MODE 2: DATA ENGINE + LLM PRESENTER
    # ═══════════════════════════════════════
    if mode == 2:
        # Call the 3-layer Data Engine
        engine_result = execute_pandas_query(question, analysis_data)
        
        if engine_result:
            logger.info(f'Data Engine produced: {engine_result[:80]}')
            
            # If the Data Engine gave a complete sentence (Layer 1 direct lookup),
            # we can use it directly without LLM
            if len(engine_result) > 30 and any(engine_result.startswith(w) for w in ['The ', '**']):
                result = {
                    'answer': engine_result,
                    'source': 'computed',
                    'intent': intent,
                    'in_scope': True,
                }
            elif ollama_running:
                # Use LLM to present the raw computed value
                context_block = ""
                narrator_ctx = _build_narrator_context(analysis_data)
                if narrator_ctx:
                    context_block = f"\n[SUPPORTING CONTEXT]\n{narrator_ctx[:3000]}\n[/SUPPORTING CONTEXT]\n\n"
                
                presenter_prompt = _PRESENTER_PROMPT.format(
                    question=question,
                    engine_result=engine_result,
                    context_block=context_block,
                )
                
                logger.info('Mode 2: LLM presenting computed result...')
                raw = _call_ollama(presenter_prompt, temperature=0.0, max_tokens=MAX_TOKENS_PRESENTER)
                
                if raw:
                    ok, cleaned = _validate_response(raw)
                    if ok:
                        result = {
                            'answer': cleaned,
                            'source': 'computed',
                            'intent': intent,
                            'in_scope': True,
                        }
            
            # If LLM presentation failed, use the raw engine result directly
            if not result:
                result = {
                    'answer': f"**Computed Result:** {engine_result}",
                    'source': 'computed',
                    'intent': intent,
                    'in_scope': True,
                }
        
        # Data Engine returned nothing — fall through to Mode 1 as backup
        if not result:
            logger.info('Data Engine returned empty — falling back to Mode 1 (narrator)')
            mode = 1

    # ═══════════════════════════════════════
    # MODE 1: METADATA NARRATOR
    # ═══════════════════════════════════════
    if mode == 1 and not result:
        if ollama_running:
            narrator_ctx = _build_narrator_context(analysis_data)
            
            # Build conversation history block
            history_block = ""
            if conversation_history:
                history_block = "[CONVERSATION HISTORY]\n"
                recent = conversation_history[-3:] if len(conversation_history) > 3 else conversation_history
                for msg in recent:
                    role = "User" if msg.get("role") == "user" else "Analyst"
                    history_block += f"{role}: {msg.get('content', '')}\n"
                history_block += "[/CONVERSATION HISTORY]\n\n"
            
            narrator_prompt = _NARRATOR_PROMPT.format(
                context=narrator_ctx,
                history_block=history_block,
                question=question,
            )
            
            logger.info('Mode 1: LLM narrating from metadata...')
            raw = _call_ollama(narrator_prompt, temperature=0.1, max_tokens=MAX_TOKENS_NARRATOR)
            
            if raw:
                ok, cleaned = _validate_response(raw)
                if ok:
                    result = {
                        'answer': cleaned,
                        'source': 'mistral_narrator',
                        'intent': intent,
                        'in_scope': True,
                    }

    # ═══════════════════════════════════════
    # TEMPLATE FALLBACK (no LLM available)
    # ═══════════════════════════════════════
    if not result:
        template_ans = _template_response(intent, analysis_data, question)
        result = {
            'answer': template_ans,
            'source': 'template',
            'intent': intent,
            'in_scope': True,
        }

    # ── Cache the result ──
    if len(_ANSWER_CACHE) < MAX_CACHE_SIZE:
        _ANSWER_CACHE[cache_key] = result

    return result


# Backward-compatible alias (must be after function definition)
ask_analyst = ask_analyst_unified
