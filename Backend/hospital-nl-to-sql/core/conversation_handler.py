"""
Conversation Handler — Intelligent Chatbot Layer for Medical NL2SQL.

DESIGN PHILOSOPHY:
  This is a PRE-FILTER layer. It runs BEFORE the SQL pipeline.
  It classifies user intent and routes accordingly:
    - GREETING     → Friendly response (no SQL)
    - HELP         → Capability list (no SQL)
    - FAREWELL     → Goodbye response (no SQL)
    - CHITCHAT     → Polite redirect to data questions (no SQL)
    - OUT_OF_SCOPE → "I can only answer military hospital data questions" (no SQL)
    - FOLLOW_UP    → Enrich with last query context, pass to SQL pipeline
    - APPRECIATION → Thank you response (no SQL)
    - DATA_QUERY   → Pass UNCHANGED to SQL pipeline

  *** CRITICAL: This layer NEVER modifies the SQL generation path. ***
  *** Data queries pass through completely untouched. ***

Session Memory:
  Stores last 3 query-response pairs per session for follow-up resolution.
  In-memory only — resets on server restart (stateless deployment).
"""
import re
import time
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("medical.conversation")


@dataclass
class ConversationTurn:
    """A single turn in the conversation."""
    query: str
    sql: str = ""
    answer: str = ""
    timestamp: float = 0.0
    columns_used: list = field(default_factory=list)
    filters_used: list = field(default_factory=list)


class SessionMemory:
    """Per-session context store. Keeps last N turns for follow-up resolution."""

    def __init__(self, max_turns: int = 5):
        self.sessions: dict[str, list[ConversationTurn]] = {}
        self.max_turns = max_turns

    def add_turn(self, session_id: str, turn: ConversationTurn):
        if session_id not in self.sessions:
            self.sessions[session_id] = []
        self.sessions[session_id].append(turn)
        # Keep only last N turns
        if len(self.sessions[session_id]) > self.max_turns:
            self.sessions[session_id] = self.sessions[session_id][-self.max_turns:]

    def get_last_turn(self, session_id: str) -> Optional[ConversationTurn]:
        turns = self.sessions.get(session_id, [])
        return turns[-1] if turns else None

    def get_history(self, session_id: str) -> list[ConversationTurn]:
        return self.sessions.get(session_id, [])

    def clear_session(self, session_id: str):
        self.sessions.pop(session_id, None)


# ══════════════════════════════════════════════════════════════
# INTENT CLASSIFICATION — Pure regex, zero LLM calls
# ══════════════════════════════════════════════════════════════

# Greeting patterns
_GREETING_PATTERNS = [
    r"^(hi|hello|hey|hola|namaste|good\s*(morning|afternoon|evening|day))[\s!.,?]*$",
    r"^(what'?s?\s*up|howdy|yo|sup|greetings)[\s!.,?]*$",
    r"^(hi\s+there|hello\s+there|hey\s+there)[\s!.,?]*$",
]

# Farewell patterns
_FAREWELL_PATTERNS = [
    r"^(bye|goodbye|see\s*you|take\s*care|good\s*night|thanks?\s*bye|cya)[\s!.,?]*$",
    r"^(that'?s?\s*all|i'?m?\s*done|nothing\s*(else|more))[\s!.,?]*$",
]

# Appreciation patterns
_APPRECIATION_PATTERNS = [
    r"^(thanks?|thank\s*you|thx|ty|great|awesome|perfect|wonderful|excellent|nice|cool)[\s!.,?]*$",
    r"^(that\s*(was\s*)?help(ful|ed)|well\s*done|good\s*job|impressive)[\s!.,?]*$",
    r"^(got\s*it|understood|makes?\s*sense|clear)[\s!.,?]*$",
]

# Help patterns
_HELP_PATTERNS = [
    r"^(help|what\s+can\s+you\s+do|what\s+are\s+your\s+capabilities)[\s!.,?]*$",
    r"^(how\s+do\s+(i|you)\s+use\s+(this|it))[\s!.,?]*$",
    r"^(what\s+(kind|type)\s+of\s+questions?\s+can\s+(i|you)\s+ask)[\s!.,?]*$",
    r"^(what\s+data\s+do\s+you\s+have|show\s+me\s+examples?)[\s!.,?]*$",
    r"^(guide|tutorial|instructions?|how\s+does\s+this\s+work)[\s!.,?]*$",
]

# Out-of-scope patterns
_OUT_OF_SCOPE_PATTERNS = [
    r"\b(weather|stock|movie|recipe|joke|news|sports?|cricket|football)\b",
    r"\b(write\s+(me\s+)?(a|an)\s+(poem|story|essay|code|email))\b",
    r"\b(translate|calculate|convert|solve)\b",
    r"\b(who\s+is|what\s+is\s+the\s+capital|where\s+is)\b(?!.*\b(hospital|admit|patient|disease|death))",
    r"\b(play|sing|draw|paint|create\s+art)\b",
]

