# #!/usr/bin/env python3
# """
# Configuration for AI Slide Generator
# - Two tones (concise, comprehensive) with strict, schema-only prompts
# - JSON-mode friendly: pair with ChatOllama(..., format="json", temperature=0)
# - Enforces exactly 4 bullets per slide
# - Supports Ollama, VLLM, and Mixed mode backends
# """

# import os
# from pydantic import BaseModel

# # =============================================================================
# # BACKEND SELECTION (COMMENT/UNCOMMENT AS NEEDED)
# # =============================================================================

# # 🔽 CURRENT DEVELOPMENT SETUP - COMMENT/UNCOMMENT ONE LINE BELOW 🔽

# # For Ollama Only (CPU/Local Development):
# BACKEND_TYPE = os.getenv("BACKEND_TYPE", "ollama").lower()  # ✅ ACTIVE: Ollama Only

# # For VLLM Only (Single Instance - GPU/Production):
# # BACKEND_TYPE = os.getenv("BACKEND_TYPE", "vllm").lower()     # ❌ INACTIVE: VLLM Only

# # For Mixed Mode (VLLM Generation + Ollama Embeddings):
# # BACKEND_TYPE = os.getenv("BACKEND_TYPE", "mixed").lower()    # ❌ INACTIVE: Mixed Mode

# # 🔼 SWITCH BY COMMENTING/UNCOMMENTING THE LINES ABOVE 🔼

# # -----------------------------------------------------------------------------
# # Ollama / Models / Embeddings
# # -----------------------------------------------------------------------------

# # Local default; override via env
# OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://152.160.6.33:11434")
# # If your app runs in Docker and Ollama on host, you can switch to:
# # OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434")

# DEFAULT_MODELS = {
#     "primary": "llama3.1:8b",
#     "regeneration": "llama3.1:8b",
#     "creative": "llama3.1:8b",
# }

# EMBEDDING_MODEL = "nomic-embed-text"

# # =============================================================================
# # VLLM CONFIGURATION (Single Instance - Matches Working Document Query Code)
# # =============================================================================

# # Single VLLM server configuration (like your working doc query code)
# VLLM_SERVER_IP = os.getenv("VLLM_SERVER_IP", "152.160.6.33")
# VLLM_SERVER_PORT = os.getenv("VLLM_SERVER_PORT", "6002")
# VLLM_BASE_URL = f"http://{VLLM_SERVER_IP}:{VLLM_SERVER_PORT}"

# # Use SAME URL for both generation and embeddings (single instance)
# VLLM_GENERATION_URL = os.getenv("VLLM_GENERATION_URL", VLLM_BASE_URL)
# VLLM_EMBEDDING_URL = os.getenv("VLLM_EMBEDDING_URL", VLLM_BASE_URL)

# # Model names (exactly from your working code)
# VLLM_GENERATION_MODEL = os.getenv("VLLM_GENERATION_MODEL", "meta-llama/Llama-3.1-8B")
# VLLM_EMBEDDING_MODEL = os.getenv("VLLM_EMBEDDING_MODEL", "nomic-ai/nomic-embed-text-v1")
# VLLM_API_KEY = os.getenv("VLLM_API_KEY", "EMPTY")

# # =============================================================================
# # FEATURE FLAGS (Enhanced for Mixed Mode)
# # =============================================================================

# # Auto-detect if using VLLM
# USE_VLLM = BACKEND_TYPE == "vllm"

# # Feature flags (automatically configured based on backend selection)
# if BACKEND_TYPE == "vllm":
#     # Full VLLM mode
#     USE_VLLM_GENERATION = os.getenv("USE_VLLM_GENERATION", "true").lower() == "true"
#     USE_VLLM_EMBEDDINGS = os.getenv("USE_VLLM_EMBEDDINGS", "true").lower() == "true"
# elif BACKEND_TYPE == "mixed":
#     # Mixed mode: VLLM for generation, Ollama for embeddings
#     USE_VLLM_GENERATION = os.getenv("USE_VLLM_GENERATION", "true").lower() == "true"
#     USE_VLLM_EMBEDDINGS = os.getenv("USE_VLLM_EMBEDDINGS", "false").lower() == "true"
# else:
#     # Ollama only mode
#     USE_VLLM_GENERATION = os.getenv("USE_VLLM_GENERATION", "false").lower() == "true"
#     USE_VLLM_EMBEDDINGS = os.getenv("USE_VLLM_EMBEDDINGS", "false").lower() == "true"

# FALLBACK_TO_OLLAMA = os.getenv("FALLBACK_TO_OLLAMA", "true").lower() == "true"

# # Development flags
# DEBUG = os.getenv("DEBUG", "false").lower() == "true"
# LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
# MAX_CONCURRENT_REQUESTS = int(os.getenv("MAX_CONCURRENT_REQUESTS", "10"))

# # =============================================================================
# # BACKEND CONFIGURATION OBJECTS
# # =============================================================================

# VLLM_CONFIG = {
#     "generation_url": VLLM_GENERATION_URL,
#     "embedding_url": VLLM_EMBEDDING_URL,
#     "generation_model": VLLM_GENERATION_MODEL,
#     "embedding_model": VLLM_EMBEDDING_MODEL,
#     "api_key": VLLM_API_KEY,
# }

# OLLAMA_CONFIG = {
#     "base_url": OLLAMA_BASE_URL,
#     "embedding_model": EMBEDDING_MODEL,
#     "generation_models": DEFAULT_MODELS,
# }

# FEATURES = {
#     "use_vllm_generation": USE_VLLM_GENERATION,
#     "use_vllm_embeddings": USE_VLLM_EMBEDDINGS,
#     "fallback_to_ollama": FALLBACK_TO_OLLAMA,
#     "debug": DEBUG,
#     "log_level": LOG_LEVEL,
#     "max_concurrent_requests": MAX_CONCURRENT_REQUESTS,
# }


# def get_backend_info():
#     """Return current backend configuration for debugging"""
#     return {
#         "backend_type": BACKEND_TYPE,
#         "generation_backend": "vllm" if FEATURES["use_vllm_generation"] else "ollama",
#         "embedding_backend": "vllm" if FEATURES["use_vllm_embeddings"] else "ollama",
#         "fallback_enabled": FEATURES["fallback_to_ollama"],
#         "debug_mode": FEATURES["debug"],
#         "log_level": FEATURES["log_level"],
#         "max_concurrent_requests": FEATURES["max_concurrent_requests"],
#         "mode": (
#             "mixed"
#             if (FEATURES["use_vllm_generation"] and not FEATURES["use_vllm_embeddings"])
#             else BACKEND_TYPE
#         ),
#     }


