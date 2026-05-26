"""
Agent 3 (Medical): SQL Generator — Medical-Domain Adaptive Prompting.

Production v3 — unified schema rewrite:
  - PostgreSQL syntax (ILIKE, EXTRACT, CAST)
  - Table: admissions_v2 (1.65M rows)
  - Disease columns: diagnosis_code1d, disease_standard_name, icd_chapter
  - NO icd_remarks_d / icd_remarks_a (columns do NOT exist)
  - Smart default filters with override detection
  - {business_context} in ALL prompts
  - 40+ disease terms in skeleton selector
  - NEWBORN_ANALYSIS + MEDICAL_BOARD skeletons

Reuses: core.column_sanitizer.build_column_dictionary (domain-agnostic)
        models.llm_manager (domain-agnostic)
"""
import re
import time
import logging

from config import MedicalConfig as Config
from models.llm_manager import llm_manager
from core.column_sanitizer import build_column_dictionary

logger = logging.getLogger("medical.agent3_generator")


# ══════════════════════════════════════════════════════════════
# DEFAULT FILTER INJECTION — smart context-aware defaults
# ══════════════════════════════════════════════════════════════
DEFAULT_FILTER_INSTRUCTION = """### Default Filters (CRITICAL — read carefully)
By default, queries are about servicemen with FRESH admissions who are SELF (not dependents):
  - admsn_type = 'FRESH' AND relation = 'SELF'
  (NO category filter by default — include all categories: OR, JCO, OFFICER, etc.)

*** CATEGORY FILTER — ONLY when user explicitly asks: ***
  - "officers" → category = 'OFFICER'
  - "JCOs" → category = 'JCO'
  - "cadets" → category = 'CADET'
  - "recruits" → category = 'RECRUIT'
  - "MNS" → category = 'MNS'
  - "civilians" → category = 'CIVIL'
  - "other ranks" / "jawans" / "regular" → category = 'OR'
  - If user does NOT mention any category, do NOT add a category filter.

*** OVERRIDE RULES — skip defaults when user explicitly mentions: ***
  - Skip relation='SELF' if: dependent, family, wife, son, daughter, mother, father,
    newborn, baby, infant, child, pregnancy, delivery, caesarean
    (for dependents use: relation = 'DEPENDENTS' or relationship ILIKE '%WIFEOF%' etc.)
  - Skip admsn_type='FRESH' if: transfer, readmitted, found dead, medical board,
    recat, review, referred, relapse
  - If user mentions "all" admissions, skip ALL defaults.

*** CRITICAL SQL RULES — MUST FOLLOW: ***
  - NEVER nest aggregate functions: NO AVG(SUM(...)), NO SUM(AVG(...)), NO MAX(COUNT(...))
  - NEVER use SUM/AVG on TEXT or TIMESTAMP columns (admsn_date, dschrg_date are TIMESTAMP)
  - For year filtering use: data_year = 2023 (INTEGER column, not a date extraction)
  - For rates: ROUND(CAST(SUM(CASE WHEN cond THEN 1 ELSE 0 END) AS numeric) * 100.0 / NULLIF(COUNT(*), 0), 2)
  - LIMIT must always be a NUMBER (e.g. LIMIT 10), never a word or abbreviation
  - DISEASE COLUMNS (all 3 exist, use the right one):
    * 'diagnosis' = high-level disease group (e.g. 'Diseases of Eye & Adnexa')
    * 'disease_standard_name' = standardized disease name (e.g. 'ESSENTIAL HYPERTENSION')
    * 'diagnosis_code1d' = ICD-10 code (e.g. 'I10', 'B50.9')
  - The columns 'icd_remarks_d' and 'icd_remarks_a' do NOT exist.
  - If using ORDER BY with an aggregate (COUNT, SUM, AVG), MUST also have GROUP BY.
"""


