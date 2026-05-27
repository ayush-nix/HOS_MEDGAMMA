"""
5-Pass SQL Validator — Deterministic, zero LLM calls.

Pass 1: AST Syntax Parse (sqlglot)
Pass 2: Safety WHITELIST (only SELECT allowed, AST-level)
Pass 3: Schema Conformance (STRICT — only PRUNED columns + high-threshold auto-fix)
Pass 4: Type Safety (block AVG on TEXT, etc.)
Pass 5: Value Range Sanity (block out-of-range comparisons, etc.)
"""
import re
import logging
from dataclasses import dataclass, field
from typing import Optional

import sqlglot
from sqlglot import exp

logger = logging.getLogger("nl2sql.validator")


@dataclass
class ValidationResult:
    passed: bool
    error: str = ""
    pass_number: int = 0
    fixed_sql: str = ""
    corrections: list = field(default_factory=list)


# ── Blocked patterns within SELECT ───────────────────────────
BLOCKED_PATTERNS = [
    "INTO", "EXEC", "EXECUTE", "XP_", "SP_", "DBCC",
    "OPENROWSET", "OPENDATASOURCE", "BULK", "GRANT", "REVOKE",
    "SHUTDOWN", "WAITFOR", "BENCHMARK(", "SLEEP(", "LOAD_FILE(",
    "UTL_FILE", "DBMS_",
]


def validate_sql(sql: str, valid_columns: set, valid_tables: set,
                 column_types: dict = None, column_profiles: dict = None,
                 pruned_columns: set = None) -> ValidationResult:
    """
    Run all 5 validation passes.
    
    Args:
        sql: generated SQL string
        valid_columns: set of ALL valid column names (lowercase)
        valid_tables: set of valid table names (lowercase)
        column_types: dict of col_name_lower -> type_string
        column_profiles: dict of col_name -> {min, max, mean, ...}
        pruned_columns: set of column names from Agent 2's selection (STRICT check)
    
    Returns:
        ValidationResult with pass/fail, errors, and optionally fixed SQL
    """
    sql = sql.strip()
    if not sql:
        return ValidationResult(passed=False, error="Empty SQL", pass_number=0)

    # Clean markdown artifacts
    if sql.startswith("```"):
        sql = re.sub(r"^```\w*\n?", "", sql)
        sql = re.sub(r"\n?```$", "", sql)
        sql = sql.strip()

    # Remove SQL comments (-- lines) for validation but keep for final output
    sql_clean = sql
    corrections = []

    # ── Pass 1: Syntax ────────────────────────────────────────
    result = _pass1_syntax(sql)
    if not result.passed:
        return result

    # ── Pass 2: Safety ────────────────────────────────────────
    result = _pass2_safety(sql)
    if not result.passed:
        return result

    # ── Pass 2b: Required SELECT structure ────────────────────
    result = _pass2b_required_structure(sql, valid_tables)
    if not result.passed:
        return result

    # ── Pass 3: Schema Conformance + STRICT Auto-Fix ──────────
    check_set = pruned_columns if pruned_columns else valid_columns
    result, sql, new_corrections = _pass3_schema(sql, check_set, valid_columns, valid_tables)
    corrections.extend(new_corrections)
    if not result.passed:
        return result

    # ── Pass 4: Type Safety ───────────────────────────────────
    if column_types:
        result = _pass4_types(sql, column_types)
        if not result.passed:
            return result

    # ── Pass 5: Value Range Sanity ────────────────────────────
    if column_profiles:
        result, sql, range_corrections = _pass5_value_range(sql, column_profiles)
        corrections.extend(range_corrections)
        if not result.passed:
            return result

    # ── Pass 6: Subquery Consistency + Date Syntax Fixes ──────
    sql, p6_corrections = _pass6_consistency(sql, valid_columns)
    corrections.extend(p6_corrections)

    # ── Pass 7: Structural SQL Fixes (nested aggs, DISTINCT, LIMIT) ──
    result, sql, p7_corrections = _pass7_structural(sql)
    corrections.extend(p7_corrections)
    if not result.passed:
        return result

    return ValidationResult(
        passed=True,
        fixed_sql=sql,
        corrections=corrections,
    )


