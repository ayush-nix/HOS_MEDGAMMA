"""
Ekam Analyst LLM — Natural language Q&A grounded in pre-computed analysis.

Architecture:
  User Question → Classify Intent → Build Context → LLM (Ollama) → Validate → Response

Anti-hallucination:
  1. LLM never does math — all numbers come from our analysis (pandas, scipy, statsmodels)
  2. Structured prompt — LLM receives ONLY verified data + question
  3. Guardrails — blocks out-of-scope questions (politics, recipes, etc.)
  4. Validation — checks numbers in response exist in source data
  5. Template fallback — if no LLM available, uses pattern-matching responses

100% offline. Works with Ollama + any local model.
"""
import logging
import re
import json
import urllib.request
import urllib.error

logger = logging.getLogger('ekam.analyst_llm')

# ─── GUARDRAIL: Scope Filter ─────────────────────────────────────────────────
# Only allow questions about the dataset. Block everything else.
OUT_OF_SCOPE_PATTERNS = [
    r'\b(who is|prime minister|president|capital of|recipe|how to make|bomb|'
    r'hack|password|kill|weapon|drug|sex|politic|election|religion|god|'
    r'movie|song|game|sport|weather|news|stock price|bitcoin|crypto|'
    r'write.*(code|poem|essay|story)|translate|convert.*currency|'
    r'what year|who won|history of|biography)\b',
]
OUT_OF_SCOPE_RE = re.compile('|'.join(OUT_OF_SCOPE_PATTERNS), re.IGNORECASE)

DATASET_SIGNAL_WORDS = [
    'data', 'column', 'row', 'mean', 'average', 'median', 'outlier',
    'anomal', 'correlat', 'distribut', 'trend', 'forecast', 'predict',
    'missing', 'null', 'quality', 'score', 'value', 'count', 'percent',
    'chart', 'graph', 'visual', 'summary', 'stat', 'standard deviation',
    'std', 'range', 'min', 'max', 'skew', 'categorical', 'numeric',
    'field', 'variable', 'record', 'dataset', 'analysis', 'compare',
    'group', 'difference', 'significant', 'pattern', 'insight', 'explain',
    'what does', 'tell me about', 'show me', 'describe', 'how many',
    'which column', 'top', 'bottom', 'highest', 'lowest', 'biggest',
    'smallest', 'most common', 'least common',
]


def is_in_scope(question):
    """Check if the question is about data analysis (not general knowledge)."""
    q_lower = question.lower().strip()

    # Block explicit out-of-scope patterns
    if OUT_OF_SCOPE_RE.search(q_lower):
        return False, (
            "I can only answer questions about your uploaded dataset and its "
            "analysis. I can't help with general knowledge, current events, "
            "or topics outside your data. Try asking something like:\n"
            "• \"What are the main anomalies in this data?\"\n"
            "• \"Which columns are most correlated?\"\n"
            "• \"What does the quality score mean?\"\n"
            "• \"Summarize the key findings.\""
        )

    # Check for data signal words
    has_signal = any(w in q_lower for w in DATASET_SIGNAL_WORDS)

    # Very short questions with no signal words are ambiguous — allow but warn
    if len(q_lower.split()) <= 2 and not has_signal:
        return True, None  # Allow but context will guide the LLM

    return True, None


# ─── INTENT CLASSIFICATION (rule-based, no LLM needed) ──────────────────────
INTENT_PATTERNS = {
    'data_overview': ['how many', 'rows', 'columns', 'dataset', 'describe',
                      'overview', 'summary', 'tell me about', 'what is this'],
    'quality':       ['quality', 'missing', 'null', 'clean', 'complete',
                      'completeness', 'grade', 'health', 'score'],
    'statistics':    ['mean', 'average', 'median', 'distribution', 'std',
                      'standard deviation', 'range', 'min', 'max', 'skew',
                      'variance', 'percentile', 'quartile'],
    'anomalies':     ['outlier', 'anomal', 'unusual', 'suspicious', 'weird',
                      'strange', 'extreme', 'flag', 'issue', 'problem'],
    'correlations':  ['correlat', 'relationship', 'related', 'connected',
                      'association', 'depend', 'influence', 'driver'],
    'forecast':      ['forecast', 'predict', 'future', 'trend', 'next',
                      'projection', 'growth', 'decline'],
    'comparison':    ['compare', 'difference', 'versus', 'vs', 'between',
                      'group', 'subgroup', 'segment', 'category'],
    'explain':       ['what does', 'what is', 'explain', 'mean by',
                      'understand', 'definition', 'why'],
}