# ══════════════════════════════════════════════════════════════
# EASY Prompt — simple counts, filters, lookups
# ══════════════════════════════════════════════════════════════
EASY_PROMPT = """### Task
Generate a single PostgreSQL SELECT query to answer the question.
Output ONLY the SQL. No explanation. No markdown.

### Database Schema
-- PRIMARY table: admissions_v2 (1.65M military hospital records, 2021-2024)
{schema_ddl}

{column_dictionary}

### Question
{resolved_question}

{business_context}

""" + DEFAULT_FILTER_INSTRUCTION + """
### Rules
- PRIMARY table is: admissions_v2. Use it for all queries.
- ONLY use column names listed in the COLUMN DICTIONARY above — never invent columns.
- PostgreSQL syntax: ILIKE (case-insensitive), LIMIT N.
- LIMIT to {limit} unless the question asks for all rows or an aggregate.
- For diagnosis queries: use diagnosis_code1d LIKE 'CODE%' OR icd_chapter = 'X' OR disease_standard_name ILIKE '%term%'.
- data_year column = source file year (2021-2024). Use for year comparisons.

### REMINDER — EXACT column names: {column_name_list}

### SQL
SELECT"""


# ══════════════════════════════════════════════════════════════
# MEDIUM Prompt — GROUP BY, aggregation, JOIN
# ══════════════════════════════════════════════════════════════
MEDIUM_PROMPT = """### Task
Generate a single PostgreSQL SELECT query to answer the question.
Output ONLY the SQL. No explanation. No markdown.

### Database Schema
-- PRIMARY table: admissions_v2 (1.65M military hospital records, 2021-2024)
-- Any column NOT listed below does NOT exist. Do NOT invent columns.
{schema_ddl}

{column_dictionary}

### Question
{resolved_question}

### Pre-Analysis
Target columns: {target_columns}
Intent: {intent_types}
Output type: {output_type}
{business_context}

### SQL Pattern to Follow
{sql_skeleton}

""" + DEFAULT_FILTER_INSTRUCTION + """
### Rules
1. PRIMARY table is: admissions_v2. Use this in FROM.
2. ONLY use column names from the COLUMN DICTIONARY. Copy-paste exactly.
3. PostgreSQL syntax: ILIKE (case-insensitive), LIMIT N.
4. LIMIT to {limit} unless the question asks for all rows or aggregation.
5. If output type is ROWS, use SELECT * or SELECT column_list. Do NOT return AVG/COUNT alone.
6. For DIAGNOSIS queries, use the most appropriate approach:
   - icd_chapter = 'X' for general disease category (heart=I, mental=F, respiratory=J, etc.)
   - diagnosis_code1d LIKE 'CODE%' for specific diseases (hypertension=I10%, diabetes=E11%, etc.)
   - disease_standard_name ILIKE '%KEYWORD%' as fallback when ICD code is unclear
7. data_year = source file year (2021/2022/2023/2024). Use for year-over-year.
8. For mortality: is_death = 1 covers both DEATH and FOUNDDEAD disposals.
9. For rates/percentages: CAST(SUM(CASE WHEN condition THEN 1 ELSE 0 END) AS numeric) * 100.0 / COUNT(*)

### REMINDER — EXACT column names: {column_name_list}

### SQL
SELECT"""