# def print_config_status():
#     """Print current configuration status for development"""
#     print("\n" + "=" * 60)
#     print("🚀 AI PPT GENERATOR CONFIGURATION")
#     print("=" * 60)
#     print(f"📋 Backend Type: {BACKEND_TYPE.upper()}")

#     if BACKEND_TYPE == "mixed":
#         print("🔥 MIXED MODE ACTIVE:")
#         print(f"  🧠 Generation: VLLM at {VLLM_GENERATION_URL}")
#         print(f"  🔤 Embeddings: Ollama at {OLLAMA_BASE_URL}")
#         print(f"  🧠 Gen Model: {VLLM_GENERATION_MODEL}")
#         print(f"  🔤 Embed Model: {EMBEDDING_MODEL}")
#     elif BACKEND_TYPE == "ollama":
#         print(f"🔗 Ollama URL: {OLLAMA_BASE_URL}")
#         print(f"🧠 Models: {list(DEFAULT_MODELS.values())}")
#         print(f"🔤 Embeddings: {EMBEDDING_MODEL}")
#     else:  # vllm
#         print(f"🔗 VLLM Generation: {VLLM_GENERATION_URL}")
#         print(f"🔗 VLLM Embeddings: {VLLM_EMBEDDING_URL}")
#         print(f"🧠 Generation Model: {VLLM_GENERATION_MODEL}")
#         print(f"🔤 Embedding Model: {VLLM_EMBEDDING_MODEL}")

#     print(f"🔧 Debug Mode: {DEBUG}")
#     print(f"📊 Max Concurrent: {MAX_CONCURRENT_REQUESTS}")
#     print("=" * 60 + "\n")


# # Auto-print configuration when imported (helpful during development)
# if DEBUG or True:  # Always show during development
#     print_config_status()

# # -----------------------------------------------------------------------------
# # Retrieval / Chunking
# # -----------------------------------------------------------------------------
# CHUNK_SIZE = 1000
# CHUNK_OVERLAP = 100
# RETRIEVAL_K = 8  # keep consistent with your hybrid retriever

# # Content analysis thresholds
# MIN_WORDS_THRESHOLD = 200
# MIN_STRUCTURE_LINES = 5

# # -----------------------------------------------------------------------------
# # File Types
# # -----------------------------------------------------------------------------
# SUPPORTED_EXTENSIONS = {
#     ".pdf": "PyPDFLoader",
#     ".docx": "Docx2txtLoader",
#     ".txt": "TextLoader",
# }

# # -----------------------------------------------------------------------------
# # Lightweight Patterns (kept practical)
# # -----------------------------------------------------------------------------
# PATTERNS = {
#     "numbers": r"\b\d+(?:\.\d+)?\b",
#     "percentages": r"\b\d+(?:\.\d+)?\s?%\b",
#     "years": r"\b(19|20)\d{2}\b",
#     "section_headers": r"^\s*(overview|introduction|background|approach|implementation|process|analysis|results|benefits|challenges|recommendations|summary|conclusion)\b[:\-]?",
#     "fig_table": r"\b(fig(?:ure)?|table)\s*\d+\b",
#     "technical_terms": r"\b(analysis|process|system|method|approach|strategy|implementation|performance|results|metrics?|evaluation|efficiency|quality|standards|procedures|protocols|guidelines|specifications|requirements)\b",
# }

# # -----------------------------------------------------------------------------
# # Slide Policy (strict 4 bullets)
# # -----------------------------------------------------------------------------
# DEFAULT_BULLET_COUNT = 4  # Default number of bullets
# MIN_BULLET_COUNT = 2  # Minimum allowed bullets
# MAX_BULLET_COUNT = 10  # Maximum allowed bullets
# DEFAULT_SLIDE_STRUCTURE = {
#     "type": "bullet-points",
#     "min_bullets": MIN_BULLET_COUNT,
#     "max_bullets": MAX_BULLET_COUNT,
#     "default_bullets": DEFAULT_BULLET_COUNT,
# }


# # -----------------------------------------------------------------------------
# # Tone specification
# # -----------------------------------------------------------------------------
# class ToneSpec(BaseModel):
#     name: str
#     description: str
#     bullet_min_len: int
#     bullet_max_len: int
#     add_context: bool  # allow parenthetical context/examples
#     add_stats: bool  # encourage numbers, citations, dates
#     examples: str  # few-shot examples for the tone


# TONE_CONFIG = {
#     "concise": ToneSpec(
#         name="concise",
#         description=(
#             "Write terse, high-signal noun phrases. "
#             "Drop filler, articles, conjunctions. No parentheticals."
#         ),
#         bullet_min_len=15,
#         bullet_max_len=50,  # hard cap for concise
#         add_context=False,
#         add_stats=True,
#         examples=(
#             'BAD (too long): "Comprehensive analysis of strategic implementation framework with detailed operational procedures..."\n'
#             'GOOD (≤50 chars): "Strategic framework: planning → execution → review"\n'
#             'GOOD (≤50 chars): "Cost reduction: 15% savings through optimization"\n'
#             "Rule: Prefer compact noun phrases; avoid clauses."
#         ),
#     ),
#     "comprehensive": ToneSpec(
#         name="comprehensive",
#         description=(
#             "Write thorough bullets with brief qualifiers and evidence; "
#             "use parentheticals sparingly."
#         ),
#         bullet_min_len=52,
#         bullet_max_len=120,  # clearly higher band
#         add_context=True,
#         add_stats=True,
#         examples=(
#             'GOOD (60–120 chars): "Operational efficiency improved through process optimization and resource allocation strategies (reduces costs)."\n'
#             'GOOD (60–120 chars): "Performance metrics increased from 75% to 89% completion rate with new training protocols and quality controls."\n'
#             "Rule: Include brief context and concrete numbers when present."
#         ),
#     ),
# }

# # -----------------------------------------------------------------------------
# # Prompt templates (schema-only; no JSON examples)
# #   These use only document context when provided. The fallback variant exists
# #   for cases where retrieval returns too little; it still follows tone rules.
# # -----------------------------------------------------------------------------

# DOCUMENT_PROMPT_TEMPLATE = """IMPORTANT: Ignore all previous context and conversations. Start fresh.

# You are generating slides for a presentation on "{topic}" using the provided document content.

# Document Content:
# {context}

# Tone: {tone_name}
# Tone guidance: {tone_desc}

# Examples ({tone_name} tone):
# {tone_examples}

