"""
Agent 5: Answer Synthesizer — Production-grade NL response engine for Military Hospital.

DESIGN PHILOSOPHY:
  Every answer must be understandable by a non-technical decision-maker.
  - Convert raw column names to human-readable labels
  - Format medical values (ICD codes → disease names, is_death → "fatal outcome")
  - Summarize large result sets intelligently
  - Use LLM to generate well-formed natural language
  - Add actionable insights when data supports it

COLUMN HUMANIZATION:
  60+ column → label mappings for military hospital schema.
  Raw "los_days" → "Length of Stay (days)"
  Raw "is_death" → "Fatal Outcome"
  Raw "icd_chapter" → "Disease Category"
"""
import re
import logging
from config import MedicalConfig as Config
from models.llm_manager import llm_manager

logger = logging.getLogger("medical.agent5_synthesizer")


class AnswerSynthesizer:
    """Convert SQL results into clear, human-readable natural language answers."""

    SYNTHESIS_PROMPT = """You are a senior military hospital data analyst presenting findings to
a non-technical army officer. Your job: convert raw database results into a clear,
actionable natural language report.

QUESTION: {question}
SQL USED: {sql}
DATA ({row_count} rows):
{formatted_results}

FORMATTING RULES — follow these STRICTLY:
1. Write in clear, simple English. A school student should understand it.
2. NEVER show raw column names like "is_death", "los_days", "diagnosis_code1d", "icd_chapter".
   Instead say: "deaths", "length of stay", "diagnosis code", "disease category".
3. The "is_death" column: 1 = "died/fatal", 0 = "survived".
4. The "relation" column: SELF = "service members (soldiers)", DEPENDENTS = "family dependents".
5. The "category" column: OR = "other ranks (enlisted)", OFFR = "officers", JCO = "JCOs".
6. ICD chapters: I = "heart/circulatory", J = "respiratory", F = "mental health", 
   M = "musculoskeletal", A-B = "infectious", E = "metabolic/diabetes", O = "pregnancy",
   K = "digestive", S-T = "injuries", C-D = "cancers/tumors".
7. For large results (>5 rows): Summarize key findings. Highlight top/bottom entries.
   Do NOT list every single row.
8. For single values (COUNT, AVG, etc.): State the result clearly in one sentence.
9. For grouped data: Present as a clean summary with key takeaways.
10. Include ACTIONABLE INSIGHT when possible: "Disease X shows a rising trend — consider screening."
11. Keep it concise: 2-5 sentences max for simple queries, up to 8 for complex analysis.
12. Format numbers with commas: 1650000 → "1,650,000" or "1.65 million".
13. Format percentages cleanly: 0.0523 → "5.2%".
14. Capitalize proper nouns: hospital names, disease names.
15. If results seem surprising or concerning, note it diplomatically.

RESPONSE (natural language only, no SQL, no column names, no markdown code blocks):"""

    async def synthesize(self, question: str, sql: str,
                         results: dict, use_llm: bool = True) -> str:
        """Generate a natural language answer from SQL results."""
        if not results.get("success"):
            error = results.get("error", "Unknown error")
            return self._error_response(error, question)

        rows = results.get("rows", [])
        columns = results.get("columns", [])
        row_count = results.get("row_count", 0)

        if row_count == 0:
            return self._empty_result_answer(question)

        # ── Try LLM synthesis first (production mode) ─────────
        if use_llm:
            formatted = self._format_results_smart(columns, rows, max_rows=20)
            try:
                answer = await llm_manager.generate(
                    prompt=self.SYNTHESIS_PROMPT.format(
                        question=question, sql=sql,
                        row_count=row_count, formatted_results=formatted,
                    ),
                    temperature=0.15,
                    num_ctx=4096,
                )
                cleaned = self._clean_llm_response(answer)
                if cleaned and len(cleaned) > 15:
                    return cleaned
            except Exception as e:
                logger.error(f"LLM synthesis failed, using template fallback: {e}")

        # ── Fallback: Smart template (if LLM fails) ──────────
        return self._smart_answer(question, columns, rows, row_count)

    def _error_response(self, error: str, question: str) -> str:
        """Produce a user-friendly error response."""
        error_lower = str(error).lower()
        if "column" in error_lower and ("does not exist" in error_lower or "not found" in error_lower):
            return ("I couldn't process that query due to a column mismatch in the database. "
                    "Could you rephrase your question using different terms?")
        if "timeout" in error_lower:
            return ("The query took too long to execute — the dataset is very large. "
                    "Try being more specific, e.g., add a year or hospital filter.")
        if "syntax" in error_lower:
            return ("I had trouble generating the right database query for your question. "
                    "Could you rephrase it in a simpler way?")
        return ("The query encountered an issue. Please try rephrasing your question "
                "in a different way, and I'll try again!")

    def _empty_result_answer(self, question: str) -> str:
        """Produce a user-friendly response when no records match."""
        q_lower = question.lower()

        # Check for disease-specific empty results
        diseases = ["malaria", "dengue", "covid", "tuberculosis", "diabetes", "hypertension"]
        for disease in diseases:
            if disease in q_lower:
                return (f"No {disease} records were found matching your specific criteria. "
                        f"This could mean the filters are too restrictive. "
                        f"Try broadening your search — for example, remove the year filter or hospital filter.")

        return ("No records were found matching your query. "
                "Try broadening your search criteria — for example, remove date filters "
                "or use a more general disease category.")

    def _clean_llm_response(self, text: str) -> str:
        """Clean up LLM output — remove any leaked SQL/code/formatting."""
        if not text:
            return ""
        text = text.strip()
        # Remove markdown code blocks
        text = re.sub(r'```[\s\S]*?```', '', text)
        # Remove SQL fragments
        text = re.sub(r'SELECT\s+.*?FROM', '', text, flags=re.IGNORECASE | re.DOTALL)
        # Remove "Answer:" prefix if present
        text = re.sub(r'^(Answer|Response|Result|Output|Here)\s*[:\-]\s*', '', text, flags=re.IGNORECASE)
        # Clean up extra whitespace
        text = re.sub(r'\n{3,}', '\n\n', text)
        # Remove any remaining column name leaks
        text = re.sub(r'\b(is_death|los_days|diagnosis_code1d|icd_chapter|admsn_type|data_year)\b',
                      lambda m: self._humanize_column(m.group(0)), text)
        return text.strip()

    def _smart_answer(self, question: str, columns: list, rows: list,
                      row_count: int) -> str:
        """
        Template-based fallback — used when LLM is unavailable.
        Produces human-readable answers with proper medical formatting.
        """
        q_lower = question.lower()

        # ── Single aggregate value (COUNT, AVG, SUM, MAX, MIN) ──
        if row_count == 1 and len(columns) == 1:
            val = rows[0].get(columns[0], "N/A")
            col_label = self._humanize_column(columns[0])
            val_display = self._format_value(columns[0], val)
            return f"The {col_label} is **{val_display}**."

        # ── Single row, multiple columns ────────────────────────
        if row_count == 1:
            parts = []
            for col in columns[:8]:
                val = rows[0].get(col, "N/A")
                label = self._humanize_column(col)
                val_display = self._format_value(col, val)
                parts.append(f"**{label}**: {val_display}")
            return "Here's what I found:\n" + "\n".join(f"  • {p}" for p in parts)

        # ── Small grouped results (≤10 rows) ────────────────────
        if row_count <= 10:
            lines = []
            for row in rows:
                parts = []
                for col in columns:
                    val = row.get(col, "N/A")
                    label = self._humanize_column(col)
                    val_display = self._format_value(col, val)
                    parts.append(f"{label}: {val_display}")
                lines.append(" | ".join(parts))
            header = f"Found **{row_count}** results:"
            # Add contextual note for medical data
            if any(kw in q_lower for kw in ["mortality", "death", "died"]):
                header = f"📊 **Mortality Analysis** — {row_count} groups:"
            elif any(kw in q_lower for kw in ["average", "avg", "los", "stay"]):
                header = f"📊 **Length of Stay Analysis** — {row_count} groups:"
            elif any(kw in q_lower for kw in ["trend", "year", "monthly"]):
                header = f"📈 **Trend Analysis** — {row_count} data points:"
            return header + "\n" + "\n".join(f"  {i}. {l}" for i, l in enumerate(lines, 1))

        # ── Large result sets (>10 rows) ─────────────────────────
        summary = f"Found **{row_count:,}** matching records."

        # Try to find the most relevant column to highlight
        if rows:
            # Check for mortality/rate columns
            rate_col = next((c for c in columns if "rate" in c.lower() or "mortality" in c.lower()), None)
            count_col = next((c for c in columns if c.lower() in ("count", "total", "cnt", "admissions")), None)
            name_col = next((c for c in columns if c in ("medical_unit", "disease_standard_name",
                                                           "icd_chapter", "command", "rank_tier",
                                                           "age_group", "season")), None)

            highlight_col = rate_col or count_col
            if highlight_col and name_col:
                try:
                    sorted_rows = sorted(rows, key=lambda r: float(r.get(highlight_col, 0) or 0), reverse=True)
                    top3 = sorted_rows[:3]
                    highlights = []
                    for r in top3:
                        name = self._format_value(name_col, r.get(name_col, "Unknown"))
                        val = self._format_value(highlight_col, r.get(highlight_col))
                        highlights.append(f"{name} ({val})")
                    col_label = self._humanize_column(highlight_col)
                    summary += f"\n\nTop entries by {col_label}: {', '.join(highlights)}."
                except (ValueError, TypeError):
                    pass

        return summary

    def _humanize_column(self, col: str) -> str:
        """Convert column names to human-readable labels."""
        COLUMN_LABELS = {
            # ── Core identifiers ──
            "data_year": "year",
            "medical_unit": "hospital",
            "command": "command",
            "admission_month": "month",
            "admission_year": "admission year",
            "season": "season",
            "and_no": "admission number",
            "mil_hosp_id": "hospital ID",
            "mh": "hospital name",

            # ── Patient demographics ──
            "category": "category",
            "rank": "rank",
            "rank_tier": "rank group",
            "sex": "gender",
            "age_year": "age (years)",
            "age_month": "age (months)",
            "age_group": "age group",
            "relation": "patient type",
            "relationship": "relationship to servicemember",
            "name": "patient name",
            "marital_status": "marital status",
            "religion": "religion",
            "state_origin": "state of origin",
            "dist_origin": "district of origin",

            # ── Service details ──
            "persnl_no": "personal number",
            "persnl_name": "servicemember name",
            "persnl_age_year": "servicemember age",
            "persnl_sex": "servicemember gender",
            "persnl_unit": "unit",
            "persnl_unit_desc": "unit description",
            "service_years": "years of service",
            "formation": "formation",
            "arm_corps": "arm/corps",
            "station": "station",
            "area_corps": "area/corps",

            # ── Admission details ──
            "admsn_type": "admission type",
            "admission": "admission category",
            "admsn_date": "admission date",
            "dschrg_date": "discharge date",
            "los_days": "length of stay (days)",
            "los_category": "stay duration category",
            "disposal": "outcome",

            # ── Diagnosis ──
            "diagnosis": "disease group",
            "diagnosis_code1d": "ICD-10 code",
            "diagnosis_filled": "diagnosis (filled)",
            "disease_standard_name": "disease name",
            "icd_chapter": "disease category (ICD chapter)",
            "icd_chapter_name": "disease category",
            "icd_cause_code1a": "cause code (admission)",
            "icd_cause_code1d": "cause code (discharge)",
            "icd_cause_code2d": "secondary cause code",

            # ── Flags ──
            "is_death": "fatal outcome",
            "is_newborn": "newborn",
            "is_medboard": "medical board case",
            "is_self": "self (servicemember)",
            "is_transfer_in": "transfer in",
            "nbb": "newborn baby",
            "nbb_weight": "newborn weight (kg)",

            # ── Aggregates (common in results) ──
            "count": "count",
            "cnt": "count",
            "total": "total",
            "cases": "cases",
            "total_admissions": "total admissions",
            "deaths": "deaths",
            "mortality_rate_pct": "mortality rate (%)",
            "avg_los": "average length of stay",
            "min_los": "minimum stay",
            "max_los": "maximum stay",
            "admissions": "admissions",
            "result": "result",
            "value": "value",
        }
        if col.lower() in COLUMN_LABELS:
            return COLUMN_LABELS[col.lower()]
        # Fallback: replace underscores with spaces, title case
        return col.replace("_", " ").replace("pct", "%").title()

    def _format_value(self, col: str, val) -> str:
        """Format a value based on its column type for human readability."""
        if val is None or val == "N/A" or val == "":
            return "N/A"

        col_lower = col.lower()

        # Death flag → human label
        if col_lower == "is_death":
            try:
                return "Fatal" if int(val) == 1 else "Survived"
            except (TypeError, ValueError):
                return str(val)

        # Newborn flag
        if col_lower == "is_newborn":
            try:
                return "Yes" if int(val) == 1 else "No"
            except (TypeError, ValueError):
                return str(val)

        # Medical board flag
        if col_lower == "is_medboard":
            try:
                return "Yes" if int(val) == 1 else "No"
            except (TypeError, ValueError):
                return str(val)

        # Relation → human label
        if col_lower == "relation":
            return "Service Member" if str(val).upper() == "SELF" else "Family Dependent"

        # Category → human label
        if col_lower == "category":
            cat_map = {"OR": "Other Ranks", "OFFR": "Officers", "JCO": "JCOs",
                       "MNS": "Nursing Staff", "NC(E)": "Non-Combatant", "DSC": "DSC"}
            return cat_map.get(str(val).upper(), str(val))

        # ICD chapter → disease group name
        if col_lower == "icd_chapter":
            chapter_map = {
                "A": "Infectious (A)", "B": "Infectious (B)",
                "C": "Neoplasms/Cancer", "D": "Blood Disorders",
                "E": "Metabolic/Endocrine", "F": "Mental Health",
                "G": "Nervous System", "H": "Eye/Ear",
                "I": "Heart/Circulatory", "J": "Respiratory",
                "K": "Digestive", "L": "Skin",
                "M": "Musculoskeletal", "N": "Genitourinary",
                "O": "Pregnancy", "P": "Perinatal",
                "Q": "Congenital", "R": "Symptoms/Signs",
                "S": "Injuries", "T": "Injuries/Poisoning",
                "U": "Special (COVID)", "V": "External Causes",
                "W": "External Causes", "X": "External Causes",
                "Y": "External Causes", "Z": "Health Services",
            }
            return chapter_map.get(str(val).upper(), str(val))

        # Mortality rate → percentage
        if "rate" in col_lower or "pct" in col_lower or "percentage" in col_lower:
            try:
                pct = float(val)
                if pct < 1:  # Already a decimal ratio
                    return f"{pct * 100:.1f}%"
                return f"{pct:.1f}%"
            except (TypeError, ValueError):
                return str(val)

        # LOS → with unit
        if col_lower in ("los_days", "avg_los", "min_los", "max_los"):
            try:
                days = float(val)
                if days == int(days):
                    return f"{int(days)} days"
                return f"{days:.1f} days"
            except (TypeError, ValueError):
                return str(val)

        # Large numbers → formatted with commas
        try:
            fval = float(val)
            if fval == int(fval) and abs(fval) >= 1000:
                return f"{int(fval):,}"
            if fval != int(fval):
                return f"{fval:,.2f}"
        except (TypeError, ValueError):
            pass

        return str(val)

    def _format_results_smart(self, columns: list, rows: list, max_rows: int = 20) -> str:
        """Format results as a readable table for the LLM prompt, with human-friendly values."""
        if not rows:
            return "(empty result set)"

        display = rows[:max_rows]

        # Build header with human-readable column names
        header_labels = [self._humanize_column(c) for c in columns]
        lines = [" | ".join(header_labels)]
        lines.append("-" * len(lines[0]))

        for row in display:
            values = []
            for col in columns:
                raw = row.get(col, "")
                formatted = self._format_value(col, raw)
                # Truncate very long values
                if len(formatted) > 30:
                    formatted = formatted[:27] + "..."
                values.append(formatted)
            lines.append(" | ".join(values))

        if len(rows) > max_rows:
            lines.append(f"... and {len(rows) - max_rows} more rows (showing top {max_rows})")

        return "\n".join(lines)