# ══════════════════════════════════════════════════════════════
# HARD Prompt — complex JOINs, subqueries, rates
# ══════════════════════════════════════════════════════════════
HARD_PROMPT = """### Task
Generate a single PostgreSQL SELECT query to answer the question.
Output ONLY the SQL. No explanation. No markdown.

### Database Schema
-- *** PRIMARY table: admissions_v2 (1.65M rows, 71 columns) ***
-- *** ONLY columns listed in the COLUMN DICTIONARY below exist ***
{schema_ddl}

{column_dictionary}

### Real Data Sample (study the data types and value ranges)
{sample_rows}

### Question
{resolved_question}
Original query: "{original_query}"
Output type required: {output_type}

### Step-by-Step Reasoning (from pre-analysis)
{reasoning}

### Pre-Identified Structure
Target columns: {target_columns}
Filter conditions: {filter_conditions}
Aggregation: {aggregation}
Group by: {group_by}
Order by: {order_by}
Limit: {limit}

### Business Context
{business_context}

### SQL Pattern to Follow
{sql_skeleton}

### Experience Hints (consider these patterns from past queries — use your judgment)
{rlaif_rules}

""" + DEFAULT_FILTER_INSTRUCTION + """
### Critical Rules
1. *** TABLE NAME IS: admissions_v2 *** — use this EXACT name in FROM and ALL subqueries.
2. ONLY use column names from the COLUMN DICTIONARY. Copy-paste EXACTLY as spelled.
3. PostgreSQL syntax ONLY: ILIKE (case-insensitive), LIMIT N (not TOP N), EXTRACT(YEAR FROM ...).
4. COLUMN CONSISTENCY: If outer WHERE uses column X, subquery AVG/MIN/MAX MUST use SAME column X.
5. NO HALLUCINATED TIME FILTERS: Do NOT add date filters UNLESS the question explicitly mentions dates/years.
6. FOR DIAGNOSIS QUERIES — use the correct approach based on specificity:
   - GENERAL disease group: icd_chapter = 'I' (for heart), 'F' (mental), 'J' (respiratory), etc.
   - SPECIFIC disease: diagnosis_code1d LIKE 'I10%' (hypertension), 'A90%' (dengue), etc.
   - FALLBACK: disease_standard_name ILIKE '%KEYWORD%' when ICD code is unclear.
7. FOR MORTALITY RATES:
   CAST(SUM(CASE WHEN is_death = 1 THEN 1 ELSE 0 END) AS numeric) * 100.0 / COUNT(*)
8. FOR YEAR-OVER-YEAR: GROUP BY data_year ORDER BY data_year
9. FOR HOSPITAL COMPARISON: GROUP BY medical_unit
10. FOR SOLDIER vs DEPENDENT: GROUP BY relation (values: 'SELF', 'DEPENDENTS')
11. FOR RANK ANALYSIS: Use rank_tier ('ENLISTED', 'JCO', 'OFFICER') for broad groups, rank for specific.
12. FOR LOS ANALYSIS: Use los_days for numeric, los_category for categorical grouping.
13. FOR ABOVE/BELOW AVERAGE: WHERE col > (SELECT AVG(col) FROM admissions_v2)
14. FOR PERCENTILE/TOP N%:
    WHERE col > (SELECT col FROM admissions_v2 ORDER BY col DESC LIMIT 1 OFFSET (SELECT COUNT(*)*N/100 FROM admissions_v2))

### REMINDER — EXACT column names: {column_name_list}

### SQL
SELECT"""