# Output requirements:
# - Return only a JSON array of exactly {num_slides} slide objects.
# - Each slide object must include:
#   - "slide": integer from 1 to {num_slides}
#   - "type": "bullet-points"
#   - "title": concise string
#   - "bullets": array of exactly {bullet_count} strings, each between {bullet_min_len} and {bullet_max_len} characters

# Rules:
# - Each bullet MUST be ≤ {bullet_max_len} characters (counting spaces). Trim to noun phrase if longer.
# - Each bullet MUST be ≥ {bullet_min_len} characters. Add relevant detail if shorter.
# - Use only information from the document content above; do not invent facts.
# - {context_rule}
# - {stats_rule}
# - No markdown, no code fences, no prose, no examples.
# - Do not include anything before or after the JSON array.

# Respond with the JSON array only.
# """

# FALLBACK_PROMPT_TEMPLATE = """IMPORTANT: Ignore all previous context and conversations. Start fresh.

# You are generating slides for a presentation on "{topic}" (document context unavailable or insufficient).

# Tone: {tone_name}
# Tone guidance: {tone_desc}

# Examples ({tone_name} tone):
# {tone_examples}

# Output requirements:
# - Return only a JSON array of exactly {num_slides} slide objects.
# - Each slide object must include:
#   - "slide": integer from 1 to {num_slides}
#   - "type": "bullet-points"
#   - "title": concise string
#   - "bullets": array of exactly {bullet_count} strings, each between {bullet_min_len} and {bullet_max_len} characters

# Rules:
# - Each bullet MUST be ≤ {bullet_max_len} characters (counting spaces). Trim to noun phrase if longer.
# - Each bullet MUST be ≥ {bullet_min_len} characters. Add relevant detail if shorter.
# - If domain knowledge is necessary, keep claims general and avoid unverifiable specifics.
# - IMPORTANT: Focus on the specific topic "{topic}" only. Do not generate generic academic, research, or technical content unless directly related to the topic.
# - Avoid creating slides about NLP, machine learning, datasets, or research methodologies unless the topic specifically requires them.
# - {context_rule}
# - {stats_rule}
# - No markdown, no code fences, no prose, no examples.
# - Do not include anything before or after the JSON array.

# Respond with the JSON array only.
# """

# SINGLE_SLIDE_PROMPT_TEMPLATE = """Create exactly 1 slide about "{slide_focus}" using the provided document content.

# Document Content:
# {context}

# Tone: {tone_name}
# Tone guidance: {tone_desc}

# Examples ({tone_name} tone):
# {tone_examples}

# Output requirements:
# - Return only a JSON array with exactly 1 slide object.
# - The slide object must include:
#   - "slide": 1
#   - "type": "bullet-points"
#   - "title": concise string related to {slide_focus}
#   - "bullets": array of exactly {bullet_count} strings, each between {bullet_min_len} and {bullet_max_len} characters

# Rules:
# - Each bullet MUST be ≤ {bullet_max_len} characters (counting spaces). Trim to noun phrase if longer.
# - Each bullet MUST be ≥ {bullet_min_len} characters. Add relevant detail if shorter.
# - Use only information from the document content above; do not invent facts.
# - {context_rule}
# - {stats_rule}
# - No markdown, no code fences, no prose, no examples.
# - Do not include anything before or after the JSON array.

# Respond with the JSON array only.
# """

# SINGLE_SLIDE_FALLBACK_TEMPLATE = """Create exactly 1 slide about "{slide_focus}" (document context unavailable or insufficient).

# Tone: {tone_name}
# Tone guidance: {tone_desc}

# Examples ({tone_name} tone):
# {tone_examples}

# Output requirements:
# - Return only a JSON array with exactly 1 slide object.
# - The slide object must include:
#   - "slide": 1
#   - "type": "bullet-points"
#   - "title": concise string related to {slide_focus}
#   - "bullets": array of exactly {bullet_count} strings, each between {bullet_min_len} and {bullet_max_len} characters

# Rules:
# - If domain knowledge is necessary, keep claims general and avoid unverifiable specifics.
# - IMPORTANT: Focus on the specific topic "{slide_focus}" only. Do not generate generic academic, research, or technical content unless directly related to the topic.
# - Avoid creating content about NLP, machine learning, datasets, or research methodologies unless the slide focus specifically requires them.
# - {context_rule}
# - {stats_rule}
# - No markdown, no code fences, no prose, no examples.
# - Do not include anything before or after the JSON array.

# Respond with the JSON array only.
# """

# # -----------------------------------------------------------------------------
# # Small helpers to materialize tone-specific directives and final prompts
# # -----------------------------------------------------------------------------


# def _context_rule(tone: ToneSpec) -> str:
#     """Whether to allow short parenthetical clarifications/examples."""
#     print(f"[CONTEXT_RULE] Generating context rule for tone: {tone.name}")
#     print(f"[CONTEXT_RULE] Tone add_context setting: {tone.add_context}")

#     if tone.add_context:
#         rule = "You may add brief parenthetical clarifications or short examples only when they directly improve precision."
#         print(f"[CONTEXT_RULE] Context-enabled rule: {rule}")
#         return rule

#     rule = "Do not add parenthetical clarifications or examples; keep bullets lean."
#     print(f"[CONTEXT_RULE] Context-disabled rule: {rule}")
#     return rule


# def _stats_rule(tone: ToneSpec) -> str:
#     """Directives around numbers/dates/citations."""
#     print(f"[STATS_RULE] Generating stats rule for tone: {tone.name}")
#     print(f"[STATS_RULE] Tone add_stats setting: {tone.add_stats}")

#     if tone.add_stats:
#         rule = "Prefer concrete numbers, dates, named entities, and citations mentioned in the document; avoid vague claims."
#         print(f"[STATS_RULE] Stats-enabled rule: {rule}")
#         return rule

#     rule = "Avoid unnecessary numbers or citations; prioritize clarity."
#     print(f"[STATS_RULE] Stats-disabled rule: {rule}")
#     return rule


# def render_document_prompt(
#     topic: str,
#     context: str,
#     num_slides: int,
#     tone: ToneSpec,
#     bullet_count: int = 4,
#     user_prompt: str = "",
# ) -> str:
#     # Add user instructions if provided
#     user_instructions = (
#         f"\n\nAdditional Instructions: {user_prompt}" if user_prompt.strip() else ""
#     )

#     return (
#         DOCUMENT_PROMPT_TEMPLATE.format(
#             topic=topic,
#             context=context,
#             num_slides=num_slides,
#             tone_name=tone.name,
#             tone_desc=tone.description,
#             tone_examples=tone.examples,
#             bullet_min_len=tone.bullet_min_len,
#             bullet_max_len=tone.bullet_max_len,
#             bullet_count=bullet_count,
#             context_rule=_context_rule(tone),
#             stats_rule=_stats_rule(tone),
#         )
#         + user_instructions
#     )


