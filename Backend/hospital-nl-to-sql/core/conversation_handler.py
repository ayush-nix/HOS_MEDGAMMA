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

Conversation Memory:
  Uses MongoDB chat history as the primary source for follow-up resolution
  and prompt context. In-memory history is only a fallback for local/dev paths
  where Mongo is unavailable.
"""
import contextvars
import re
import time
import random
import logging
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime

logger = logging.getLogger("medical.conversation")

_ACTIVE_CONVERSATION_CONTEXT = contextvars.ContextVar(
    "active_conversation_context",
    default="",
)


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

    def get_last_n_turns(self, session_id: str, n: int = 3) -> list[ConversationTurn]:
        """Get last N turns for context injection."""
        turns = self.sessions.get(session_id, [])
        return turns[-n:] if turns else []

    def get_history(self, session_id: str) -> list[ConversationTurn]:
        return self.sessions.get(session_id, [])

    def clear_session(self, session_id: str):
        self.sessions.pop(session_id, None)

    def get_recent_context(self, session_id: str, n: int = 3) -> str:
        """
        Build a formatted context string from last N turns for prompt injection.

        Returns a string like:
            Turn 1: "How many malaria cases?" → SQL: SELECT COUNT(*)...
            Turn 2: "Break down by hospital" → SQL: SELECT medical_unit...

        Designed for token efficiency:
        - SQL truncated to 200 chars
        - Answer truncated to 150 chars
        - Returns empty string if no history (so it's safe to always call)
        """
        turns = self.get_last_n_turns(session_id, n)
        if not turns:
            return ""

        lines = []
        for i, turn in enumerate(turns, 1):
            sql_preview = turn.sql[:200] + "..." if len(turn.sql) > 200 else turn.sql
            answer_preview = turn.answer[:150] + "..." if len(turn.answer) > 150 else turn.answer
            lines.append(
                f'Turn {i}: "{turn.query}"\n'
                f'  SQL: {sql_preview}\n'
                f'  Result: {answer_preview}'
            )

        return "\n".join(lines)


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
    # Expanded coverage for 90-question test set
    r"\b(burn|burns|dog\s+bite|snake\s+bite|heat\s+stroke|cold\s+injury)\b",
    r"\b(altitude|frostbite|hypothermia|stress\s+fracture|training\s+injury)\b",
    r"\b(suicide|self\s+harm|poisoning|accident|absconded?)\b",
    r"\b(maternal|neonatal|infant|stillbirth|birth\s+weight|delivery)\b",
    r"\b(caesarean|c-section|normal\s+delivery|complication)\b",
    r"\b(communicable|lifestyle|non\s+communicable|infectious)\b",
    r"\b(transfer|readmission|readmitted|referred|invalided)\b",
    r"\b(mortality\s+rate|death\s+rate|fatality|survived|expired)\b",
    r"\b(age\s+group|religion|state|district|station|formation)\b",
    r"\b(sick\s+leave|disposal|discharge|fresh|admitted)\b",
]
_COMPILED_DATA = [re.compile(p, re.IGNORECASE) for p in _DATA_SIGNALS]


# ══════════════════════════════════════════════════════════════
# RESPONSE TEMPLATES — Warm, relatable, industry-grade chatbot UX
# ══════════════════════════════════════════════════════════════

def _time_greeting() -> str:
    """Return a time-appropriate greeting word."""
    hour = datetime.now().hour
    if hour < 12:
        return "Good morning"
    elif hour < 17:
        return "Good afternoon"
    else:
        return "Good evening"


GREETING_RESPONSES = [
    lambda: f"**{_time_greeting()}! Welcome to Ekam Analytics** 👋\n\nI'm your Military Hospital Data Assistant — I can help you explore **1.65 million admission records** across 2021–2024.\n\nJust ask me anything in plain English, like:\n• _\"How many malaria cases were there in 2023?\"_\n• _\"Show the top 5 hospitals by mortality rate\"_\n• _\"Compare heart disease admissions between officers and JCOs\"_\n\nWhat would you like to know?",

    lambda: f"**{_time_greeting()}! Ekam Analytics at your service** 🏥\n\nI'm here to help you make sense of military hospital data — admissions, diseases, mortality trends, and more.\n\nTry asking something like:\n• _\"What was the infant mortality rate in 2024?\"_\n• _\"Which command has the most heat stroke cases?\"_\n• _\"Show me a seasonal breakdown of respiratory diseases\"_\n\nGo ahead, I'm ready!",

    lambda: f"**{_time_greeting()}!** 👋 Welcome to **Ekam Analytics** — your military hospital intelligence system.\n\nI analyze **1.65M hospital records** and can answer questions about admissions, diseases, demographics, mortality, and more.\n\nSome things you can ask:\n• _\"How many deaths occurred in 2022?\"_\n• _\"Average length of stay for burn patients\"_\n• _\"Top diseases among dependents\"_\n\nWhat's on your mind?",
]

FAREWELL_RESPONSES = [
    "Glad I could help! Feel free to come back anytime you need hospital data insights. Take care! 👋",
    "Thanks for using Ekam Analytics! I'll be here whenever you need more data analysis. Goodbye! 😊",
    "Hope the analysis was useful! Come back anytime — I'm always ready to crunch the numbers. Bye! 👋",
]

APPRECIATION_RESPONSES = [
    "Happy to help! 😊 If you have more questions about the hospital data, I'm right here.",
    "Glad that was useful! Feel free to ask anything else — I love digging into the data. 📊",
    "You're welcome! If you want to explore more trends or compare different metrics, just ask away.",
]

HELP_RESPONSE = """**Here's what I can help you with!** 😊

I'm **Ekam Analytics** — I turn your plain English questions into precise database queries across **1.65 million military hospital records** (2021–2024).

📊 **What you can ask me:**

🏥 **Hospital Analysis**
  _"Which hospital had the most admissions in 2023?"_
  _"Compare mortality rates across hospitals"_

📈 **Trends & Patterns**
  _"Show the year-over-year trend for dengue cases"_
  _"Monthly breakdown of admissions in 2024"_

👥 **Demographics**
  _"How do disease patterns differ between officers and jawans?"_
  _"What's the average age of cardiac patients?"_

💊 **Disease Intelligence**
  _"Top 10 diseases by admission count"_
  _"Mortality rate for snake bite cases"_

👶 **Specialized Metrics**
  _"What is the infant mortality rate?"_
  _"Caesarean vs normal delivery ratio"_

💡 **Tips for better results:**
  • Be specific — mention the year, hospital, or disease if you can
  • I understand follow-ups — ask "what about 2024?" after a 2023 query
  • I can compare, rank, aggregate, and break down data by any dimension

Ask me anything!"""

OUT_OF_SCOPE_RESPONSE = """I appreciate the curiosity! 😊 Unfortunately, I'm specialized in **military hospital data** only — things like admissions, diseases, mortality, and demographic trends across 2021–2024.

I can't help with general knowledge, calculations, or topics outside the hospital database.

**But here's what I'm great at!** Try asking something like:
• _"What was the mortality rate for pneumonia in 2023?"_
• _"Show the top 5 commands by snake bite admissions"_
• _"How many transfer cases were there last year?"_"""

CHITCHAT_REDIRECT = """I'd love to chat, but I'm best at crunching hospital data! 😄

Try asking me something like:
• _"How many admissions happened in 2024?"_
• _"Which diseases have the highest mortality rate?"_
• _"Compare length of stay between officers and other ranks"_

I promise I'll give you a thorough answer!"""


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
        _ACTIVE_CONVERSATION_CONTEXT.set(self.get_context_for_prompt(session_id))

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
            # Pick a random greeting and call it (they're lambdas for time-awareness)
            greeting_fn = random.choice(GREETING_RESPONSES)
            return {
                "intent": "GREETING",
                "is_data_query": False,
                "response": greeting_fn(),
                "enriched_query": q,
            }

        # ── Priority 3: Farewell ──────────────────────────────
        if any(p.match(q_lower) for p in _COMPILED_FAREWELLS):
            logger.info("Intent: FAREWELL")
            return {
                "intent": "FAREWELL",
                "is_data_query": False,
                "response": random.choice(FAREWELL_RESPONSES),
                "enriched_query": q,
            }

        # ── Priority 4: Appreciation ──────────────────────────
        if any(p.match(q_lower) for p in _COMPILED_THANKS):
            logger.info("Intent: APPRECIATION")
            return {
                "intent": "APPRECIATION",
                "is_data_query": False,
                "response": random.choice(APPRECIATION_RESPONSES),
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
            last_turn = self.get_last_turn(session_id)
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

    def get_last_turn(self, session_id: str) -> Optional[ConversationTurn]:
        """Return the latest completed turn from Mongo, falling back to memory."""
        mongo_turns = self._get_mongo_recent_turns(session_id, n=1)
        if mongo_turns:
            return mongo_turns[-1]
        return self.session_memory.get_last_turn(session_id)

    def get_context_for_prompt(self, session_id: str, n: int = 3) -> str:
        """
        Get formatted conversation context for injection into Agent 1 and Agent 5 prompts.

        Returns an empty string if no prior turns exist — safe to always call.
        This method is the single entry point for all context injection.
        MongoDB is primary. In-memory history is used only when Mongo has no
        completed turns or cannot be reached.
        """
        mongo_turns = self._get_mongo_recent_turns(session_id, n=n)
        if mongo_turns:
            return self._format_turns_for_prompt(mongo_turns)
        return self.session_memory.get_recent_context(session_id, n)

    def get_active_context(self) -> str:
        """Return request-local context captured during conversation routing."""
        return _ACTIVE_CONVERSATION_CONTEXT.get()

    def _get_mongo_recent_turns(self, session_id: str, n: int = 3) -> list[ConversationTurn]:
        """Load last completed user/assistant turns from EKAM Mongo chat storage."""
        if not session_id:
            return []

        try:
            from database import mongo_client
        except Exception as e:
            logger.debug(f"Mongo context unavailable during import: {e}")
            return []

        if not mongo_client:
            return []

        try:
            messages = list(
                mongo_client.hospital_chats.chat_messages.find(
                    {"session_id": session_id}
                ).sort("timestamp", 1)
            )
        except Exception as e:
            logger.warning(f"Could not load Mongo conversation context: {e}")
            return []

        turns: list[ConversationTurn] = []
        pending_user_query = ""

        for message in messages:
            role = message.get("role")
            if role == "user":
                pending_user_query = message.get("content", "") or ""
                continue

            if role == "assistant" and pending_user_query:
                turns.append(
                    ConversationTurn(
                        query=pending_user_query,
                        sql=message.get("sql_query") or "",
                        answer=message.get("content") or "",
                        timestamp=self._timestamp_to_epoch(message.get("timestamp")),
                    )
                )
                pending_user_query = ""

        return turns[-n:] if turns else []

    def _format_turns_for_prompt(self, turns: list[ConversationTurn]) -> str:
        """Format completed turns exactly once for prompt injection."""
        lines = []
        for i, turn in enumerate(turns, 1):
            sql_preview = turn.sql[:200] + "..." if len(turn.sql) > 200 else turn.sql
            answer_preview = turn.answer[:150] + "..." if len(turn.answer) > 150 else turn.answer
            lines.append(
                f'Turn {i}: "{turn.query}"\n'
                f'  SQL: {sql_preview}\n'
                f'  Result: {answer_preview}'
            )
        return "\n".join(lines)

    @staticmethod
    def _timestamp_to_epoch(value) -> float:
        if isinstance(value, datetime):
            return value.timestamp()
        return time.time()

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