# ══════════════════════════════════════════════════════════════
# SQL Pattern Skeletons — Medical-domain specific (admissions_v2)
# ══════════════════════════════════════════════════════════════
SQL_SKELETONS = {
    "RANKING": """-- For "top N" / "highest" / "lowest" questions:
SELECT * FROM admissions_v2
WHERE admsn_type = 'FRESH' AND relation = 'SELF'
ORDER BY target_col DESC
LIMIT N""",

    "AGGREGATION": """-- For count/average/sum questions:
SELECT AGG_FUNCTION(target_col) FROM admissions_v2
WHERE admsn_type = 'FRESH' AND relation = 'SELF'
  AND optional_filters""",

    "YEAR_OVER_YEAR": """-- For year-on-year comparison / trends:
SELECT data_year, AGG_FUNC(target_col) as result
FROM admissions_v2
WHERE admsn_type = 'FRESH' AND relation = 'SELF'
  AND optional_filters
GROUP BY data_year
ORDER BY data_year""",

    "HOSPITAL_COMPARISON": """-- For hospital-level comparison:
SELECT medical_unit, AGG_FUNC(target_col) as result
FROM admissions_v2
WHERE admsn_type = 'FRESH' AND relation = 'SELF'
  AND optional_filters
GROUP BY medical_unit
ORDER BY result DESC
LIMIT 20""",

    "MORTALITY_RATE": """-- For mortality / death rate analysis:
SELECT group_col,
       COUNT(*) as total_admissions,
       SUM(CASE WHEN is_death = 1 THEN 1 ELSE 0 END) as deaths,
       ROUND(CAST(SUM(CASE WHEN is_death = 1 THEN 1 ELSE 0 END) AS numeric) * 100.0 / NULLIF(COUNT(*), 0), 2) as mortality_rate_pct
FROM admissions_v2
WHERE admsn_type = 'FRESH' AND relation = 'SELF'
  AND optional_filters
GROUP BY group_col
HAVING COUNT(*) >= 10
ORDER BY mortality_rate_pct DESC""",

    "LOS_ANALYSIS": """-- For length of stay analysis:
SELECT group_col,
       COUNT(*) as admissions,
       ROUND(AVG(los_days)::numeric, 1) as avg_los,
       MIN(los_days) as min_los,
       MAX(los_days) as max_los
FROM admissions_v2
WHERE los_days IS NOT NULL
  AND admsn_type = 'FRESH' AND relation = 'SELF'
  AND optional_filters
GROUP BY group_col
ORDER BY avg_los DESC""",

    "DIAGNOSIS_SEARCH": """-- For disease / diagnosis queries:
-- Use icd_chapter for general groups, diagnosis_code1d for specific diseases
-- Use disease_standard_name ILIKE as fallback (NOT 'diagnosis' — that column does not exist!)
SELECT disease_standard_name, diagnosis_code1d, COUNT(*) as cases
FROM admissions_v2
WHERE (diagnosis_code1d LIKE 'CODE%' OR icd_chapter = 'X' OR disease_standard_name ILIKE '%DISEASE_NAME%')
  AND admsn_type = 'FRESH' AND relation = 'SELF'
GROUP BY disease_standard_name, diagnosis_code1d
ORDER BY cases DESC
LIMIT 100""",

    "SOLDIER_VS_DEPENDENT": """-- For soldier vs dependent comparison:
-- NOTE: Do NOT apply relation='SELF' default — comparing both!
SELECT relation,
       COUNT(*) as total,
       AGG_FUNC(target_col) as result
FROM admissions_v2
WHERE admsn_type = 'FRESH' AND optional_filters
GROUP BY relation""",

    "SEASONAL_ANALYSIS": """-- For seasonal disease patterns:
SELECT season, COUNT(*) as admissions
FROM admissions_v2
WHERE disease_filter
  AND admsn_type = 'FRESH' AND relation = 'SELF'
GROUP BY season
ORDER BY admissions DESC""",

    "RANK_ANALYSIS": """-- For rank-based analysis:
SELECT rank_tier, COUNT(*) as total
FROM admissions_v2
WHERE relation = 'SELF' AND admsn_type = 'FRESH'
  AND optional_filters
GROUP BY rank_tier
ORDER BY total DESC""",

    "COMPARISON_VS_AVG": """-- For "higher/lower than average" questions:
SELECT group_col, AGG(target_col) as value
FROM admissions_v2
WHERE admsn_type = 'FRESH' AND relation = 'SELF'
GROUP BY group_col
HAVING AGG(target_col) > (SELECT AVG(target_col) FROM admissions_v2)
ORDER BY value DESC""",

    "TEMPORAL_MONTHLY": """-- For monthly trends:
SELECT admission_month, COUNT(*) as admissions
FROM admissions_v2
WHERE admsn_type = 'FRESH' AND relation = 'SELF'
  AND optional_filters
GROUP BY admission_month
ORDER BY admission_month""",

    "COMMAND_COMPARISON": """-- For command-level analysis:
SELECT command, COUNT(*) as total, AGG_FUNC(target_col) as result
FROM admissions_v2
WHERE admsn_type = 'FRESH' AND relation = 'SELF'
  AND optional_filters
GROUP BY command
ORDER BY result DESC""",

    "NEWBORN_ANALYSIS": """-- For newborn queries:
-- NOTE: Newborns are always dependents. Do NOT use relation='SELF'!
SELECT group_col, COUNT(*) as total
FROM admissions_v2
WHERE is_newborn = 1 AND admsn_type = 'FRESH'
  AND optional_filters
GROUP BY group_col""",

    "MEDICAL_BOARD": """-- For medical board queries:
-- NOTE: Med boards are NOT fresh admissions. Do NOT use admsn_type='FRESH'!
SELECT group_col, COUNT(*) as total
FROM admissions_v2
WHERE is_medboard = 1 AND relation = 'SELF'
  AND optional_filters
GROUP BY group_col
ORDER BY total DESC""",
}