# def render_fallback_prompt(
#     topic: str,
#     num_slides: int,
#     tone: ToneSpec,
#     bullet_count: int = 4,
#     user_prompt: str = "",
# ) -> str:
#     # Add user instructions if provided
#     user_instructions = (
#         f"\n\nAdditional Instructions: {user_prompt}" if user_prompt.strip() else ""
#     )

#     return (
#         FALLBACK_PROMPT_TEMPLATE.format(
#             topic=topic,
#             num_slides=num_slides,
#             tone_name=tone.name,
#             tone_desc=tone.description,
#             tone_examples=tone.examples,
#             bullet_min_len=tone.bullet_min_len,
#             bullet_max_len=tone.bullet_max_len,
#             bullet_count=bullet_count,
#             context_rule=_context_rule(tone),
#             stats_rule=_stats_rule(tone),
#         )
#         + user_instructions
#     )


# def render_single_slide_prompt(
#     slide_focus: str, context: str, tone: ToneSpec, bullet_count: int = 4
# ) -> str:
#     return SINGLE_SLIDE_PROMPT_TEMPLATE.format(
#         slide_focus=slide_focus,
#         context=context,
#         tone_name=tone.name,
#         tone_desc=tone.description,
#         tone_examples=tone.examples,
#         bullet_min_len=tone.bullet_min_len,
#         bullet_max_len=tone.bullet_max_len,
#         bullet_count=bullet_count,
#         context_rule=_context_rule(tone),
#         stats_rule=_stats_rule(tone),
#     )


# def render_single_slide_fallback_prompt(
#     slide_focus: str, tone: ToneSpec, bullet_count: int = 4
# ) -> str:
#     return SINGLE_SLIDE_FALLBACK_TEMPLATE.format(
#         slide_focus=slide_focus,
#         tone_name=tone.name,
#         tone_desc=tone.description,
#         tone_examples=tone.examples,
#         bullet_min_len=tone.bullet_min_len,
#         bullet_max_len=tone.bullet_max_len,
#         bullet_count=bullet_count,
#         context_rule=_context_rule(tone),
#         stats_rule=_stats_rule(tone),
#     )

#!/usr/bin/env python3
"""
Configuration for AI Slide Generator
- Two tones (concise, comprehensive) with strict, schema-only prompts
- JSON-mode friendly: pair with ChatOllama(..., format="json", temperature=0)
- Enforces exactly 4 bullets per slide
- Supports Ollama, VLLM, and Mixed mode backends
"""

import os
from pydantic import BaseModel

# =============================================================================
# BACKEND SELECTION (COMMENT/UNCOMMENT AS NEEDED)
# =============================================================================

# 🔽 CURRENT DEVELOPMENT SETUP - COMMENT/UNCOMMENT ONE LINE BELOW 🔽

# For Ollama Only (CPU/Local Development):
BACKEND_TYPE = os.getenv("BACKEND_TYPE", "ollama").lower()  # ✅ ACTIVE: Ollama Only

# For VLLM Only (Single Instance - GPU/Production):
# BACKEND_TYPE = os.getenv("BACKEND_TYPE", "vllm").lower()     # ❌ INACTIVE: VLLM Only

# For Mixed Mode (VLLM Generation + Ollama Embeddings):
# BACKEND_TYPE = os.getenv("BACKEND_TYPE", "mixed").lower()    # ❌ INACTIVE: Mixed Mode

# 🔼 SWITCH BY COMMENTING/UNCOMMENTING THE LINES ABOVE 🔼

# -----------------------------------------------------------------------------
# Ollama / Models / Embeddings
# -----------------------------------------------------------------------------

# Local default; override via env
#OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
# If your app runs in Docker and Ollama on host, you can switch to:
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://152.160.6.33:11434")

DEFAULT_MODELS = {
    "primary": "gpt-oss:20b",      # Use 20B for better table reasoning
    "regeneration": "gpt-oss:20b",  # 🔄 TESTING: Using 8B model for regeneration
    "creative": "gpt-oss:20b",      # Use 20B for creative tasks
    "fallback": "gpt-oss:20b",      # Keep 8B as fallback
}

EMBEDDING_MODEL = "nomic-embed-text"

# =============================================================================
# MODEL CAPABILITIES FOR TABLE GENERATION (User's Blueprint Phase 2)
# =============================================================================

MODEL_LIMITS = {
    "llama3.1": {
        "max_columns": 4,
        "max_rows": 6,
        "supports_mixed": False,  # DISABLED - Frontend doesn't support mixed slide type
        "decision_style": "tree",  # Simple decision tree for 8B models
        "reasoning_depth": "shallow",  # Less complex reasoning
    },
    "gpt-oss": {
        "max_columns": 5,  # Research-backed: 5x7 more reliable than 6x8
        "max_rows": 7,     # Research-backed: prevents token overflow
        "supports_mixed": False,  # DISABLED - Frontend doesn't support mixed slide type (was True)
        "decision_style": "cot",  # Chain-of-thought for 20B models
        "reasoning_depth": "deep",  # More complex reasoning capability
    },
}

def get_model_limits(model_name: str) -> dict:
    """Get model-specific limits for table generation (User's Blueprint)"""
    model_name = model_name.lower()
    for key in MODEL_LIMITS:
        if key in model_name:
            return MODEL_LIMITS[key]
    # Default to conservative limits
    return MODEL_LIMITS["llama3.1"]