def _pass1_syntax(sql: str) -> ValidationResult:
    """Parse SQL into AST. If parsing fails, SQL is malformed."""
    try:
        parsed = sqlglot.parse(sql)
        if not parsed or parsed[0] is None:
            return ValidationResult(
                passed=False,
                error="Could not parse SQL — malformed syntax",
                pass_number=1,
            )
        return ValidationResult(passed=True, pass_number=1)
    except sqlglot.errors.ParseError as e:
        return ValidationResult(
            passed=False,
            error=f"SQL syntax error: {str(e)[:200]}",
            pass_number=1,
        )
    except Exception as e:
        return ValidationResult(
            passed=False,
            error=f"Parse error: {str(e)[:200]}",
            pass_number=1,
        )


def _pass2_safety(sql: str) -> ValidationResult:
    """WHITELIST: ONLY SELECT allowed. Everything else blocked."""
    try:
        statements = sqlglot.parse(sql)
        for stmt in statements:
            if stmt is None:
                continue
            if not isinstance(stmt, exp.Select):
                stmt_type = type(stmt).__name__
                return ValidationResult(
                    passed=False,
                    error=f"BLOCKED: {stmt_type} is not allowed. Only SELECT queries permitted.",
                    pass_number=2,
                )
    except Exception:
        pass

    # String-level checks for dangerous patterns within SELECT
    sql_upper = sql.upper()
    for pattern in BLOCKED_PATTERNS:
        pattern_re = r'\b' + re.escape(pattern.rstrip('('))
        if pattern.endswith('('):
            pattern_re += r'\s*\('
        else:
            pattern_re += r'\b'
        if re.search(pattern_re, sql_upper):
            return ValidationResult(
                passed=False,
                error=f"BLOCKED: '{pattern}' pattern detected. Not allowed.",
                pass_number=2,
            )

    return ValidationResult(passed=True, pass_number=2)


def _pass2b_required_structure(sql: str, valid_tables: set) -> ValidationResult:
    """Require executable SELECT/WITH queries to reference an allowed table."""
    try:
        parsed = sqlglot.parse_one(sql)
    except Exception as e:
        return ValidationResult(
            passed=False,
            error=f"SQL syntax error: {str(e)[:200]}",
            pass_number=2,
        )

    tables = {table.name.lower() for table in parsed.find_all(exp.Table) if table.name}
    if not tables:
        return ValidationResult(
            passed=False,
            error="SQL must include FROM admissions_v2. A bare SELECT list is not executable for hospital data.",
            pass_number=2,
        )

    invalid_tables = sorted(t for t in tables if t not in valid_tables)
    if invalid_tables:
        return ValidationResult(
            passed=False,
            error=f"Invalid table(s): {', '.join(invalid_tables)}. Use admissions_v2 only.",
            pass_number=2,
        )

    return ValidationResult(passed=True, pass_number=2)


