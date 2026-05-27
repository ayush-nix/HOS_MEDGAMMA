"""
Agent 4: SQL Refiner — Self-correction loop.

Triggered ONLY when 4-pass validation fails.
Receives the specific error and asks the LLM to fix it.
Max 2 retries. Each retry goes through full validation again.
"""
import time
import logging
from config import MedicalConfig as Config
from models.llm_manager import llm_manager

logger = logging.getLogger("nl2sql.agent4_refiner")

REPAIR_PROMPT = """The SQL query below failed validation. Fix it.

FAILED SQL:
{failed_sql}

ERROR (Pass {pass_number}):
{error}

ORIGINAL QUESTION: "{question}"

DATABASE SCHEMA (use ONLY these exact column names):
{schema_ddl}

RULES:
1. Return ONLY the corrected SQL query. No explanation. No markdown.
2. Use ONLY column names from the CREATE TABLE above. Copy-paste EXACTLY.
3. Table name: {table_name}
4. PostgreSQL syntax only: ILIKE for case-insensitive, LIMIT N (not TOP N).
5. NEVER nest aggregate functions: NO AVG(SUM(...)), NO MAX(COUNT(...)). Use subquery/CTE instead.
6. LIMIT must be a NUMBER (e.g. LIMIT 10). Never use words or column names as LIMIT.
7. If using ORDER BY with aggregate (COUNT, SUM, AVG), MUST have a matching GROUP BY clause.
8. Disease filtering: use disease_standard_name ILIKE '%KEYWORD%' for text search, diagnosis_code1d LIKE 'X%' for ICD code matching, icd_chapter = 'X' for broad disease groups.
9. category values: 'OR' (regular soldiers), 'JCO', 'OFFICER', 'RECRUIT', 'MNS', 'CADET', 'CIVIL'.
10. relation values: 'SELF' (serving soldier), 'DEPENDENTS' (family). relationship = 'SELF','WIFEOF','SONOF','FATHEROF','MOTHEROF', etc.
11. For year filtering use data_year (INTEGER, 2021-2024), NOT EXTRACT from admsn_date.
12. is_death=1 for deaths. Mortality rate = SUM(CASE WHEN is_death=1 THEN 1 ELSE 0 END)::NUMERIC * 1000.0 / NULLIF(COUNT(*), 0).
13. Neonatal mortality: is_death=1 AND age_composite_days < 28. Infant: age_year < 1. Maternal: icd_chapter='O' AND sex='F'.
14. For disposal/outcome: DEATH, FOUNDDEAD, DSCHRGHOME, DSCHRGUNIT, S/L, TRANSFER, READMITTED, STILL ADMITTED, ABSCOND.
15. For male/female or sex-wise admission counts: use SELECT sex, COUNT(*) AS admissions ... GROUP BY sex. sex is TEXT; never use SUM(sex) or AVG(sex).
16. In GROUP BY queries, every non-aggregated selected column must appear in GROUP BY.

EXACT COLUMN NAMES AVAILABLE:
{column_names}

CORRECTED SQL:
"""


class SQLRefiner:
    """Agent 4: Fix failed SQL queries with focused LLM repair."""

    async def refine(self, failed_sql: str, error: str, pass_number: int,
                     question: str, schema_ddl: str, table_name: str,
                     column_names: list[str],
                     validate_fn=None) -> dict:
        """
        Attempt to fix a failed SQL query.

        Args:
            failed_sql: the SQL that failed validation
            error: the specific error message
            pass_number: which validation pass failed
            question: original user question
            schema_ddl: pruned schema DDL
            table_name: table name
            column_names: list of valid column names
            validate_fn: callable to re-validate (returns ValidationResult)

        Returns:
            {
                "sql": str,
                "fixed": bool,
                "attempts": int,
                "errors": [str],
            }
        """
        start = time.time()
        max_retries = Config.MAX_REFINER_RETRIES
        current_sql = failed_sql
        current_error = error
        current_pass = pass_number
        errors = [error]

        for attempt in range(1, max_retries + 1):
            logger.info(f"Agent 4: Repair attempt {attempt}/{max_retries} — Pass {current_pass} error: {current_error[:100]}")

            prompt = REPAIR_PROMPT.format(
                failed_sql=current_sql,
                pass_number=current_pass,
                error=current_error,
                question=question,
                schema_ddl=schema_ddl,
                table_name=table_name,
                column_names=", ".join(column_names),
            )

            try:
                # Use SQL model for repair (SQL is a SQL task, not reasoning)
                raw = await llm_manager.generate_sql(
                    prompt=prompt,
                )

                # Extract SQL from response
                import re
                raw = raw.strip()
                if "```" in raw:
                    match = re.search(r"```(?:sql)?\s*\n?(.*?)```", raw, re.DOTALL | re.IGNORECASE)
                    if match:
                        raw = match.group(1).strip()
                select_match = re.search(r'((?:WITH|SELECT)\s+.+)', raw, re.DOTALL | re.IGNORECASE)
                if select_match:
                    raw = select_match.group(1).strip()
                refined_sql = raw.rstrip(";").strip()

                # Re-validate
                if validate_fn:
                    result = validate_fn(refined_sql)

                    # Handle both dictionary (from SQLExecutor) and ValidationResult objects
                    passed = False
                    fixed_sql = refined_sql
                    if isinstance(result, dict):
                        passed = result.get("success", False)
                    else:
                        passed = getattr(result, "passed", False)
                        fixed_sql = getattr(result, "fixed_sql", refined_sql) or refined_sql

                    if passed:
                        elapsed = int((time.time() - start) * 1000)
                        logger.info(f"Agent 4: FIXED on attempt {attempt} in {elapsed}ms")
                        return {
                            "sql": fixed_sql,
                            "fixed": True,
                            "attempts": attempt,
                            "errors": errors,
                            "refine_time_ms": elapsed,
                        }
                    else:
                        current_sql = refined_sql
                        if isinstance(result, dict):
                            current_error = result.get("error", "Unknown validation error")
                            current_pass = 1
                        else:
                            current_error = getattr(result, "error", "Unknown validation error")
                            current_pass = getattr(result, "pass_number", 1)
                        errors.append(current_error)
                else:
                    # No validator provided — return as-is
                    elapsed = int((time.time() - start) * 1000)
                    return {
                        "sql": refined_sql,
                        "fixed": True,
                        "attempts": attempt,
                        "errors": errors,
                        "refine_time_ms": elapsed,
                    }

            except Exception as e:
                logger.error(f"Agent 4: Repair attempt {attempt} failed: {e}")
                errors.append(str(e))

        elapsed = int((time.time() - start) * 1000)
        logger.warning(f"Agent 4: All {max_retries} repair attempts failed in {elapsed}ms")
        return {
            "sql": current_sql,
            "fixed": False,
            "attempts": max_retries,
            "errors": errors,
            "refine_time_ms": elapsed,
        }