# Follow-up indicators — suggest user is asking about the SAME topic
_FOLLOW_UP_PATTERNS = [
    r"^(and|also|what\s+about|how\s+about|same\s+for|now\s+(show|tell|do))",
    r"^(but\s+for|instead\s+of|compare\s+(with|to)|versus|vs)",
    r"^(break\s*(it)?\s*down\s*by|group\s*by|split\s*by|per\s+)",
    r"^(more\s+details?|drill\s*down|elaborate|expand)",
    r"^(what\s+if|can\s+you\s+also|additionally|furthermore)",
    r"^(show\s+(me\s+)?the\s+same\s+for|repeat\s+(that\s+)?for)",
]

# Compile all patterns
_COMPILED_GREETINGS = [re.compile(p, re.IGNORECASE) for p in _GREETING_PATTERNS]
_COMPILED_FAREWELLS = [re.compile(p, re.IGNORECASE) for p in _FAREWELL_PATTERNS]
_COMPILED_THANKS = [re.compile(p, re.IGNORECASE) for p in _APPRECIATION_PATTERNS]
_COMPILED_HELP = [re.compile(p, re.IGNORECASE) for p in _HELP_PATTERNS]
_COMPILED_OOS = [re.compile(p, re.IGNORECASE) for p in _OUT_OF_SCOPE_PATTERNS]
_COMPILED_FOLLOWUP = [re.compile(p, re.IGNORECASE) for p in _FOLLOW_UP_PATTERNS]

# Data query signals — if ANY of these are present, it's a data query (override chitchat)
_DATA_SIGNALS = [
    r"\b(how\s+many|count|total|average|avg|sum|maximum|minimum|max|min)\b",
    r"\b(show|list|find|get|display|which|what\s+is\s+the|top|bottom)\b",
    r"\b(patient|admission|hospital|disease|diagnosis|death|mortality)\b",
    r"\b(soldier|jawan|officer|dependent|army|military|rank)\b",
    r"\b(malaria|dengue|diabetes|hypertension|covid|tb|tuberculosis)\b",
    r"\b(year|month|season|2021|2022|2023|2024|trend|rate|percentage)\b",
    r"\b(los|length\s+of\s+stay|medical\s+board|newborn|pregnancy)\b",
    r"\b(icd|diagnosis|chapter|command|unit|category)\b",
    r"\b(heart|cardiac|respiratory|mental|psychiatric|cancer|fracture)\b",
    r"\b(compare|comparison|higher|lower|most|least|distribution)\b",
]
_COMPILED_DATA = [re.compile(p, re.IGNORECASE) for p in _DATA_SIGNALS]


# ══════════════════════════════════════════════════════════════
# RESPONSE TEMPLATES
# ══════════════════════════════════════════════════════════════

GREETING_RESPONSES = [
    "Hello! 👋 I'm your Military Hospital Analytics Assistant. I can help you explore admission records, disease trends, mortality rates, and much more from our 1.65 million record database.\n\nJust ask me a question like:\n• \"How many malaria cases were there in 2023?\"\n• \"Which hospital has the highest mortality rate?\"\n• \"Average length of stay for heart disease patients\"\n\nHow can I help you today?",
]

FAREWELL_RESPONSES = [
    "Goodbye! 👋 Feel free to come back anytime you need insights from the hospital data. Take care!",
]

APPRECIATION_RESPONSES = [
    "You're welcome! 😊 Feel free to ask more questions about the hospital data — I'm here to help!",
]

HELP_RESPONSE = """I'm a Military Hospital Data Analytics Assistant. Here's what I can do:

📊 **Data Queries I Handle:**
• **Counts & Totals**: "How many admissions in 2023?", "Total deaths from malaria"
• **Averages & Rates**: "Average length of stay", "Mortality rate by disease"
• **Rankings**: "Top 5 hospitals by admissions", "Most common diseases"
• **Trends**: "Year-over-year admission trends", "Monthly malaria cases"
• **Comparisons**: "Compare officers vs soldiers mortality", "LOS by age group"
• **Disease Analysis**: "Dengue cases in monsoon", "Heart disease by hospital"
• **Complex Analysis**: "Hospitals with above-average mortality", "Readmission rates"

🏥 **Data Coverage:**
• 1.65 million admission records (2021-2024)
• 71 data columns including diagnosis, demographics, outcomes
• ICD-10 disease classification
• Military-specific fields (rank, command, category)

💡 **Tips for Better Results:**
• Be specific: "malaria cases in 2023" works better than "disease cases"
• Use common abbreviations: TB, BP, LOS, OR, JCO
• Mention specific parameters: year, hospital, rank, disease name

What would you like to know?"""