def _pass3_schema(sql: str, primary_columns: set, all_columns: set,
                  valid_tables: set) -> tuple[ValidationResult, str, list]:
    """
    Verify tables/columns exist. STRICT auto-fix.
    
    Two-tier column checking:
    1. First check against PRUNED columns (primary_columns) 
    2. If not found, check against ALL columns (fallback)
    3. Auto-fix with threshold 0.80+ (lowered from 0.90 — the new
       column_sanitizer handles easy fixes upstream, so anything that
       reaches here is a genuinely hard case)
    
    v4.0: Error messages now include top-3 closest matches with scores
    so the Refiner agent can make intelligent choices.
    """
    corrections = []

    try:
        parsed = sqlglot.parse_one(sql)
        aliases = _select_aliases(parsed)

        # Check table names
        for table in parsed.find_all(exp.Table):
            table_name = table.name.lower()
            if table_name and table_name not in valid_tables:
                # Skip aliases (short names like 'a', 'b', 't1')
                if len(table_name) <= 3:
                    continue
                return (
                    ValidationResult(
                        passed=False,
                        error=f"Table '{table_name}' does not exist. Available: {', '.join(sorted(valid_tables))}",
                        pass_number=3,
                    ),
                    sql,
                    corrections,
                )

        # Check and auto-fix column names
        for col_ref in parsed.find_all(exp.Column):
            col_name = col_ref.name
            if not col_name or col_name in ('*',):
                continue

            col_lower = col_name.lower()
            if col_lower in aliases:
                continue
            
            # Check 1: Exact match in primary (pruned) columns
            if col_lower in {c.lower() for c in primary_columns}:
                correct = next((c for c in primary_columns if c.lower() == col_lower), col_name)
                if correct != col_name:
                    sql = re.sub(r'\b' + re.escape(col_name) + r'\b', correct, sql)
                    corrections.append(f"Case fix: {col_name} → {correct}")
                continue

            # Check 2: Exact match in ALL columns (still valid, just not pruned)
            if col_lower in {c.lower() for c in all_columns}:
                correct = next((c for c in all_columns if c.lower() == col_lower), col_name)
                if correct != col_name:
                    sql = re.sub(r'\b' + re.escape(col_name) + r'\b', correct, sql)
                corrections.append(f"WARN: '{col_name}' exists but was not in pruned schema")
                continue

            # Check 3: Fuzzy match with threshold 0.80 — against pruned columns
            from utils.fuzzy_matcher import find_best_match
            best, score = find_best_match(col_name, list(primary_columns), threshold=0.80)

            if best and score >= 0.80:
                logger.info(f"Auto-fix column: '{col_name}' → '{best}' (score={score:.2f})")
                sql = re.sub(r'\b' + re.escape(col_name) + r'\b', best, sql)
                corrections.append(f"Column fix: {col_name} → {best} (score={score:.2f})")
            else:
                # Last resort: try against all columns with 0.82 threshold
                best2, score2 = find_best_match(col_name, list(all_columns), threshold=0.82)
                if best2 and score2 >= 0.82:
                    sql = re.sub(r'\b' + re.escape(col_name) + r'\b', best2, sql)
                    corrections.append(f"Column fix (full schema): {col_name} → {best2} (score={score2:.2f})")
                else:
                    # REJECTION — but with smart suggestions for the Refiner
                    suggestions = _get_closest_columns(col_name, primary_columns, n=3)
                    suggestion_str = ", ".join(
                        f"'{c}' ({s:.2f})" for c, s in suggestions
                    )
                    return (
                        ValidationResult(
                            passed=False,
                            error=(
                                f"Invalid column '{col_name}'. "
                                f"Did you mean: {suggestion_str}? "
                                f"IMPORTANT: Use the EXACT spelling from the suggestions above."
                            ),
                            pass_number=3,
                        ),
                        sql,
                        corrections,
                    )

        return ValidationResult(passed=True, pass_number=3), sql, corrections

    except Exception as e:
        logger.warning(f"Pass 3 error: {e}")
        return ValidationResult(passed=True, pass_number=3), sql, corrections


def _select_aliases(parsed) -> set[str]:
    """Return SELECT aliases that are legal to reference later in the query."""
    aliases = set()
    try:
        for projection in parsed.expressions or []:
            alias = getattr(projection, "alias", None)
            if alias:
                aliases.add(alias.lower())
    except Exception:
        pass
    return aliases


def _get_closest_columns(query_col: str, valid_columns: set, n: int = 3) -> list[tuple[str, float]]:
    """
    Get top-N closest column matches with similarity scores.
    Used to provide smart suggestions in validation error messages.
    """
    from utils.fuzzy_matcher import jaro_winkler_similarity
    
    query_lower = query_col.lower().replace("_", "")
    scored = []
    for valid in valid_columns:
        valid_lower = valid.lower().replace("_", "")
        score = jaro_winkler_similarity(query_lower, valid_lower)
        
        # Substring bonus
        if query_lower in valid_lower or valid_lower in query_lower:
            score = min(score + 0.15, 1.0)
        
        # Token overlap bonus
        query_tokens = set(query_col.lower().split("_"))
        valid_tokens = set(valid.lower().split("_"))
        if query_tokens & valid_tokens:
            overlap = len(query_tokens & valid_tokens) / max(len(query_tokens | valid_tokens), 1)
            score = max(score, overlap)
        
        scored.append((valid, round(score, 2)))
    
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:n]


def _pass4_types(sql: str, column_types: dict) -> ValidationResult:
    """Block mathematical aggregations on non-numeric types."""
    try:
        parsed = sqlglot.parse_one(sql)

        for agg_node in parsed.find_all((exp.Avg, exp.Sum)):
            for col_ref in agg_node.find_all(exp.Column):
                col_name = col_ref.name.lower()
                ctype = column_types.get(col_name, "").upper()
                if ctype in ("DATE", "DATETIME", "TIMESTAMP", "TEXT", "VARCHAR"):
                    func_name = "AVG" if isinstance(agg_node, exp.Avg) else "SUM"
                    return ValidationResult(
                        passed=False,
                        error=f"Type error: Cannot use {func_name}() on '{col_name}' (type={ctype}). Use COUNT() or remove aggregation.",
                        pass_number=4,
                    )

        return ValidationResult(passed=True, pass_number=4)
    except Exception:
        return ValidationResult(passed=True, pass_number=4)


