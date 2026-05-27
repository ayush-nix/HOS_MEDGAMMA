"""
Agent 3 (Medical): SQL Generator — Medical-Domain Adaptive Prompting.

Production v3 — unified schema rewrite:
  - PostgreSQL syntax (ILIKE, EXTRACT, CAST)
  - Table: admissions_v2 (1.65M rows)
  - Disease columns: diagnosis_code1d, disease_standard_name, icd_chapter
  - Final schema is the 65-column admissions_v2 contract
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
DEFAULT_FILTER_INSTRUCTION = """### Core SQL Rules
- Return SQL only. First token must be SELECT or WITH. No explanation.
- Default population: admsn_type = 'FRESH' AND relation = 'SELF'.
- Skip relation='SELF' for dependents/newborn/infant/maternal/pregnancy/delivery queries.
- Skip admsn_type='FRESH' for transfer/death/medical-board/invalided queries.
- Add category filter only when user explicitly asks: OFFICER/JCO/OR/CADET/RECRUIT/MNS/CIVIL.
- Use data_year for year filters. Use integer flags as = 1 or = 0.
- Disease filters: disease_standard_name ILIKE '%term%', diagnosis_code1d LIKE 'X%', or icd_chapter = 'X'.
- No nested aggregates. GROUP BY queries must select grouped columns plus aggregates.
- Demographic counts by sex/gender/male/female must use COUNT(*) with GROUP BY sex; never SUM(sex) or AVG(sex).
- Wrap OR conditions in parentheses. LIMIT must be numeric.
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
9. For rates: ROUND(CAST(SUM(CASE WHEN condition THEN 1 ELSE 0 END) AS NUMERIC) * 1000.0 / NULLIF(COUNT(*), 0), 2) — per 1000
10. Mortality: neonatal = is_death=1 AND age_composite_days < 28; infant = age_year < 1; maternal = icd_chapter='O' AND sex='F'
11. For male/female or sex-wise admission counts: SELECT sex, COUNT(*) AS admissions ... GROUP BY sex. Do not SUM or AVG sex.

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
-- *** PRIMARY table: admissions_v2 (1.65M rows, 65 columns) ***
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
-- Use disease_standard_name ILIKE for final standardized disease names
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

    "INFANT_MORTALITY": """-- Infant mortality rate: deaths of children under 1 year per 1000 live births
-- NOTE: Do NOT use relation='SELF' — infants are dependents!
SELECT data_year,
       SUM(CASE WHEN is_newborn = 1 THEN 1 ELSE 0 END) as live_births,
       SUM(CASE WHEN is_death = 1 AND age_year < 1 THEN 1 ELSE 0 END) as infant_deaths,
       ROUND(CAST(SUM(CASE WHEN is_death = 1 AND age_year < 1 THEN 1 ELSE 0 END) AS NUMERIC) * 1000.0
             / NULLIF(SUM(CASE WHEN is_newborn = 1 THEN 1 ELSE 0 END), 0), 2) as infant_mortality_rate_per_1000
FROM admissions_v2
GROUP BY data_year
ORDER BY data_year""",

    "NEONATAL_MORTALITY": """-- Neonatal mortality rate: deaths under 28 days per 1000 live births
-- NOTE: Do NOT use relation='SELF' — neonates are dependents!
SELECT data_year,
       SUM(CASE WHEN is_newborn = 1 THEN 1 ELSE 0 END) as live_births,
       SUM(CASE WHEN is_death = 1 AND age_composite_days < 28 THEN 1 ELSE 0 END) as neonatal_deaths,
       ROUND(CAST(SUM(CASE WHEN is_death = 1 AND age_composite_days < 28 THEN 1 ELSE 0 END) AS NUMERIC) * 1000.0
             / NULLIF(SUM(CASE WHEN is_newborn = 1 THEN 1 ELSE 0 END), 0), 2) as neonatal_mortality_rate_per_1000
FROM admissions_v2
GROUP BY data_year
ORDER BY data_year""",

    "MATERNAL_MORTALITY": """-- Maternal mortality: death during pregnancy or within 6 weeks (icd_chapter='O')
-- Rate per 100,000 pregnancies. NOTE: Do NOT use relation='SELF'!
SELECT data_year,
       SUM(CASE WHEN icd_chapter = 'O' THEN 1 ELSE 0 END) as total_pregnancy_admissions,
       SUM(CASE WHEN is_death = 1 AND icd_chapter = 'O' AND sex = 'F' THEN 1 ELSE 0 END) as maternal_deaths,
       ROUND(CAST(SUM(CASE WHEN is_death = 1 AND icd_chapter = 'O' AND sex = 'F' THEN 1 ELSE 0 END) AS NUMERIC) * 100000.0
             / NULLIF(SUM(CASE WHEN icd_chapter = 'O' THEN 1 ELSE 0 END), 0), 2) as maternal_mortality_rate_per_100k
FROM admissions_v2
GROUP BY data_year
ORDER BY data_year""",

    "TRANSFER_ANALYSIS": """-- For transfer in/out analysis:
-- transferred IN = is_transfer_in = 1; transferred OUT = disposal contains TRANSFER
-- NOTE: Do NOT use admsn_type='FRESH' — transfers are NOT fresh!
SELECT medical_unit,
       SUM(CASE WHEN is_transfer_in = 1 THEN 1 ELSE 0 END) as transferred_in,
       SUM(CASE WHEN disposal ILIKE '%TRANSFER%' OR disposal ILIKE '%TR %' OR disposal ILIKE '%TR TO%' THEN 1 ELSE 0 END) as transferred_out
FROM admissions_v2
GROUP BY medical_unit
ORDER BY transferred_out DESC
LIMIT 10""",

    "PREGNANCY_DELIVERY": """-- For pregnancy / delivery / caesarean queries:
-- NOTE: Do NOT use relation='SELF' — pregnancies are dependents (wives)!
SELECT group_col,
       COUNT(*) as total_deliveries,
       SUM(CASE WHEN diagnosis_code1d LIKE 'O82%' THEN 1 ELSE 0 END) as caesarean,
       SUM(CASE WHEN diagnosis_code1d LIKE 'O80%' THEN 1 ELSE 0 END) as normal_delivery
FROM admissions_v2
WHERE icd_chapter = 'O'
GROUP BY group_col
ORDER BY total_deliveries DESC""",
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

        # ── Specific mortality types FIRST (before general mortality) ──
        if any(w in q for w in ["infant mortality", "infant death"]):
            return SQL_SKELETONS["INFANT_MORTALITY"]
        if any(w in q for w in ["neonatal mortality", "neonatal death"]):
            return SQL_SKELETONS["NEONATAL_MORTALITY"]
        if any(w in q for w in ["maternal mortality", "maternal death", "death during pregnancy"]):
            return SQL_SKELETONS["MATERNAL_MORTALITY"]
        if any(w in q for w in ["mortality", "death rate", "fatality", "mortality rate"]):
            return SQL_SKELETONS["MORTALITY_RATE"]

        # ── Transfer analysis ──
        if any(w in q for w in ["transferred out", "transferred in", "transfer in", "transfer out"]):
            return SQL_SKELETONS["TRANSFER_ANALYSIS"]

        # ── Pregnancy / delivery ──
        if any(w in q for w in ["caesarean", "c-section", "delivery", "deliveries",
                                "normal delivery", "pregnancy complication", "complications during pregnancy"]):
            return SQL_SKELETONS["PREGNANCY_DELIVERY"]

        if any(w in q for w in ["length of stay", "los", "stay duration", "how long", "duration of stay"]):
            return SQL_SKELETONS["LOS_ANALYSIS"]
        if any(w in q for w in ["year over year", "yearly", "year wise", "annual", "each year", "year on year"]):
            return SQL_SKELETONS["YEAR_OVER_YEAR"]

        # ── Newborn — BEFORE soldier/dependent check ──
        if any(w in q for w in ["newborn", "baby", "neonatal", "infant", "nbb", "birth weight"]):
            return SQL_SKELETONS["NEWBORN_ANALYSIS"]

        # ── Medical board ──
        if any(w in q for w in ["medical board", "med board", "invalided", "invalidment", "recat"]):
            return SQL_SKELETONS["MEDICAL_BOARD"]

        if any(w in q for w in ["hospital", "medical unit", "which hospital"]):
            return SQL_SKELETONS["HOSPITAL_COMPARISON"]
        if any(w in q for w in ["soldier vs dependent", "self vs dependent", "jawan vs officer"]):
            return SQL_SKELETONS["SOLDIER_VS_DEPENDENT"]
        if any(w in q for w in ["season", "monsoon", "summer", "winter", "seasonal"]):
            return SQL_SKELETONS["SEASONAL_ANALYSIS"]
        if any(w in q for w in ["rank", "officer", "jco", "enlisted"]):
            return SQL_SKELETONS["RANK_ANALYSIS"]
        if any(w in q for w in ["command", "western command", "eastern", "command wise"]):
            return SQL_SKELETONS["COMMAND_COMPARISON"]
        if any(w in q for w in ["month", "monthly", "month wise"]):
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
            # Injury & External
            "injury", "fracture", "broken bone", "head injury", "snake bite",
            "burn", "burns", "heat stroke", "heat injury", "poisoning",
            "suicide", "self harm", "dog bite", "dog bites",
            "stress fracture", "training injury",
            "cold injury", "frostbite", "hypothermia",
            "high altitude", "altitude sickness",
            # Cancer
            "cancer", "tumor", "neoplasm",
            # Composite groups
            "communicable disease", "communicable diseases",
            "lifestyle disease", "lifestyle diseases",
            "non communicable",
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
        sql = self._extract_sql(raw_output, original_query)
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

    def _extract_sql(self, raw: str, original_query: str = "") -> str:
        """Extract clean SQL from LLM output. Fixes double-SELECT and other LLM artifacts."""
        if not raw:
            return "SQL_GENERATION_FAILED"

        text = raw.strip()

        # Remove markdown code blocks
        text = re.sub(r'```sql\s*', '', text)
        text = re.sub(r'```\s*', '', text)
        text = text.strip()

        explicit_sql = re.search(
            r'(?is)\b(WITH\s+.+?\bSELECT\b.+|SELECT\s+.+?\bFROM\b.+)',
            text,
        )
        if explicit_sql:
            sql = explicit_sql.group(1).strip()
        else:
            # The prompt ends with SELECT, so valid completions may start with
            # "COUNT(*) FROM ..." or "* FROM ...". Only prefix SQL-like fragments.
            sql_fragment = re.match(
                r'(?is)^(DISTINCT\s+)?(?:\*|COUNT\s*\(|SUM\s*\(|AVG\s*\(|MIN\s*\(|MAX\s*\(|ROUND\s*\(|CAST\s*\(|[a-zA-Z_][\w.]*).+\bFROM\b.+',
                text,
            )
            if sql_fragment:
                sql = "SELECT " + text
            else:
                logger.error("Agent 3 returned non-SQL text: %s", text[:200])
                return "SQL_GENERATION_FAILED"

        # ── Fix double-SELECT (critical LLM bug) ─────────────
        sql = re.sub(r'(?i)^SELECT\s+SELECT\b', 'SELECT', sql)

        if not re.search(r'(?i)\bFROM\s+admissions_v2\b', sql):
            logger.error("Agent 3 SQL missing FROM admissions_v2: %s", sql[:200])
            return "SQL_GENERATION_FAILED"

        # ── Python-Level Scrubber for 8B LLM Hallucinations ──

        # 1. Fix "SELECT * ... GROUP BY col" -> "SELECT col, COUNT(*) ... GROUP BY col"
        group_match = re.search(r'(?i)GROUP\s+BY\s+([a-zA-Z0-9_]+)', sql)
        if group_match:
            group_col = group_match.group(1)
            # If SELECT *
            if re.search(r'(?i)^SELECT\s+\*\s+FROM', sql):
                sql = re.sub(r'(?i)^SELECT\s+\*\s+FROM', f'SELECT {group_col}, COUNT(*) AS total_cases FROM', sql)
            # If SELECT COUNT(*) without the group col
            elif re.search(r'(?i)^SELECT\s+COUNT\(\*\)\s+FROM', sql):
                sql = re.sub(r'(?i)^SELECT\s+COUNT\(\*\)\s+FROM', f'SELECT {group_col}, COUNT(*) AS total_cases FROM', sql)

        # 2. Fix relation='SELF' and admsn_type='FRESH' hallucination for dependents
        # If the query is about infants, neonates, or maternal, we MUST strip it if hallucinated
        dependent_keywords = ['infant', 'maternal', 'neonat', 'pregnan', 'deliver', 'newborn', 'baby', 'dependent', 'caesarean', 'c-section']
        is_dependent_query = any(k in raw.lower() for k in dependent_keywords) # The prompt includes these hints
        if is_dependent_query:
            sql = re.sub(r"(?i)\s+AND\s+relation\s*=\s*'SELF'", "", sql)
            sql = re.sub(r"(?i)\s+AND\s+admsn_type\s*=\s*'FRESH'", "", sql)
            sql = re.sub(r"(?i)relation\s*=\s*'SELF'\s+AND\s+", "", sql)
            sql = re.sub(r"(?i)admsn_type\s*=\s*'FRESH'\s+AND\s+", "", sql)
            sql = re.sub(r"(?i)WHERE\s+relation\s*=\s*'SELF'\s*$", "", sql)
            sql = re.sub(r"(?i)WHERE\s+admsn_type\s*=\s*'FRESH'\s*$", "", sql)
            sql = re.sub(r"(?i)\s*WHERE\s*$", "", sql)

        # 3. Fix Mortality/Rate ranking without HAVING
        # If calculating mortality rates grouped by a unit, we must exclude small samples
        if ('mortality' in raw.lower() or 'death' in raw.lower() or 'rate' in raw.lower()) and 'GROUP BY' in sql.upper():
            if 'HAVING' not in sql.upper():
                sql = re.sub(r'(?i)(GROUP\s+BY\s+[a-zA-Z0-9_]+)(?=\s+ORDER\s+BY|\s+LIMIT|\s*$)', r'\1 HAVING COUNT(*) >= 10', sql)

        # 4. Force LIMIT 100 on generic ROWS queries if LLM forgot
        if re.search(r'(?i)^SELECT\s+\*\s+FROM', sql) and 'LIMIT' not in sql.upper():
            sql = sql + " LIMIT 100"

        # 5. Fix NULL categorical groupings
        # If the LLM forgot to filter out blank categories/locations in the WHERE clause, forcefully inject it via HAVING
        group_match = re.search(r'(?i)GROUP\s+BY\s+([a-zA-Z0-9_]+)', sql)
        if group_match:
            group_col = group_match.group(1)
            categorical_cols = ['category', 'location', 'medical_unit', 'command', 'rank_tier', 'diagnosis', 'icd_chapter', 'age_group', 'sex', 'persnl_sex', 'diagnosis_code1d', 'disease_standard_name']
            if group_col.lower() in categorical_cols:
                if 'HAVING' in sql.upper():
                    sql = re.sub(r'(?i)(HAVING\s+)', f'HAVING {group_col} IS NOT NULL AND {group_col} != \'\' AND ', sql)
                else:
                    sql = re.sub(r'(?i)(GROUP\s+BY\s+[a-zA-Z0-9_]+)(?=\s+ORDER\s+BY|\s+LIMIT|\s*$)', r'\1 HAVING ' + group_col + ' IS NOT NULL AND ' + group_col + ' != \'\'', sql)

        # 6. Intercept invalid AVG/SUM on timestamp columns (e.g. Q39)
        # LLM sometimes confuses 'discharge time' with the actual timestamp column instead of length of stay.
        sql = re.sub(r'(?i)AVG\(\s*(dschrg_date|admsn_date)\s*\)', 'AVG(los_days)', sql)
        sql = re.sub(r'(?i)SUM\(\s*(dschrg_date|admsn_date)\s*\)', 'SUM(los_days)', sql)

        # 6b. Demographic count repair: sex/gender is categorical, not numeric.
        if original_query and re.search(r'(?i)\b(sex|gender|male|female)\b', original_query):
            if re.search(r'(?i)\b(?:SUM|AVG)\s*\(\s*sex\s*\)', sql):
                where_match = re.search(r'(?is)\bWHERE\b(.*?)(?=\bGROUP\s+BY\b|\bORDER\s+BY\b|\bLIMIT\b|$)', sql)
                where_clause = where_match.group(1).strip() if where_match else ""
                if where_clause:
                    where_clause = re.sub(r'(?i)\bsex\s*=\s*[^\s)]+\s*(?:AND\s*)?', '', where_clause).strip()
                    where_clause = f"WHERE {where_clause}" if where_clause else "WHERE sex IN ('M', 'F')"
                    if "sex" not in where_clause.lower():
                        where_clause += " AND sex IN ('M', 'F')"
                else:
                    where_clause = "WHERE sex IN ('M', 'F')"
                sql = (
                    "SELECT sex, COUNT(*) AS admissions\n"
                    "FROM admissions_v2\n"
                    f"{where_clause}\n"
                    "GROUP BY sex\n"
                    "ORDER BY admissions DESC"
                )

        # 7. Intercept illegal nested aggregate functions (e.g. AVG(COUNT(*)))
        # LLM sometimes tries to average a count directly in the select clause.
        sql = re.sub(r'(?i)(?:AVG|SUM|MIN|MAX)\(\s*COUNT\s*\(\s*\*\s*\)\s*\)', 'COUNT(*)', sql)
        sql = re.sub(r'(?i)(?:AVG|SUM|MIN|MAX)\(\s*COUNT\s*\(\s*[a-zA-Z0-9_]+\s*\)\s*\)', 'COUNT(*)', sql)

        # 8. Auto-repair missing GROUP BY columns
        # If the LLM selects a non-aggregate column but forgets to put it in GROUP BY, it will crash PostgreSQL.
        select_match = re.search(r'^SELECT\s+(.*?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        group_match = re.search(r'GROUP\s+BY\s+(.*?)(?=\s+(?:HAVING|ORDER\s+BY|LIMIT)|$)', sql, re.IGNORECASE | re.DOTALL)

        if select_match and group_match:
            select_clause = select_match.group(1)
            group_clause = group_match.group(1)

            select_cols = []
            for part in select_clause.split(','):
                part = part.strip()
                # Ignore aggregates and complex expressions for safety
                if not re.search(r'(?i)(?:COUNT|AVG|SUM|MIN|MAX)\(', part) and '(' not in part:
                    col = re.sub(r'(?i)\s+AS\s+.*$', '', part).strip()
                    col = col.split('.')[-1]
                    if col and col != '*':
                        select_cols.append(col)

            if select_cols:
                existing_group_cols = [c.strip() for c in group_clause.split(',')]
                existing_clean = [c.split('.')[-1].lower() for c in existing_group_cols]

                new_group_cols = list(existing_group_cols)
                for c in select_cols:
                    if c.lower() not in existing_clean:
                        new_group_cols.append(c)

                new_group_clause = ", ".join(new_group_cols)
                sql = re.sub(r'(GROUP\s+BY\s+)(.*?)(?=\s+(?:HAVING|ORDER\s+BY|LIMIT)|$)', r'\g<1>' + new_group_clause, sql, flags=re.IGNORECASE | re.DOTALL)

        # 9. Generic Rate Denominator Bug
        # If calculating a rate using SUM(CASE WHEN col = 'val'), having `col = 'val'` in WHERE ruins the denominator.
        sum_match = re.search(r'SUM\(\s*CASE\s+WHEN\s+([a-zA-Z0-9_]+)\s*=\s*\'?([a-zA-Z0-9_]+)\'?', sql, re.IGNORECASE)
        if sum_match:
            col = sum_match.group(1)
            val = sum_match.group(2)
            pattern1 = re.compile(rf"\s+AND\s+{col}\s*=\s*'?(?:{val})'?\s*", re.IGNORECASE)
            sql = pattern1.sub(" ", sql)
            pattern2 = re.compile(rf"WHERE\s+{col}\s*=\s*'?(?:{val})'?\s+AND\s+", re.IGNORECASE)
            sql = pattern2.sub("WHERE ", sql)
            pattern3 = re.compile(rf"WHERE\s+{col}\s*=\s*'?(?:{val})'?\s*$", re.IGNORECASE)
            sql = pattern3.sub("", sql)
            pattern4 = re.compile(rf"\bWHERE\s+{col}\s*=\s*'?(?:{val})'?\s*(?=\s+(?:GROUP\s+BY|ORDER\s+BY|LIMIT|$))", re.IGNORECASE)
            sql = pattern4.sub("", sql)

        # 10. Force strip OFFICER hallucination
        # The LLM sometimes randomly hallucinates `category = 'OFFICER'` when not asked.
        if original_query and 'officer' not in original_query.lower():
            sql = re.sub(r"(?i)\s+AND\s+category\s*=\s*'OFFICER'", "", sql)
            sql = re.sub(r"(?i)category\s*=\s*'OFFICER'\s+AND\s+", "", sql)
            sql = re.sub(r"(?i)WHERE\s+category\s*=\s*'OFFICER'\s*$", "", sql)

        # 11. Auto-repair missing SELECT columns from GROUP BY
        # If a column is in GROUP BY, it MUST be in SELECT so the UI can display it!
        select_match = re.search(r'^SELECT\s+(.*?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        group_match = re.search(r'GROUP\s+BY\s+(.*?)(?=\s+(?:HAVING|ORDER\s+BY|LIMIT)|$)', sql, re.IGNORECASE | re.DOTALL)

        if select_match and group_match:
            select_clause = select_match.group(1)
            group_clause = group_match.group(1)

            # Extract raw group cols (ignore complex functions)
            group_cols = [c.strip() for c in group_clause.split(',')]
            valid_group_cols = [c for c in group_cols if '(' not in c and ' ' not in c]

            if valid_group_cols:
                select_upper = select_clause.upper()
                missing_cols = []
                for gc in valid_group_cols:
                    if gc.upper() not in select_upper:
                        missing_cols.append(gc)

                if missing_cols:
                    new_select = ", ".join(missing_cols) + ", " + select_clause
                    sql = re.sub(r'(^SELECT\s+)(.*?)\s+FROM', r'\g<1>' + new_select + r' FROM', sql, flags=re.IGNORECASE | re.DOTALL)

        # 12. Fix wildcard IN clauses: col IN ('A%', 'B%') -> (col LIKE 'A%' OR col LIKE 'B%')
        def replace_in_wildcards(match):
            col = match.group(1).strip()
            values = match.group(2)
            if '%' in values:
                vals = [v.strip().strip("'\"") for v in values.split(',')]
                likes = [f"{col} LIKE '{v}'" for v in vals]
                return "(" + " OR ".join(likes) + ")"
            return match.group(0)

        sql = re.sub(r'(?i)([a-zA-Z0-9_]+)\s+IN\s*\(([^)]+)\)', replace_in_wildcards, sql)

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