OUT_OF_SCOPE_RESPONSE = "I appreciate your question, but I'm specifically designed to answer questions about **military hospital data** — admissions, diseases, mortality rates, length of stay, etc.\n\nI can't help with general knowledge, weather, calculations, or other topics. 😊\n\nTry asking something like: \"How many dengue cases were there in 2023?\" or \"What is the mortality rate for cardiac patients?\""

CHITCHAT_REDIRECT = "That's an interesting thought! However, I'm specifically trained to analyze **military hospital admission data**.\n\nI can tell you about disease trends, mortality rates, hospital comparisons, and much more from our 1.65 million records.\n\nWould you like to ask a data question? For example: \"Which hospital has the most admissions?\""


class ConversationHandler:
    """
    Pre-filter chatbot layer. Classifies intent and routes accordingly.
    Data queries pass through UNCHANGED to the SQL pipeline.
    """

    def __init__(self):
        self.session_memory = SessionMemory(max_turns=5)

    def classify_and_respond(self, query: str, session_id: str = "default") -> dict:
        """
        Classify user intent and return routing decision.

        Returns:
            {
                "intent": str,          # GREETING/HELP/FAREWELL/APPRECIATION/CHITCHAT/OUT_OF_SCOPE/FOLLOW_UP/DATA_QUERY
                "is_data_query": bool,  # True → pass to SQL pipeline
                "response": str | None, # Pre-built response for non-data intents
                "enriched_query": str,  # For FOLLOW_UP: enriched query; otherwise: original
            }
        """
        q = query.strip()
        q_lower = q.lower()

        # ── Priority 1: Check if it's clearly a data query ────
        # Data signals override everything except safety
        data_signal_count = sum(1 for p in _COMPILED_DATA if p.search(q_lower))
        if data_signal_count >= 2:
            # Strong data signal — skip all conversational checks
            logger.info(f"Intent: DATA_QUERY (strong signal: {data_signal_count} matches)")
            return {
                "intent": "DATA_QUERY",
                "is_data_query": True,
                "response": None,
                "enriched_query": q,
            }

        # ── Priority 2: Greeting ──────────────────────────────
        if any(p.match(q_lower) for p in _COMPILED_GREETINGS):
            logger.info("Intent: GREETING")
            return {
                "intent": "GREETING",
                "is_data_query": False,
                "response": GREETING_RESPONSES[0],
                "enriched_query": q,
            }

        # ── Priority 3: Farewell ──────────────────────────────
        if any(p.match(q_lower) for p in _COMPILED_FAREWELLS):
            logger.info("Intent: FAREWELL")
            return {
                "intent": "FAREWELL",
                "is_data_query": False,
                "response": FAREWELL_RESPONSES[0],
                "enriched_query": q,
            }

        # ── Priority 4: Appreciation ──────────────────────────
        if any(p.match(q_lower) for p in _COMPILED_THANKS):
            logger.info("Intent: APPRECIATION")
            return {
                "intent": "APPRECIATION",
                "is_data_query": False,
                "response": APPRECIATION_RESPONSES[0],
                "enriched_query": q,
            }

        # ── Priority 5: Help ─────────────────────────────────
        if any(p.match(q_lower) for p in _COMPILED_HELP):
            logger.info("Intent: HELP")
            return {
                "intent": "HELP",
                "is_data_query": False,
                "response": HELP_RESPONSE,
                "enriched_query": q,
            }

        # ── Priority 6: Follow-up (needs session context) ────
        if any(p.search(q_lower) for p in _COMPILED_FOLLOWUP):
            last_turn = self.session_memory.get_last_turn(session_id)
            if last_turn:
                enriched = self._resolve_follow_up(q, last_turn)
                logger.info(f"Intent: FOLLOW_UP — enriched: '{enriched[:100]}'")
                return {
                    "intent": "FOLLOW_UP",
                    "is_data_query": True,
                    "response": None,
                    "enriched_query": enriched,
                }

        # ── Priority 7: Out-of-scope ─────────────────────────
        if any(p.search(q_lower) for p in _COMPILED_OOS) and data_signal_count == 0:
            logger.info("Intent: OUT_OF_SCOPE")
            return {
                "intent": "OUT_OF_SCOPE",
                "is_data_query": False,
                "response": OUT_OF_SCOPE_RESPONSE,
                "enriched_query": q,
            }

        # ── Priority 8: Very short/ambiguous → data query ────
        # When in doubt, route to SQL pipeline. Never block a potential data query.
        if data_signal_count >= 1:
            logger.info(f"Intent: DATA_QUERY (weak signal: {data_signal_count})")
            return {
                "intent": "DATA_QUERY",
                "is_data_query": True,
                "response": None,
                "enriched_query": q,
            }

        # ── Priority 9: Very short unknown → chitchat ────────
        if len(q.split()) <= 3 and data_signal_count == 0:
            logger.info("Intent: CHITCHAT (short ambiguous)")
            return {
                "intent": "CHITCHAT",
                "is_data_query": False,
                "response": CHITCHAT_REDIRECT,
                "enriched_query": q,
            }

        # ── Default: Treat as data query (be permissive) ─────
        logger.info("Intent: DATA_QUERY (default — permissive routing)")
        return {
            "intent": "DATA_QUERY",
            "is_data_query": True,
            "response": None,
            "enriched_query": q,
        }

    def record_turn(self, session_id: str, query: str, sql: str = "",
                    answer: str = "", columns_used: list = None):
        """Record a completed turn for follow-up resolution."""
        turn = ConversationTurn(
            query=query,
            sql=sql,
            answer=answer,
            timestamp=time.time(),
            columns_used=columns_used or [],
        )
        self.session_memory.add_turn(session_id, turn)

    def _resolve_follow_up(self, query: str, last_turn: ConversationTurn) -> str:
        """
        Enrich a follow-up query with context from the last turn.

        Examples:
          Last: "How many malaria cases in 2023?"
          Follow-up: "What about 2024?" → "How many malaria cases in 2024?"
          Follow-up: "What about officers?" → "How many malaria cases for officers?"
          Follow-up: "Break it down by hospital" → "How many malaria cases in 2023 by hospital?"
        """
        q_lower = query.lower().strip()
        last_q = last_turn.query

        # "what about X?" → replace the relevant parameter in last query
        what_about = re.match(r"(?:what|how)\s+about\s+(.+?)[\s?]*$", q_lower, re.IGNORECASE)
        if what_about:
            new_param = what_about.group(1).strip()
            # Try to detect what to replace
            enriched = self._inject_parameter(last_q, new_param)
            return enriched

        # "same for X" / "show the same for X"
        same_for = re.match(r"(?:show\s+)?(?:the\s+)?same\s+(?:for|thing\s+for)\s+(.+)", q_lower, re.IGNORECASE)
        if same_for:
            new_param = same_for.group(1).strip()
            return self._inject_parameter(last_q, new_param)

        # "break it down by X" / "group by X"
        breakdown = re.match(r"(?:break\s*(?:it)?\s*down|group|split)\s*(?:by|per)\s+(.+)", q_lower, re.IGNORECASE)
        if breakdown:
            group_col = breakdown.group(1).strip()
            return f"{last_q} grouped by {group_col}"

        # "but for X" / "instead for X"
        but_for = re.match(r"(?:but|instead)\s+(?:for|of)\s+(.+)", q_lower, re.IGNORECASE)
        if but_for:
            new_param = but_for.group(1).strip()
            return self._inject_parameter(last_q, new_param)

        # "also show X" / "additionally X"
        also = re.match(r"(?:also|additionally|and\s+also)\s+(.+)", q_lower, re.IGNORECASE)
        if also:
            additional = also.group(1).strip()
            return f"{last_q} and also {additional}"

        # Generic fallback: prepend context
        return f"{last_q}. Additionally, {query}"

    def _inject_parameter(self, base_query: str, new_param: str) -> str:
        """
        Inject a new parameter into the base query intelligently.

        If new_param looks like a year, replace the year in base.
        If new_param looks like a rank/category, add it as a filter.
        Otherwise, append as additional context.
        """
        # Year replacement
        year_match = re.match(r"(\d{4})", new_param)
        if year_match:
            new_year = year_match.group(1)
            # Replace existing year
            result = re.sub(r"\b(2021|2022|2023|2024)\b", new_year, base_query)
            if result != base_query:
                return result
            return f"{base_query} in {new_year}"

        # Known entity types
        rank_terms = {"officer", "officers", "jco", "jcos", "or", "enlisted", "soldier", "soldiers"}
        relation_terms = {"dependent", "dependents", "family", "wife", "wives", "son", "daughter"}
        season_terms = {"monsoon", "summer", "winter", "spring"}

        param_lower = new_param.lower()

        if param_lower in rank_terms:
            return f"{base_query} for {new_param}"
        if param_lower in relation_terms:
            return f"{base_query} for {new_param}"
        if param_lower in season_terms:
            return f"{base_query} in {new_param} season"

        # Default: append
        return f"{base_query} for {new_param}"


# Singleton
conversation_handler = ConversationHandler()