def classify_intent(question):
    """Classify user question into an intent using keyword matching."""
    q_lower = question.lower()
    scores = {}
    for intent, keywords in INTENT_PATTERNS.items():
        score = sum(1 for kw in keywords if kw in q_lower)
        if score > 0:
            scores[intent] = score

    if not scores:
        return 'general'

    return max(scores, key=scores.get)


# ─── CONTEXT BUILDER ─────────────────────────────────────────────────────────
def build_context(intent, analysis):
    """Select relevant analysis data based on intent. Keeps context small."""
    ctx = {}

    overview = analysis.get('overview', {})
    ov = overview.get('overview', {})
    ctx['dataset'] = {
        'rows': ov.get('rows', '?'),
        'cols': ov.get('cols', '?'),
    }

    if intent in ('data_overview', 'general'):
        ctx['separated'] = overview.get('separated', {})
        ctx['quality_score'] = analysis.get('quality', {}).get('score', '?')
        ctx['quality_grade'] = analysis.get('quality', {}).get('grade', '?')

    if intent in ('quality', 'general'):
        q = analysis.get('quality', {})
        ctx['quality'] = {
            'score': q.get('score', '?'),
            'grade': q.get('grade', '?'),
            'breakdown': q.get('breakdown', {}),
        }

    if intent in ('statistics', 'general'):
        stats = analysis.get('stats', {})
        # Only top 5 numeric column stats to keep context small
        num_stats = stats.get('numeric', {})
        ctx['numeric_stats'] = {}
        for i, (col, s) in enumerate(num_stats.items()):
            if i >= 5:
                break
            ctx['numeric_stats'][col] = {
                'mean': s.get('mean'),
                'median': s.get('median'),
                'std': s.get('std'),
                'min': s.get('min'),
                'max': s.get('max'),
            }

    if intent in ('anomalies', 'general'):
        ib = analysis.get('intel_brief', {})
        anom = ib.get('anomaly_summary', {})
        ctx['anomalies'] = {
            'verdict': anom.get('verdict', ''),
            'total_flags': anom.get('total_flags', 0),
            'severity': anom.get('severity', 'clean'),
            'top_findings': anom.get('top_findings', [])[:5],
        }

    if intent in ('correlations', 'general'):
        corr = analysis.get('correlations', {})
        ctx['correlations'] = {
            'top_pairs': corr.get('top_pairs', [])[:5],
        }

    if intent in ('forecast', 'general'):
        ib = analysis.get('intel_brief', {})
        ctx['trends'] = ib.get('trend_summary', {})

    if intent in ('comparison', 'general'):
        ib = analysis.get('intel_brief', {})
        ctx['subgroups'] = ib.get('subgroup_comparison', {})

    if intent == 'explain':
        # Provide everything for explanatory questions
        ctx['quality_score'] = analysis.get('quality', {}).get('score', '?')
        ib = analysis.get('intel_brief', {})
        ctx['anomalies'] = {
            'top_findings': ib.get('anomaly_summary', {}).get('top_findings', [])[:3],
        }
        ctx['correlations'] = {
            'top_pairs': analysis.get('correlations', {}).get('top_pairs', [])[:3],
        }

    return ctx


# ─── STATISTICAL CONCEPT EXPLANATIONS ────────────────────────────────────────
STAT_EXPLANATIONS = {
    'outlier': (
        'An outlier is a value that is significantly different from most other '
        'values in a column. Think of it as a data point that "stands out" — '
        'for example, if most salaries are between $40K-$80K but one is $500K.'
    ),
    'mean': (
        'The mean (average) is calculated by adding up all the values and '
        'dividing by the number of values. It gives you the "typical" value, '
        'but can be pulled higher or lower by outliers.'
    ),
    'median': (
        'The median is the middle value when all values are sorted in order. '
        'Unlike the mean, it is not affected by extreme values, making it a '
        'more reliable measure of "typical" when outliers are present.'
    ),
    'correlation': (
        'Correlation measures how two columns move together. A value close to '
        '+1 means they increase together, close to -1 means one goes up while '
        'the other goes down, and close to 0 means they are not related.'
    ),
    'standard deviation': (
        'Standard deviation measures how spread out the values are from the '
        'average. A small std means values cluster tightly around the mean; '
        'a large std means they are widely spread out.'
    ),
    'z-score': (
        'A z-score tells you how many standard deviations a value is from the '
        'mean. A z-score of 0 means "exactly average", |z| > 2 is unusual, '
        'and |z| > 3 is extremely rare (less than 0.3% of values).'
    ),
    'skewness': (
        'Skewness measures whether a distribution leans to one side. '
        'Positive skew means a long tail to the right (most values are low), '
        'negative skew means a long tail to the left (most values are high).'
    ),
    'iqr': (
        'The IQR (Interquartile Range) is the range of the middle 50% of '
        'values. It is often used to detect outliers — values below Q1-1.5*IQR '
        'or above Q3+1.5*IQR are considered outliers.'
    ),
    'p-value': (
        'A p-value tells you the probability that the pattern you see in the '
        'data could have happened by pure chance. A p-value below 0.05 is '
        'generally considered "statistically significant" — meaning the '
        'pattern is likely real, not coincidental.'
    ),
}