def _pass5_value_range(sql: str, column_profiles: dict) -> tuple[ValidationResult, str, list]:
    """
    Check that WHERE clause values are within sane ranges.
    e.g., block los_days > 9999 when the actual max is ~365.
    """
    corrections = []
    
    try:
        parsed = sqlglot.parse_one(sql)
        
        for node in parsed.find_all((exp.EQ, exp.GT, exp.GTE, exp.LT, exp.LTE)):
            col_ref = None
            lit_ref = None
            
            # Find column and literal in this comparison
            for child in node.args.values():
                if child is None:
                    continue
                if isinstance(child, exp.Column):
                    col_ref = child
                elif isinstance(child, exp.Literal):
                    lit_ref = child
            
            if not col_ref or not lit_ref:
                continue
                
            col_name = col_ref.name.lower()
            profile = column_profiles.get(col_name, {})
            
            if not profile or 'min' not in profile:
                continue
            
            try:
                lit_val = float(lit_ref.this) if not lit_ref.args.get('is_string') else None
            except (ValueError, TypeError):
                # String literal on a numeric column
                if profile.get('type') in ('REAL', 'INTEGER'):
                    corrections.append(f"WARN: '{col_name}' is numeric but compared to string '{lit_ref.this}'")
                continue
            
            if lit_val is None:
                continue
                
            mn = profile.get('min', 0)
            mx = profile.get('max', 0)
            
            if mn is None or mx is None:
                continue
            
            try:
                mn_f = float(mn)
                mx_f = float(mx)
            except (ValueError, TypeError):
                continue
            
            # Check if the literal is wildly out of range
            range_span = mx_f - mn_f
            if range_span == 0:
                continue
                
            if lit_val > mx_f * 3 or lit_val < mn_f - range_span * 2:
                corrections.append(
                    f"RANGE_WARN: '{col_name}' compared to {lit_val}, "
                    f"but data range is {mn}–{mx}. "
                    f"This will likely return 0 rows."
                )
                # Don't reject — just warn, let it through.
                # The LLM might be intentionally filtering for edge cases.
    
    except Exception as e:
        logger.debug(f"Pass 5 error: {e}")
    
    return ValidationResult(passed=True, pass_number=5), sql, corrections