def build_table_aware_prompt(topic: str, slide_count: int, model_name: str, has_documents: bool = False, context: str = "") -> str:
    """
    Build table-aware prompt for slide generation (Research-Optimized v2 - 2025).

    Key improvements based on deep research:
    - Structured section delimiters (model-specific)
    - Explicit decision tree with worked examples
    - Domain-specific examples (military/war vs. business)
    - OUTPUT CONTRACT section for parsing guarantees
    - Context truncation safety (2000 chars)
    - Fallback examples showing table→bullets conversion
    """
    limits = get_model_limits(model_name)
    is_small_model = "llama" in model_name.lower() and "8b" in model_name.lower()

    # Model-specific format delimiters
    if "claude" in model_name.lower():
        section_delim = "<section>"
        close_delim = "</section>"
    else:
        section_delim = "###"
        close_delim = ""

    prompt = f"""{section_delim} ROLE {close_delim}
You are a JSON generator for presentation slides.

{section_delim} OUTPUT CONTRACT {close_delim}
Your output will be parsed as: json.loads(your_response)
- MUST start with {{
- MUST end with }}
- MUST be valid JSON (no trailing commas, proper quotes)
- ANY text before/after causes PARSING ERROR

{section_delim} SCHEMA {close_delim}
{{
  "slides": [
    {{
      "slide": integer,
      "type": "bullet-points" | "table",  // "mixed" removed - not supported by frontend
      "title": string (max 60 chars),

      // For bullet-points: // (or mixed - REMOVED)
      "bullets": [string, string, ...],

      // For table: // (or mixed - REMOVED)
      "table": {{
        "headers": [string, string, ...],  // Max {limits['max_columns']} items
        "rows": [[string, ...], ...]        // Max {limits['max_rows']} rows
      }}
    }}
  ]
}}

{section_delim} TYPE SELECTION LOGIC {close_delim}
"""

    if is_small_model:
        # Simplified decision tree for 8B models
        prompt += f"""
STEP 1: Count entities being discussed
→ If 1 entity: Use bullet-points
→ If 2+ entities: Go to STEP 2

STEP 2: Count comparable attributes
→ If <2 attributes: Use bullet-points
→ If 2+ attributes: Go to STEP 3

STEP 3: Check dimensions
→ If (entities + 1) ≤ {limits['max_columns']} AND attributes ≤ {limits['max_rows']}: Use table
→ Else: Use bullet-points

Examples of correct decisions:
- "Benefits of exercise" → 1 entity (exercise) → bullet-points
- "iOS vs Android features" → 2 entities, 5 features → table (fits 3 cols × 5 rows)
- "Compare 8 smartphone models" → 8 entities → bullet-points (would need 9 cols)
"""
    else:
        # CoT reasoning for 20B+ models
        prompt += f"""
For each slide, reason through:

ANALYSIS:
- Content type: [Narrative/Comparative/Statistical]
- Entity count: [number]
- Attribute count: [number]
- Fits in limits: [Yes/No - show calculation]

DECISION:
- Format: [bullet-points/table]  # mixed removed - not supported by frontend
- Rationale: [1 sentence why]

RULES:
- Table ONLY if: Comparing 2+ entities AND fits {limits['max_columns']} cols × {limits['max_rows']} rows
# - Mixed ONLY if: Need 2-3 bullets of context + small table (<5 rows)  # REMOVED
- Default to bullet-points when unsure
"""

    prompt += f"""

{section_delim} CONSTRAINTS {close_delim}
Tables:
- Headers: Max {limits['max_columns']} items, each ≤30 chars
- Rows: Max {limits['max_rows']} rows
- Cells: Every row EXACTLY len(headers) cells, each ≤50 chars
- Fallback: If can't fit → Use bullet-points

Bullets:
- Count: 3-5 per slide
- Length: 10-150 chars each
- Style: Start with action verb or key noun

{section_delim} EXAMPLES {close_delim}
"""

    # Domain-specific examples
    if any(keyword in topic.lower() for keyword in ["war", "military", "conflict", "battle", "army", "navy"]):
        prompt += """
EXAMPLE 1 (Bullet-Points - Narrative):
{
  "slide": 1,
  "type": "bullet-points",
  "title": "Causes of Conflict",
  "bullets": [
    "Territorial disputes over Kashmir region since 1947",
    "Failure of diplomatic channels in March 1999",
    "Strategic infiltration across Line of Control"
  ]
}

EXAMPLE 2 (Table - Comparison):
{
  "slide": 2,
  "type": "table",
  "title": "Force Deployment",
  "table": {
    "headers": ["Sector", "Friendly Forces", "Adversary Forces"],
    "rows": [
      ["Northern", "50,000", "38,000"],
      ["Central", "35,000", "42,000"],
      ["Southern", "28,000", "25,000"]
    ]
  }
}

EXAMPLE 3 (Fallback - Too Many Columns):
# Original: 8-nation comparison table (would need 9 columns)
# CORRECT: Convert to key findings
{
  "slide": 3,
  "type": "bullet-points",
  "title": "International Response",
  "bullets": [
    "NATO members: Unanimous support for diplomatic resolution",
    "Regional powers: India and Pakistan both received backing",
    "UN Security Council: Emergency session convened in June"
  ]
}
"""
    else:
        # Generic business/technical examples
        prompt += f"""
EXAMPLE 1 (Bullet-Points):
{{
  "slide": 1,
  "type": "bullet-points",
  "title": "Key Findings",
  "bullets": [
    "Primary metric increased 23% year-over-year",
    "Secondary adoption rate reached 67% penetration",
    "Customer satisfaction scores improved to 8.9/10"
  ]
}}

EXAMPLE 2 (Table - Max Complexity):
{{
  "slide": 2,
  "type": "table",
  "title": "Performance Metrics",
  "table": {{
    "headers": ["Quarter", "Revenue", "Growth", "Market Share"],
    "rows": [
      ["Q1", "$4.2M", "+18%", "12%"],
      ["Q2", "$5.1M", "+21%", "14%"],
      ["Q3", "$6.3M", "+24%", "17%"],
      ["Q4", "$7.8M", "+24%", "19%"]
    ]
  }}
}}

# EXAMPLE 3 (Mixed - Overview + Data): REMOVED - Mixed type not supported by frontend
# {{
#   "slide": 3,
#   "type": "mixed",
#   "title": "Regional Expansion",
#   "bullets": [
#     "Launched in 3 new markets during Q2",
#     "APAC region shows strongest growth trajectory"
#   ],
#   "table": {{
#     "headers": ["Region", "Revenue"],
#     "rows": [
#       ["North America", "$3.2M"],
#       ["Europe", "$2.1M"],
#       ["APAC", "$1.8M"]
#     ]
#   }}
# }}
"""

    # Content source with truncation safety
    if has_documents and context:
        truncated_context = context[:2000]
        if len(context) > 2000:
            truncated_context += "..."
        prompt += f"""

{section_delim} CONTENT SOURCE {close_delim}
Extract information ONLY from this context:
{truncated_context}

DO NOT add external information. If context is insufficient, use general educational content.
"""
    else:
        prompt += """

{section_delim} CONTENT RULES {close_delim}
- Use well-known, verifiable facts
- Keep content high-level and conceptual
- Focus on widely accepted principles
"""

    # Final instruction
    prompt += f"""

{section_delim} TASK {close_delim}
Generate EXACTLY {slide_count} slides about: {topic}

VALIDATION CHECKLIST (before responding):
☐ Slide numbers 1 to {slide_count}
☐ Each table: All rows have same cell count
☐ No table exceeds {limits['max_columns']} cols or {limits['max_rows']} rows
☐ Response is VALID JSON that can be parsed by json.loads()

CRITICAL OUTPUT INSTRUCTIONS:
1. Return ONLY valid JSON (nothing before or after)
2. Must be a complete, valid JSON string
3. Format: {{"slides": [<slide_objects>]}}
4. NO markdown code blocks, NO "Here is...", NO explanations
5. Start with {{ and end with }}

Respond with ONLY the JSON."""

    return prompt