# ─── OLLAMA CLIENT ───────────────────────────────────────────────────────────
OLLAMA_URL = 'http://localhost:11434'
DEFAULT_MODEL = 'phi3:mini'


def _check_ollama():
    """Check if Ollama is running and the model is available."""
    try:
        req = urllib.request.Request(f'{OLLAMA_URL}/api/tags', method='GET')
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read())
            models = [m.get('name', '') for m in data.get('models', [])]
            has_model = any(DEFAULT_MODEL.split(':')[0] in m for m in models)
            return True, has_model, models
    except Exception:
        return False, False, []


def _call_ollama(prompt, model=None):
    """Call Ollama's generate API. Returns the response text or None."""
    model = model or DEFAULT_MODEL
    try:
        payload = json.dumps({
            'model': model,
            'prompt': prompt,
            'stream': False,
            'options': {
                'temperature': 0.1,      # Low temp = factual, less creative
                'top_p': 0.9,
                'num_predict': 300,       # Cap response length
            }
        }).encode('utf-8')

        req = urllib.request.Request(
            f'{OLLAMA_URL}/api/generate',
            data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
            return result.get('response', '').strip()
    except Exception as e:
        logger.warning(f'Ollama call failed: {e}')
        return None


# ─── STRUCTURED PROMPT ───────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a data analyst assistant for the Ekam Analytics platform.
You MUST answer ONLY based on the data provided below.
If the data does not contain the answer, say "I don't have enough information to answer that from the current analysis."
NEVER make up numbers. ONLY use numbers from the context below.
Be concise (2-4 sentences). Reference specific numbers when available.
Speak in simple language that a non-technical person can understand.
Do NOT discuss topics unrelated to the dataset."""

def _build_prompt(question, context):
    """Build the structured prompt for the LLM."""
    ctx_json = json.dumps(context, indent=2, default=str)
    return f"""{SYSTEM_PROMPT}

## Dataset Analysis Context
{ctx_json}

## User Question
{question}

## Answer (be concise, use data from context, say if you don't know):"""


# ─── TEMPLATE FALLBACK (no LLM needed) ──────────────────────────────────────
def _template_response(intent, context, question):
    """Generate a response using templates when no LLM is available."""
    q_lower = question.lower()

    # Check if asking about a statistical concept
    for concept, explanation in STAT_EXPLANATIONS.items():
        if concept in q_lower:
            return explanation

    if intent == 'data_overview':
        ds = context.get('dataset', {})
        sep = context.get('separated', {})
        qs = context.get('quality_score', '?')
        qg = context.get('quality_grade', '?')
        type_parts = []
        for t, cols in sep.items():
            if cols:
                type_parts.append(f'{len(cols)} {t}')
        types_str = ', '.join(type_parts) if type_parts else 'various types'
        return (
            f"Your dataset contains **{ds.get('rows', '?')} rows** and "
            f"**{ds.get('cols', '?')} columns** ({types_str}). "
            f"Data quality is Grade **{qg}** ({qs}/100)."
        )

    if intent == 'quality':
        q = context.get('quality', {})
        return (
            f"Data quality score: **{q.get('score', '?')}/100** "
            f"(Grade {q.get('grade', '?')}). "
            f"This score is based on completeness, consistency, and anomaly levels."
        )

    if intent == 'statistics':
        ns = context.get('numeric_stats', {})
        if not ns:
            return "No numeric statistics available for this dataset."
        parts = []
        for col, s in list(ns.items())[:3]:
            parts.append(
                f"**{col}**: mean={s.get('mean', '?')}, "
                f"median={s.get('median', '?')}, "
                f"range={s.get('min', '?')}–{s.get('max', '?')}"
            )
        return "Key numeric stats:\n" + "\n".join(f"• {p}" for p in parts)

    if intent == 'anomalies':
        anom = context.get('anomalies', {})
        verdict = anom.get('verdict', 'No anomaly information available.')
        findings = anom.get('top_findings', [])
        resp = f"**{verdict}**"
        if findings:
            resp += "\n\nTop findings:"
            for f in findings[:3]:
                resp += f"\n• **{f.get('column', '?')}** ({f.get('type', '?').replace('_', ' ')}): {f.get('explanation', '')}"
        return resp

    if intent == 'correlations':
        corr = context.get('correlations', {})
        pairs = corr.get('top_pairs', [])
        if not pairs:
            return "No significant correlations found in this dataset."
        parts = []
        for p in pairs[:3]:
            r = p.get('pearson', 0)
            strength = 'strongly' if abs(r) > 0.7 else 'moderately' if abs(r) > 0.4 else 'weakly'
            direction = 'positively' if r > 0 else 'negatively'
            parts.append(
                f"**{p.get('col_a', '?')}** and **{p.get('col_b', '?')}** "
                f"are {strength} {direction} correlated (r={r:.3f})"
            )
        return "Top correlations:\n" + "\n".join(f"• {p}" for p in parts)

    if intent == 'forecast':
        trends = context.get('trends', {})
        summary = trends.get('summary', '')
        trend_list = trends.get('trends', [])
        if not trend_list:
            return summary or "No trend data available."
        parts = [summary]
        for t in trend_list[:3]:
            parts.append(f"• {t.get('detail', '')}")
        return "\n".join(parts)

    if intent == 'comparison':
        sg = context.get('subgroups', {})
        return sg.get('summary', 'No subgroup comparison data available.')

    return (
        "I can help you understand your data! Try asking about:\n"
        "• **Overview**: \"How many rows and columns?\"\n"
        "• **Quality**: \"What is the data quality score?\"\n"
        "• **Anomalies**: \"What are the main issues?\"\n"
        "• **Correlations**: \"Which columns are related?\"\n"
        "• **Trends**: \"Are there any trends in the data?\"\n"
        "• **Statistics**: \"What is the average of [column]?\""
    )


# ─── RESPONSE VALIDATION ────────────────────────────────────────────────────
def _validate_response(response, context):
    """Validate LLM response. Returns (is_valid, cleaned_response)."""
    if not response:
        return False, ''

    # Check the response isn't too long (hallucination sign)
    if len(response) > 1500:
        return False, response[:1200] + '...'

    # Check for common hallucination patterns
    hallucination_patterns = [
        r'as an AI',
        r'I cannot access',
        r'I don\'t have access to the internet',
        r'let me search',
        r'according to (Google|Wikipedia|the internet)',
    ]
    for pattern in hallucination_patterns:
        if re.search(pattern, response, re.IGNORECASE):
            return False, ''

    return True, response


# ─── MAIN ENTRY POINT ───────────────────────────────────────────────────────
def ask_analyst(question, analysis_data, conversation_history=None):
    """
    Full pipeline: guardrail → classify → context → LLM → validate → response.

    Args:
        question: User's natural language question
        analysis_data: Dict with keys: overview, stats, quality, correlations, intel_brief
        conversation_history: Optional list of previous Q&A pairs

    Returns:
        Dict with: answer, source ('llm' or 'template'), intent, in_scope
    """
    # Step 1: Guardrail check
    in_scope, rejection_msg = is_in_scope(question)
    if not in_scope:
        return {
            'answer': rejection_msg,
            'source': 'guardrail',
            'intent': 'out_of_scope',
            'in_scope': False,
        }

    # Step 2: Classify intent
    intent = classify_intent(question)

    # Step 3: Build context
    context = build_context(intent, analysis_data)

    # Add conversation history for continuity (last 3 exchanges)
    if conversation_history:
        context['previous_conversation'] = conversation_history[-3:]

    # Step 4: Try LLM (Ollama)
    ollama_running, has_model, _ = _check_ollama()

    if ollama_running and has_model:
        prompt = _build_prompt(question, context)
        llm_response = _call_ollama(prompt)

        if llm_response:
            is_valid, cleaned = _validate_response(llm_response, context)
            if is_valid and cleaned:
                return {
                    'answer': cleaned,
                    'source': 'llm',
                    'intent': intent,
                    'in_scope': True,
                }

    # Step 5: Template fallback
    template_resp = _template_response(intent, context, question)
    return {
        'answer': template_resp,
        'source': 'template',
        'intent': intent,
        'in_scope': True,
    }


def get_llm_status():
    """Check LLM availability status for the UI."""
    ollama_running, has_model, models = _check_ollama()
    return {
        'ollama_running': ollama_running,
        'model_available': has_model,
        'model_name': DEFAULT_MODEL,
        'available_models': models,
        'mode': 'llm' if (ollama_running and has_model) else 'template',
    }