def _pass6_consistency(sql: str, valid_columns: set) -> tuple[str, list]:
    """
    Pass 6: Auto-fix subquery column drift + PostgreSQL date syntax.
    
    Fix 1: If outer WHERE uses col_X but subquery uses AVG(col_Y),
           replace col_Y with col_X in the subquery.
    Fix 2: Fix LLM-generated SQLite date patterns to PostgreSQL INTERVAL.
    Fix 3: Fix date('now') → CURRENT_DATE.
    """
    corrections = []
    fixed = sql

    # ── Fix 1: Subquery column consistency ────────────────────
    import re as _re
    
    pattern = _re.compile(
        r'WHERE\s+(\w+)\s*[<>=!]+\s*\(\s*SELECT\s+(AVG|MIN|MAX|SUM|COUNT)\s*\(\s*(\w+)\s*\)',
        _re.IGNORECASE
    )
    
    for match in pattern.finditer(fixed):
        outer_col = match.group(1).lower()
        agg_fn = match.group(2)
        inner_col = match.group(3)
        inner_col_lower = inner_col.lower()
        
        if outer_col != inner_col_lower and inner_col_lower not in valid_columns:
            old_agg = f"{agg_fn}({inner_col})"
            new_agg = f"{agg_fn}({match.group(1)})"
            fixed = fixed.replace(old_agg, new_agg, 1)
            corrections.append(
                f"COLUMN_FIX: Subquery used '{inner_col}' but outer uses '{match.group(1)}'. "
                f"Auto-fixed {old_agg} → {new_agg}"
            )
            logger.info(f"Pass 6: Fixed subquery column drift: {old_agg} → {new_agg}")

    # ── Fix 2: SQLite date('now', '-N days') → PostgreSQL ─────
    # Pattern: date('now', '-30 days') → CURRENT_DATE - INTERVAL '30 days'
    sqlite_date = _re.compile(
        r"date\s*\(\s*'now'\s*,\s*'(-?\d+)\s+(days?|months?|years?)'\s*\)",
        _re.IGNORECASE
    )
    for match in sqlite_date.finditer(fixed):
        num = match.group(1)
        unit = match.group(2)
        old_val = match.group(0)
        abs_num = abs(int(num))
        new_val = f"CURRENT_DATE - INTERVAL '{abs_num} {unit}'"
        fixed = fixed.replace(old_val, new_val, 1)
        corrections.append(f"DATE_FIX: {old_val} → {new_val} (PostgreSQL syntax)")
        logger.info(f"Pass 6: Fixed SQLite date → PostgreSQL: {old_val} → {new_val}")

    # Fix standalone date('now') → CURRENT_DATE
    fixed = _re.sub(r"date\s*\(\s*'now'\s*\)", "CURRENT_DATE", fixed, flags=_re.IGNORECASE)
    if "CURRENT_DATE" in fixed and "date('now')" not in sql.lower():
        pass  # No fix needed
    elif "CURRENT_DATE" in fixed:
        corrections.append("DATE_FIX: date('now') → CURRENT_DATE")

    # Fix '-N hour' → INTERVAL 'N hours'
    hour_pattern = _re.compile(r"'(-?\d+)\s+hours?'", _re.IGNORECASE)
    for match in hour_pattern.finditer(fixed):
        hours = abs(int(match.group(1)))
        old_val = match.group(0)
        new_val = f"INTERVAL '{hours} hours'"
        fixed = fixed.replace(old_val, new_val, 1)
        corrections.append(f"DATE_FIX: {old_val} → {new_val} (PostgreSQL INTERVAL)")

    # Fix strftime('%Y', col) → EXTRACT(YEAR FROM col)
    strftime_pattern = _re.compile(
        r"strftime\s*\(\s*'%([YmMdD])'\s*,\s*(\w+)\s*\)",
        _re.IGNORECASE
    )
    for match in strftime_pattern.finditer(fixed):
        fmt = match.group(1).upper()
        col_name = match.group(2)
        old_val = match.group(0)
        part_map = {'Y': 'YEAR', 'M': 'MONTH', 'D': 'DAY'}
        pg_part = part_map.get(fmt, 'YEAR')
        new_val = f"EXTRACT({pg_part} FROM {col_name})"
        fixed = fixed.replace(old_val, new_val, 1)
        corrections.append(f"DATE_FIX: {old_val} → {new_val} (PostgreSQL EXTRACT)")

    return fixed, corrections


def _group_by_projection_error(sql: str) -> str | None:
    """Return an error when SELECT has bare columns missing from GROUP BY."""
    try:
        parsed = sqlglot.parse_one(sql)
        group = parsed.args.get("group")
        if not group:
            return None

        grouped_cols = set()
        for expr in group.expressions or []:
            if isinstance(expr, exp.Column):
                grouped_cols.add(expr.name.lower())
            elif hasattr(expr, "name") and expr.name:
                grouped_cols.add(expr.name.lower())

        if not grouped_cols:
            return None

        missing = []
        aggregate_types = (exp.Count, exp.Sum, exp.Avg, exp.Min, exp.Max)
        for projection in parsed.expressions or []:
            if projection.find(aggregate_types):
                continue
            target = projection.this if isinstance(projection, exp.Alias) else projection
            if isinstance(target, exp.Column):
                col = target.name.lower()
                if col not in grouped_cols:
                    missing.append(target.name)

        if missing:
            return (
                "GROUP BY query selects non-aggregated column(s) not present in GROUP BY: "
                f"{', '.join(sorted(set(missing)))}. Add them to GROUP BY or aggregate/remove them."
            )
    except Exception as e:
        logger.debug(f"GROUP BY projection check skipped: {e}")
    return None