class MedicalSQLGenerator:
    """Agent 3 (Medical): Generates SQL from structured plan using adaptive prompting."""

    def _classify_output_type(self, question: str, intent_types: list) -> str:
        """Determine if user wants ROWS, AGGREGATE, or COUNT."""
        q = question.lower()
        if any(w in q for w in ["show", "list", "display", "find", "which", "what are the"]):
            return "ROWS"
        if any(w in q for w in ["how many", "count", "total number"]):
            return "COUNT"
        if any(w in q for w in ["average", "avg", "mean", "rate", "percentage", "ratio"]):
            return "AGGREGATE"
        if "AGGREGATION" in intent_types:
            return "AGGREGATE"
        if "RANKING" in intent_types:
            return "ROWS"
        return "ROWS"

    def _select_skeleton(self, intent_types: list, question: str, semantic_hints: list = None) -> str:
        """Select best SQL skeleton based on detected intent and question patterns."""
        q = question.lower()

        # ── Check for specific medical patterns first ──
        if any(w in q for w in ["mortality", "death rate", "fatality"]):
            return SQL_SKELETONS["MORTALITY_RATE"]
        if any(w in q for w in ["length of stay", "los", "stay duration", "how long"]):
            return SQL_SKELETONS["LOS_ANALYSIS"]
        if any(w in q for w in ["year over year", "yearly", "year wise", "annual", "each year"]):
            return SQL_SKELETONS["YEAR_OVER_YEAR"]

        # ── Newborn — BEFORE soldier/dependent check ──
        if any(w in q for w in ["newborn", "baby", "neonatal", "infant", "nbb"]):
            return SQL_SKELETONS["NEWBORN_ANALYSIS"]

        # ── Medical board ──
        if any(w in q for w in ["medical board", "med board", "invalided", "invalidment", "recat"]):
            return SQL_SKELETONS["MEDICAL_BOARD"]

        if any(w in q for w in ["hospital", "medical unit", "which hospital"]):
            return SQL_SKELETONS["HOSPITAL_COMPARISON"]
        if any(w in q for w in ["soldier vs dependent", "self vs dependent", "jawan vs officer"]):
            return SQL_SKELETONS["SOLDIER_VS_DEPENDENT"]
        if any(w in q for w in ["season", "monsoon", "summer", "winter"]):
            return SQL_SKELETONS["SEASONAL_ANALYSIS"]
        if any(w in q for w in ["rank", "officer", "jco", "enlisted"]):
            return SQL_SKELETONS["RANK_ANALYSIS"]
        if any(w in q for w in ["command", "western command", "eastern"]):
            return SQL_SKELETONS["COMMAND_COMPARISON"]
        if any(w in q for w in ["month", "monthly"]):
            return SQL_SKELETONS["TEMPORAL_MONTHLY"]

        # ── Disease search — expanded 40+ terms ──
        disease_terms = [
            # Infectious
            "dengue", "malaria", "covid", "tuberculosis", "tb", "typhoid", "cholera",
            "chickenpox", "hepatitis", "diarrhoea", "diarrhea", "hiv", "viral fever",
            # Endocrine
            "diabetes", "sugar", "thyroid", "obesity",
            # Mental
            "mental", "psychiatric", "alcohol", "drinking", "depression", "anxiety",
            "ptsd", "stress", "schizophrenia", "psychosis",
            # Nervous
            "epilepsy", "seizure", "fits", "migraine", "paralysis",
            # Eye/Ear
            "cataract", "hearing loss", "deafness",
            # Circulatory
            "heart", "cardiac", "cardiovascular", "hypertension", "bp", "stroke",
            "coronary", "cad", "ihd", "dvt",
            # Respiratory
            "respiratory", "pneumonia", "asthma", "copd", "bronchitis",
            # Digestive
            "appendicitis", "hernia", "gallstone", "liver", "pancreatitis",
            "gastritis", "ulcer", "acidity", "piles",
            # Skin
            "skin", "cellulitis",
            # Musculoskeletal
            "musculoskeletal", "back pain", "ivdp", "spondylosis", "arthritis", "knee",
            # Genitourinary
            "kidney", "kidney stone", "uti", "prostate", "bph",
            # Pregnancy
            "pregnancy", "delivery", "caesarean", "c-section", "miscarriage",
            # Injury
            "injury", "fracture", "broken bone", "head injury", "snake bite",
            "burn", "heat stroke", "poisoning", "suicide",
            # Cancer
            "cancer", "tumor", "neoplasm",
            # General
            "disease", "diagnosis", "infectious",
        ]
        if any(t in q for t in disease_terms):
            return SQL_SKELETONS["DIAGNOSIS_SEARCH"]

        # ── Also check if FAISS/semantic hints suggest a disease ──
        if semantic_hints:
            hint_text = " ".join(str(h) for h in semantic_hints).lower()
            if any(kw in hint_text for kw in ["icd", "diagnosis_code", "disease_standard_name", "icd_chapter"]):
                return SQL_SKELETONS["DIAGNOSIS_SEARCH"]

        # ── Generic patterns ──
        if any(w in q for w in ["above average", "below average", "higher than average"]):
            return SQL_SKELETONS["COMPARISON_VS_AVG"]
        if "RANKING" in intent_types:
            return SQL_SKELETONS["RANKING"]
        if "AGGREGATION" in intent_types:
            return SQL_SKELETONS["AGGREGATION"]

        return "-- No specific skeleton matched, generate from query context"

    async def generate(self, original_query: str, resolved_question: str,
                       schema_ddl: str, table_name: str, enum_values: str = "",
                       reasoning: str = "", target_columns=None,
                       filter_conditions=None, aggregation=None,
                       group_by=None, order_by=None, limit=None,
                       business_hints=None, rlaif_rules=None,
                       valid_column_names=None, sample_rows=None,
                       intent_types=None, complexity: str = "EASY",
                       semantic_hints=None, column_metadata=None,
                       column_profiles=None) -> dict:
        """Generate SQL using complexity-adaptive prompting."""
        start = time.time()

        # Defaults
        intent_types = intent_types or []
        target_columns = target_columns or []
        filter_conditions = filter_conditions or []
        business_hints = business_hints or []
        valid_column_names = valid_column_names or []
        column_metadata = column_metadata or []
        column_profiles = column_profiles or {}

        # Build column dictionary
        col_dict = build_column_dictionary(column_metadata, column_profiles)

        # Detect output type
        output_type = self._classify_output_type(original_query, intent_types)
        logger.info(f"Output type: {output_type}, Complexity: {complexity}")

        # Select skeleton
        skeleton = self._select_skeleton(intent_types, original_query, semantic_hints)
        logger.debug(f"Selected skeleton: {skeleton[:80]}...")

        # Build business context
        business_context = ""
        if business_hints:
            business_context = "### Business Context\n" + "\n".join(f"- {h}" for h in business_hints)
        if enum_values:
            business_context += f"\n\nValid column values:\n{enum_values}"

        # Format sample rows
        sample_str = ""
        if sample_rows:
            sample_str = "Sample rows:\n"
            for i, row in enumerate(sample_rows[:3]):
                sample_str += f"Row {i+1}: {row}\n"

        # Column name list
        col_list = ", ".join(valid_column_names[:50]) if valid_column_names else ""

        # Default limit
        effective_limit = limit or 100

        # Select prompt template by complexity
        if complexity == "HARD":
            template = HARD_PROMPT
        elif complexity == "MEDIUM":
            template = MEDIUM_PROMPT
        else:
            template = EASY_PROMPT

        # Format prompt
        try:
            prompt = template.format(
                schema_ddl=schema_ddl,
                column_dictionary=col_dict,
                resolved_question=resolved_question,
                original_query=original_query,
                target_columns=target_columns,
                intent_types=intent_types,
                output_type=output_type,
                business_context=business_context,
                sql_skeleton=skeleton,
                reasoning=reasoning,
                filter_conditions=filter_conditions,
                aggregation=aggregation,
                group_by=group_by,
                order_by=order_by,
                limit=effective_limit,
                rlaif_rules=rlaif_rules or "None",
                sample_rows=sample_str,
                column_name_list=col_list,
                table_name=table_name,
            )
        except KeyError as e:
            logger.warning(f"Template format error: {e}")
            prompt = EASY_PROMPT.format(
                schema_ddl=schema_ddl,
                column_dictionary=col_dict,
                resolved_question=resolved_question,
                limit=effective_limit,
                column_name_list=col_list,
                table_name=table_name,
                business_context=business_context,
            )

        # Generate SQL via LLM
        logger.info(f"Calling LLM ({complexity} prompt, {len(prompt)} chars)...")
        raw_output = await llm_manager.generate_sql(
            prompt=prompt,
            temperature=Config.SQL_TEMPERATURE,
            num_ctx=Config.SQL_NUM_CTX,
        )

        # Extract SQL from response
        sql = self._extract_sql(raw_output)
        generation_time = int((time.time() - start) * 1000)

        logger.info(f"Agent 3 complete: {generation_time}ms, SQL length={len(sql)}")
        logger.debug(f"Generated SQL: {sql}")

        return {
            "sql": sql,
            "generation_time_ms": generation_time,
            "model_used": llm_manager.sql_model,
            "raw_output": raw_output,
            "prompt_used": prompt[:3000],
        }

    def _extract_sql(self, raw: str) -> str:
        """Extract clean SQL from LLM output. Fixes double-SELECT and other LLM artifacts."""
        if not raw:
            return "SELECT 'No SQL generated' AS error"

        text = raw.strip()

        # Remove markdown code blocks
        text = re.sub(r'```sql\s*', '', text)
        text = re.sub(r'```\s*', '', text)
        text = text.strip()

        # Handle prompt ending with "SELECT" — LLM may or may not echo it
        if text.upper().startswith('SELECT'):
            sql = text
        elif text.upper().startswith('WITH'):
            sql = text  # CTE — don't prepend SELECT
        else:
            sql = 'SELECT ' + text

        # ── Fix double-SELECT (critical LLM bug) ─────────────
        sql = re.sub(r'(?i)^SELECT\s+SELECT\b', 'SELECT', sql)
        # Also fix: SELECT\n  SELECT
        sql = re.sub(r'(?i)^SELECT\s*\n\s*SELECT\b', 'SELECT', sql)

        # Take only the first statement
        if ';' in sql:
            sql = sql.split(';')[0].strip()

        # Remove trailing explanations
        for marker in ['\n\n--', '-- Note:', '-- Explanation:', 'Note:',
                       'Explanation:', 'This query', 'The above']:
            if marker in sql:
                sql = sql[:sql.index(marker)].strip()

        # Remove any trailing ```
        sql = sql.replace('```', '').strip()

        # ── Fix non-numeric LIMIT values ──────────────────────
        # LLM sometimes generates LIMIT nbb, LIMIT ten, etc.
        limit_match = re.search(r'LIMIT\s+([a-zA-Z_]\w*)\s*$', sql, re.IGNORECASE)
        if limit_match:
            bad_limit = limit_match.group(1)
            logger.warning(f"Non-numeric LIMIT '{bad_limit}' detected — removing")
            sql = re.sub(r'LIMIT\s+[a-zA-Z_]\w*\s*$', 'LIMIT 100', sql, flags=re.IGNORECASE)

        # ── Fix nested aggregates: AVG(SUM(...)) → just the outer ──
        nested_agg = re.search(r'(AVG|SUM|MIN|MAX)\s*\(\s*(AVG|SUM|MIN|MAX)\s*\(', sql, re.IGNORECASE)
        if nested_agg:
            logger.warning(f"Nested aggregate detected: {nested_agg.group(0)} — flattening")
            # Remove the outer aggregate, keep the inner one
            sql = re.sub(
                r'(AVG|SUM|MIN|MAX)\s*\(\s*((?:AVG|SUM|MIN|MAX)\s*\([^)]+\))\s*\)',
                r'\2', sql, flags=re.IGNORECASE
            )

        # Final guard: ensure it starts with SELECT or WITH
        upper = sql.strip().upper()
        if not upper.startswith('SELECT') and not upper.startswith('WITH'):
            sql = 'SELECT ' + sql

        return sql.strip()