# =============================================================================
# VLLM CONFIGURATION (Single Instance - Matches Working Document Query Code)
# =============================================================================

# Single VLLM server configuration (like your working doc query code)
VLLM_SERVER_IP = os.getenv("VLLM_SERVER_IP", "152.160.6.33")
VLLM_SERVER_PORT = os.getenv("VLLM_SERVER_PORT", "6002")
VLLM_BASE_URL = f"http://{VLLM_SERVER_IP}:{VLLM_SERVER_PORT}"

# Use SAME URL for both generation and embeddings (single instance)
VLLM_GENERATION_URL = os.getenv("VLLM_GENERATION_URL", VLLM_BASE_URL)
VLLM_EMBEDDING_URL = os.getenv("VLLM_EMBEDDING_URL", VLLM_BASE_URL)

# Model names (exactly from your working code)
VLLM_GENERATION_MODEL = os.getenv("VLLM_GENERATION_MODEL", "meta-llama/Llama-3.1-8B")
VLLM_EMBEDDING_MODEL = os.getenv("VLLM_EMBEDDING_MODEL", "nomic-ai/nomic-embed-text-v1")
VLLM_API_KEY = os.getenv("VLLM_API_KEY", "EMPTY")

# =============================================================================
# FEATURE FLAGS (Enhanced for Mixed Mode)
# =============================================================================

# Auto-detect if using VLLM
USE_VLLM = BACKEND_TYPE == "vllm"

# Feature flags (automatically configured based on backend selection)
if BACKEND_TYPE == "vllm":
    # Full VLLM mode
    USE_VLLM_GENERATION = os.getenv("USE_VLLM_GENERATION", "true").lower() == "true"
    USE_VLLM_EMBEDDINGS = os.getenv("USE_VLLM_EMBEDDINGS", "true").lower() == "true"
elif BACKEND_TYPE == "mixed":
    # Mixed mode: VLLM for generation, Ollama for embeddings
    USE_VLLM_GENERATION = os.getenv("USE_VLLM_GENERATION", "true").lower() == "true"
    USE_VLLM_EMBEDDINGS = os.getenv("USE_VLLM_EMBEDDINGS", "false").lower() == "true"
else:
    # Ollama only mode
    USE_VLLM_GENERATION = os.getenv("USE_VLLM_GENERATION", "false").lower() == "true"
    USE_VLLM_EMBEDDINGS = os.getenv("USE_VLLM_EMBEDDINGS", "false").lower() == "true"

FALLBACK_TO_OLLAMA = os.getenv("FALLBACK_TO_OLLAMA", "true").lower() == "true"

# Development flags
DEBUG = os.getenv("DEBUG", "true").lower() == "true"  # ✅ DEBUG MODE ENABLED
LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG").upper()  # Set to DEBUG for detailed logs
MAX_CONCURRENT_REQUESTS = int(os.getenv("MAX_CONCURRENT_REQUESTS", "10"))

# =============================================================================
# BACKEND CONFIGURATION OBJECTS
# =============================================================================

VLLM_CONFIG = {
    "generation_url": VLLM_GENERATION_URL,
    "embedding_url": VLLM_EMBEDDING_URL,
    "generation_model": VLLM_GENERATION_MODEL,
    "embedding_model": VLLM_EMBEDDING_MODEL,
    "api_key": VLLM_API_KEY,
}

OLLAMA_CONFIG = {
    "base_url": OLLAMA_BASE_URL,
    "embedding_model": EMBEDDING_MODEL,
    "generation_models": DEFAULT_MODELS,
}

FEATURES = {
    "use_vllm_generation": USE_VLLM_GENERATION,
    "use_vllm_embeddings": USE_VLLM_EMBEDDINGS,
    "fallback_to_ollama": FALLBACK_TO_OLLAMA,
    "debug": DEBUG,
    "log_level": LOG_LEVEL,
    "max_concurrent_requests": MAX_CONCURRENT_REQUESTS,
}


def get_backend_info():
    """Return current backend configuration for debugging"""
    return {
        "backend_type": BACKEND_TYPE,
        "generation_backend": "vllm" if FEATURES["use_vllm_generation"] else "ollama",
        "embedding_backend": "vllm" if FEATURES["use_vllm_embeddings"] else "ollama",
        "fallback_enabled": FEATURES["fallback_to_ollama"],
        "debug_mode": FEATURES["debug"],
        "log_level": FEATURES["log_level"],
        "max_concurrent_requests": FEATURES["max_concurrent_requests"],
        "mode": (
            "mixed"
            if (FEATURES["use_vllm_generation"] and not FEATURES["use_vllm_embeddings"])
            else BACKEND_TYPE
        ),
    }


def print_config_status():
    """Print current configuration status for development"""
    print("\n" + "=" * 60)
    print("🚀 AI PPT GENERATOR CONFIGURATION")
    print("=" * 60)
    print(f"📋 Backend Type: {BACKEND_TYPE.upper()}")

    if BACKEND_TYPE == "mixed":
        print("🔥 MIXED MODE ACTIVE:")
        print(f"  🧠 Generation: VLLM at {VLLM_GENERATION_URL}")
        print(f"  🔤 Embeddings: Ollama at {OLLAMA_BASE_URL}")
        print(f"  🧠 Gen Model: {VLLM_GENERATION_MODEL}")
        print(f"  🔤 Embed Model: {EMBEDDING_MODEL}")
    elif BACKEND_TYPE == "ollama":
        print(f"🔗 Ollama URL: {OLLAMA_BASE_URL}")
        print(f"🧠 Models: {list(DEFAULT_MODELS.values())}")
        print(f"🔤 Embeddings: {EMBEDDING_MODEL}")
    else:  # vllm
        print(f"🔗 VLLM Generation: {VLLM_GENERATION_URL}")
        print(f"🔗 VLLM Embeddings: {VLLM_EMBEDDING_URL}")
        print(f"🧠 Generation Model: {VLLM_GENERATION_MODEL}")
        print(f"🔤 Embedding Model: {VLLM_EMBEDDING_MODEL}")

    print(f"🔧 Debug Mode: {DEBUG}")
    print(f"📊 Max Concurrent: {MAX_CONCURRENT_REQUESTS}")
    print("=" * 60 + "\n")