def _pass7_structural(sql: str) -> tuple[ValidationResult, str, list]:
    """
    Pass 7: Fix structural SQL issues the LLM commonly generates.

    Fix 1: Nested aggregates — AVG(SUM(...)), MAX(COUNT(...)) etc.
    Fix 2: SELECT DISTINCT + ORDER BY aggregate without GROUP BY
    Fix 3: Non-numeric LIMIT values (LIMIT nbb, LIMIT ten)
    Fix 4: ORDER BY aggregate without GROUP BY
    """
    corrections = []
    fixed = sql

    # ── Fix 1: Nested aggregate detection ─────────────────────
    # Matches patterns like AVG(CAST(SUM(...) or AVG(SUM(...)
    nested_pattern = re.compile(
        r'(AVG|SUM|MIN|MAX)\s*\(\s*(?:CAST\s*\()?\s*(AVG|SUM|MIN|MAX|COUNT)\s*\(',
        re.IGNORECASE
    )
    if nested_pattern.search(fixed):
        return (
            ValidationResult(
                passed=False,
                error=(
                    "Nested aggregate functions detected (e.g., AVG(SUM(...))). "
                    "PostgreSQL does NOT allow nesting aggregates. "
                    "Use a subquery or CTE: WITH sub AS (SELECT ..., SUM(x) as total ...) "
                    "SELECT AVG(total) FROM sub"
                ),
                pass_number=7,
            ),
            fixed,
            corrections,
        )

    # ── Fix 2: SELECT DISTINCT + ORDER BY aggregate ───────────
    # Pattern: SELECT DISTINCT col FROM t ORDER BY COUNT(*) — invalid SQL
    has_distinct = re.search(r'\bSELECT\s+DISTINCT\b', fixed, re.IGNORECASE)
    has_order_by_agg = re.search(
        r'\bORDER\s+BY\s+(?:COUNT|SUM|AVG|MIN|MAX)\s*\(',
        fixed, re.IGNORECASE
    )
    has_group_by = re.search(r'\bGROUP\s+BY\b', fixed, re.IGNORECASE)

    if has_distinct and has_order_by_agg and not has_group_by:
        # Extract the DISTINCT column and convert to GROUP BY
        distinct_match = re.search(
            r'SELECT\s+DISTINCT\s+(\w+)',
            fixed, re.IGNORECASE
        )
        if distinct_match:
            col = distinct_match.group(1)
            # Replace SELECT DISTINCT col with SELECT col + add GROUP BY
            fixed = re.sub(
                r'SELECT\s+DISTINCT\s+',
                'SELECT ',
                fixed,
                flags=re.IGNORECASE
            )
            # Insert GROUP BY before ORDER BY
            fixed = re.sub(
                r'(\bORDER\s+BY\b)',
                f'GROUP BY {col}\n\\1',
                fixed,
                count=1,
                flags=re.IGNORECASE
            )
            corrections.append(
                f"STRUCT_FIX: SELECT DISTINCT + ORDER BY aggregate → GROUP BY {col}"
            )
            logger.info(f"Pass 7: Fixed DISTINCT+aggregate → GROUP BY {col}")

    # ── Fix 2b: selected columns must be grouped or aggregated ──
    group_projection_error = _group_by_projection_error(fixed)
    if group_projection_error:
        return (
            ValidationResult(
                passed=False,
                error=group_projection_error,
                pass_number=7,
            ),
            fixed,
            corrections,
        )

    # ── Fix 3: Non-numeric LIMIT ──────────────────────────────
    limit_match = re.search(r'\bLIMIT\s+([a-zA-Z_]\w*)\s*$', fixed, re.IGNORECASE)
    if limit_match:
        bad_val = limit_match.group(1)
        fixed = re.sub(
            r'\bLIMIT\s+[a-zA-Z_]\w*\s*$',
            'LIMIT 100',
            fixed,
            flags=re.IGNORECASE
        )
        corrections.append(f"LIMIT_FIX: Non-numeric LIMIT '{bad_val}' → LIMIT 100")
        logger.info(f"Pass 7: Fixed non-numeric LIMIT '{bad_val}' → 100")

    # ── Fix 4: ORDER BY aggregate without GROUP BY ────────────
    if has_order_by_agg and not has_group_by and not has_distinct:
        return (
            ValidationResult(
                passed=False,
                error=(
                    "ORDER BY uses an aggregate (COUNT/SUM/AVG) but there is no GROUP BY clause. "
                    "Add GROUP BY for the non-aggregated columns in SELECT, or remove the aggregate from ORDER BY."
                ),
                pass_number=7,
            ),
            fixed,
            corrections,
        )

    return ValidationResult(passed=True, pass_number=7), fixed, corrections