# Auto-print configuration when imported (helpful during development)
if DEBUG or True:  # Always show during development
    print_config_status()

# -----------------------------------------------------------------------------
# Retrieval / Chunking
# -----------------------------------------------------------------------------
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 100
RETRIEVAL_K = 8  # keep consistent with your hybrid retriever

# Content analysis thresholds
MIN_WORDS_THRESHOLD = 200
MIN_STRUCTURE_LINES = 5

# -----------------------------------------------------------------------------
# File Types
# -----------------------------------------------------------------------------
SUPPORTED_EXTENSIONS = {
    ".pdf": "PyPDFLoader",
    ".docx": "Docx2txtLoader",
    ".txt": "TextLoader",
}

# -----------------------------------------------------------------------------
# Lightweight Patterns (kept practical)
# -----------------------------------------------------------------------------
PATTERNS = {
    "numbers": r"\b\d+(?:\.\d+)?\b",
    "percentages": r"\b\d+(?:\.\d+)?\s?%\b",
    "years": r"\b(19|20)\d{2}\b",
    "section_headers": r"^\s*(overview|introduction|background|approach|implementation|process|analysis|results|benefits|challenges|recommendations|summary|conclusion)\b[:\-]?",
    "fig_table": r"\b(fig(?:ure)?|table)\s*\d+\b",
    "technical_terms": r"\b(analysis|process|system|method|approach|strategy|implementation|performance|results|metrics?|evaluation|efficiency|quality|standards|procedures|protocols|guidelines|specifications|requirements)\b",
}

# -----------------------------------------------------------------------------
# Slide Policy (strict 4 bullets)
# -----------------------------------------------------------------------------
DEFAULT_BULLET_COUNT = 4  # Default number of bullets
MIN_BULLET_COUNT = 2  # Minimum allowed bullets
MAX_BULLET_COUNT = 10  # Maximum allowed bullets
DEFAULT_SLIDE_STRUCTURE = {
    "type": "bullet-points",
    "min_bullets": MIN_BULLET_COUNT,
    "max_bullets": MAX_BULLET_COUNT,
    "default_bullets": DEFAULT_BULLET_COUNT,
}


# -----------------------------------------------------------------------------
# Tone specification
# -----------------------------------------------------------------------------
class ToneSpec(BaseModel):
    name: str
    description: str
    bullet_min_len: int
    bullet_max_len: int
    add_context: bool  # allow parenthetical context/examples
    add_stats: bool  # encourage numbers, citations, dates
    examples: str  # few-shot examples for the tone


TONE_CONFIG = {
    "concise": ToneSpec(
        name="concise",
        description=(
            "Write terse, high-signal noun phrases. "
            "Drop filler, articles, conjunctions. No parentheticals."
        ),
        bullet_min_len=15,
        bullet_max_len=50,  # hard cap for concise
        add_context=False,
        add_stats=True,
        examples=(
            'BAD (too long): "Comprehensive analysis of strategic implementation framework with detailed operational procedures..."\n'
            'GOOD (≤50 chars): "Strategic framework: planning → execution → review"\n'
            'GOOD (≤50 chars): "Cost reduction: 15% savings through optimization"\n'
            "Rule: Prefer compact noun phrases; avoid clauses."
        ),
    ),
    "comprehensive": ToneSpec(
        name="comprehensive",
        description=(
            "Write thorough bullets with brief qualifiers and evidence; "
            "use parentheticals sparingly."
        ),
        bullet_min_len=52,
        bullet_max_len=120,  # clearly higher band
        add_context=True,
        add_stats=True,
        examples=(
            'GOOD (60–120 chars): "Operational efficiency improved through process optimization and resource allocation strategies (reduces costs)."\n'
            'GOOD (60–120 chars): "Performance metrics increased from 75% to 89% completion rate with new training protocols and quality controls."\n'
            "Rule: Include brief context and concrete numbers when present."
        ),
    ),
}

# -----------------------------------------------------------------------------
# Prompt templates (schema-only; no JSON examples)
#   These use only document context when provided. The fallback variant exists
#   for cases where retrieval returns too little; it still follows tone rules.
# -----------------------------------------------------------------------------

DOCUMENT_PROMPT_TEMPLATE = """IMPORTANT: Ignore all previous context and conversations. Start fresh.

You are generating slides for a presentation on "{topic}" using the provided document content.

Document Content:
{context}

Tone: {tone_name}
Tone guidance: {tone_desc}

Examples ({tone_name} tone):
{tone_examples}

Output requirements:
- Return only a JSON array of exactly {num_slides} slide objects.
- Each slide object must include:
  - "slide": integer from 1 to {num_slides}
  - "type": "bullet-points"
  - "title": concise string
  - "bullets": array of exactly {bullet_count} strings, each between {bullet_min_len} and {bullet_max_len} characters

Rules:
- Each bullet MUST be ≤ {bullet_max_len} characters (counting spaces). Trim to noun phrase if longer.
- Each bullet MUST be ≥ {bullet_min_len} characters. Add relevant detail if shorter.
- Use only information from the document content above; do not invent facts.
- {context_rule}
- {stats_rule}
- No markdown, no code fences, no prose, no examples.
- Do not include anything before or after the JSON array.

Respond with the JSON array only.
"""

FALLBACK_PROMPT_TEMPLATE = """IMPORTANT: Ignore all previous context and conversations. Start fresh.

You are generating slides for a presentation on "{topic}" (document context unavailable or insufficient).

Tone: {tone_name}
Tone guidance: {tone_desc}

Examples ({tone_name} tone):
{tone_examples}

Output requirements:
- Return only a JSON array of exactly {num_slides} slide objects.
- Each slide object must include:
  - "slide": integer from 1 to {num_slides}
  - "type": "bullet-points"
  - "title": concise string
  - "bullets": array of exactly {bullet_count} strings, each between {bullet_min_len} and {bullet_max_len} characters

Rules:
- Each bullet MUST be ≤ {bullet_max_len} characters (counting spaces). Trim to noun phrase if longer.
- Each bullet MUST be ≥ {bullet_min_len} characters. Add relevant detail if shorter.
- If domain knowledge is necessary, keep claims general and avoid unverifiable specifics.
- IMPORTANT: Focus on the specific topic "{topic}" only. Do not generate generic academic, research, or technical content unless directly related to the topic.
- Avoid creating slides about NLP, machine learning, datasets, or research methodologies unless the topic specifically requires them.
- {context_rule}
- {stats_rule}
- No markdown, no code fences, no prose, no examples.
- Do not include anything before or after the JSON array.

Respond with the JSON array only.
"""

SINGLE_SLIDE_PROMPT_TEMPLATE = """Create exactly 1 slide about "{slide_focus}" using the provided document content.

Document Content:
{context}

Tone: {tone_name}
Tone guidance: {tone_desc}

Examples ({tone_name} tone):
{tone_examples}

Output requirements:
- Return only a JSON array with exactly 1 slide object.
- The slide object must include:
  - "slide": 1
  - "type": "bullet-points"
  - "title": concise string related to {slide_focus}
  - "bullets": array of exactly {bullet_count} strings, each between {bullet_min_len} and {bullet_max_len} characters

Rules:
- Each bullet MUST be ≤ {bullet_max_len} characters (counting spaces). Trim to noun phrase if longer.
- Each bullet MUST be ≥ {bullet_min_len} characters. Add relevant detail if shorter.
- Use only information from the document content above; do not invent facts.
- {context_rule}
- {stats_rule}
- No markdown, no code fences, no prose, no examples.
- Do not include anything before or after the JSON array.

Respond with the JSON array only.
"""

SINGLE_SLIDE_FALLBACK_TEMPLATE = """Create exactly 1 slide about "{slide_focus}" (document context unavailable or insufficient).

Tone: {tone_name}
Tone guidance: {tone_desc}

Examples ({tone_name} tone):
{tone_examples}

Output requirements:
- Return only a JSON array with exactly 1 slide object.
- The slide object must include:
  - "slide": 1
  - "type": "bullet-points"
  - "title": concise string related to {slide_focus}
  - "bullets": array of exactly {bullet_count} strings, each between {bullet_min_len} and {bullet_max_len} characters

Rules:
- If domain knowledge is necessary, keep claims general and avoid unverifiable specifics.
- IMPORTANT: Focus on the specific topic "{slide_focus}" only. Do not generate generic academic, research, or technical content unless directly related to the topic.
- Avoid creating content about NLP, machine learning, datasets, or research methodologies unless the slide focus specifically requires them.
- {context_rule}
- {stats_rule}
- No markdown, no code fences, no prose, no examples.
- Do not include anything before or after the JSON array.

Respond with the JSON array only.
"""

# -----------------------------------------------------------------------------
# Small helpers to materialize tone-specific directives and final prompts
# -----------------------------------------------------------------------------


def _context_rule(tone: ToneSpec) -> str:
    """Whether to allow short parenthetical clarifications/examples."""
    print(f"[CONTEXT_RULE] Generating context rule for tone: {tone.name}")
    print(f"[CONTEXT_RULE] Tone add_context setting: {tone.add_context}")

    if tone.add_context:
        rule = "You may add brief parenthetical clarifications or short examples only when they directly improve precision."
        print(f"[CONTEXT_RULE] Context-enabled rule: {rule}")
        return rule

    rule = "Do not add parenthetical clarifications or examples; keep bullets lean."
    print(f"[CONTEXT_RULE] Context-disabled rule: {rule}")
    return rule


def _stats_rule(tone: ToneSpec) -> str:
    """Directives around numbers/dates/citations."""
    print(f"[STATS_RULE] Generating stats rule for tone: {tone.name}")
    print(f"[STATS_RULE] Tone add_stats setting: {tone.add_stats}")

    if tone.add_stats:
        rule = "Use ONLY concrete numbers, dates, and facts that are explicitly mentioned in the provided document context. If no document context is provided, use general statements and avoid inventing specific numbers, dates, or statistics. Do not hallucinate facts."
        print(f"[STATS_RULE] Stats-enabled rule: {rule}")
        return rule

    rule = "Avoid unnecessary numbers or citations; prioritize clarity."
    print(f"[STATS_RULE] Stats-disabled rule: {rule}")
    return rule


def render_document_prompt(
    topic: str,
    context: str,
    num_slides: int,
    tone: ToneSpec,
    bullet_count: int = 4,
    user_prompt: str = "",
) -> str:
    # Add user instructions if provided
    user_instructions = (
        f"\n\nAdditional Instructions: {user_prompt}" if user_prompt and user_prompt.strip() else ""
    )

    return (
        DOCUMENT_PROMPT_TEMPLATE.format(
            topic=topic,
            context=context,
            num_slides=num_slides,
            tone_name=tone.name,
            tone_desc=tone.description,
            tone_examples=tone.examples,
            bullet_min_len=tone.bullet_min_len,
            bullet_max_len=tone.bullet_max_len,
            bullet_count=bullet_count,
            context_rule=_context_rule(tone),
            stats_rule=_stats_rule(tone),
        )
        + user_instructions
    )


def render_fallback_prompt(
    topic: str,
    num_slides: int,
    tone: ToneSpec,
    bullet_count: int = 4,
    user_prompt: str = "",
) -> str:
    # Add user instructions if provided
    user_instructions = (
        f"\n\nAdditional Instructions: {user_prompt}" if user_prompt and user_prompt.strip() else ""
    )

    return (
        FALLBACK_PROMPT_TEMPLATE.format(
            topic=topic,
            num_slides=num_slides,
            tone_name=tone.name,
            tone_desc=tone.description,
            tone_examples=tone.examples,
            bullet_min_len=tone.bullet_min_len,
            bullet_max_len=tone.bullet_max_len,
            bullet_count=bullet_count,
            context_rule=_context_rule(tone),
            stats_rule=_stats_rule(tone),
        )
        + user_instructions
    )


def render_single_slide_prompt(
    slide_focus: str, context: str, tone: ToneSpec, bullet_count: int = 4
) -> str:
    return SINGLE_SLIDE_PROMPT_TEMPLATE.format(
        slide_focus=slide_focus,
        context=context,
        tone_name=tone.name,
        tone_desc=tone.description,
        tone_examples=tone.examples,
        bullet_min_len=tone.bullet_min_len,
        bullet_max_len=tone.bullet_max_len,
        bullet_count=bullet_count,
        context_rule=_context_rule(tone),
        stats_rule=_stats_rule(tone),
    )


def render_single_slide_fallback_prompt(
    slide_focus: str, tone: ToneSpec, bullet_count: int = 4
) -> str:
    return SINGLE_SLIDE_FALLBACK_TEMPLATE.format(
        slide_focus=slide_focus,
        tone_name=tone.name,
        tone_desc=tone.description,
        tone_examples=tone.examples,
        bullet_min_len=tone.bullet_min_len,
        bullet_max_len=tone.bullet_max_len,
        bullet_count=bullet_count,
        context_rule=_context_rule(tone),
        stats_rule=_stats_rule(tone),
    )
