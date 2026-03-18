"""
Intelligence Brief Generator — Military-style automated data analysis report.
Produces a structured briefing: BLUF, Key Metrics, Anomalies, Trends, Subgroup Comparison.
100% offline. Handles any dataset size from 3 to 10M+ rows.
"""
import logging
import numpy as np
import pandas as pd

logger = logging.getLogger('prism.intel')


def generate_intel_brief(df, schema, stats, correlations, quality, anomalies, drivers):
    """
    Generate a structured intelligence brief.
    Returns: {
        bluf: str,
        key_metrics: [ { label, value, context } ],
        anomaly_summary: { ... },
        subgroup_comparison: { ... },
        trend_summary: { ... },
        data_readiness: { ... },
    }
    """
    columns_info = schema.get('columns', {})
    separated = schema.get('separated', {})
    num_cols = separated.get('numeric', [])
    cat_cols = separated.get('categorical', [])
    dt_cols = separated.get('datetime', [])
    num_stats = stats.get('numeric', {})
    cat_stats = stats.get('categorical', {})
    dt_stats = stats.get('datetime', {})

    # ── Sample large datasets for speed ────────────────────
    SAMPLE_LIMIT = 10_000
    df_work = df
    if len(df) > SAMPLE_LIMIT:
        df_work = df.sample(n=SAMPLE_LIMIT, random_state=42)

    brief = {
        'bluf': '',
        'key_metrics': [],
        'anomaly_summary': {},
        'subgroup_comparison': {},
        'trend_summary': {},
        'data_readiness': {},
    }

    # ── BLUF (Bottom Line Up Front) ────────────────────────
    brief['bluf'] = _generate_bluf(df, schema, quality, anomalies, drivers, num_stats, cat_stats)

    # ── Key Metrics ────────────────────────────────────────
    brief['key_metrics'] = _extract_key_metrics(
        df, num_cols, cat_cols, dt_cols, num_stats, cat_stats, dt_stats, quality
    )

    # ── Anomaly Summary (from anomaly_detector results) ────
    brief['anomaly_summary'] = _summarize_anomalies(anomalies)

    # ── Subgroup Comparison (use sampled data) ─────────────
    brief['subgroup_comparison'] = _compare_subgroups(df_work, num_cols, cat_cols, columns_info)

    # ── Trend Summary (use sampled data) ───────────────────
    brief['trend_summary'] = _summarize_trends(df_work, dt_cols, num_cols, dt_stats)

    # ── Data Readiness Assessment ──────────────────────────
    brief['data_readiness'] = _assess_readiness(df, schema, quality, anomalies)

    return brief


def _generate_bluf(df, schema, quality, anomalies, drivers, num_stats, cat_stats):
    """Generate the Bottom Line Up Front — one paragraph summary."""
    rows = len(df)
    cols = len(df.columns)
    q_score = quality.get('score', 0)
    q_grade = quality.get('grade', '?')
    sev = anomalies.get('summary', {}).get('severity', 'clean')

    parts = [f'Dataset contains {_fmt_count(rows)} records across {cols} fields '
             f'(quality: Grade {q_grade}, {q_score}/100).']

    # Anomaly status
    total_flags = anomalies.get('summary', {}).get('total_flags', 0)
    if sev == 'clean':
        parts.append('No anomalies detected — data is clean.')
    elif sev == 'minor':
        parts.append(f'{total_flags} minor anomalies found — data is reliable.')
    elif sev == 'warning':
        parts.append(f'⚠ {total_flags} anomalies flagged — review recommended before analysis.')
    else:
        parts.append(f'🔴 {total_flags} critical anomalies — data quality review required.')

    # Top driver finding
    driver_targets = drivers.get('targets', [])
    if driver_targets:
        t = driver_targets[0]
        if t['drivers']:
            d = t['drivers'][0]
            parts.append(
                f'Key finding: **{t["target"]}** is most influenced by '
                f'**{d["column"]}** ({d["strength"]} {d["relationship"]}, '
                f'{d["influence_pct"]}% relative influence).'
            )

    # Data size context
    if rows < 50:
        parts.append('⚠ Small sample size — statistical conclusions should be treated with caution.')
    elif rows > 100000:
        parts.append('Large dataset — results are statistically robust.')

    return ' '.join(parts)


def _extract_key_metrics(df, num_cols, cat_cols, dt_cols, num_stats, cat_stats, dt_stats, quality):
    """Extract the 5-8 most important metrics from the dataset."""
    metrics = []

    # Dataset size
    metrics.append({
        'label': 'Total Records',
        'value': _fmt_count(len(df)),
        'context': f'{len(df.columns)} fields analyzed',
        'icon': '📊',
    })

    # Quality score
    metrics.append({
        'label': 'Data Quality',
        'value': f'{quality.get("score", 0)}/100',
        'context': f'Grade {quality.get("grade", "?")}',
        'icon': '🎯',
        'grade': quality.get('grade', '?'),
    })

    # Missing data
    null_pct = df.isnull().mean().mean() * 100
    metrics.append({
        'label': 'Completeness',
        'value': f'{100 - null_pct:.1f}%',
        'context': f'{null_pct:.1f}% missing overall',
        'icon': '📋',
    })

    # Key numeric metrics (pick the 2 most business-relevant)
    from config import BUSINESS_NAMES, QUANTITY_NAMES
    important_cols = []
    for col in num_cols:
        col_lower = col.lower()
        score = 0
        if any(n in col_lower for n in BUSINESS_NAMES):
            score = 3
        elif any(n in col_lower for n in QUANTITY_NAMES):
            score = 2
        else:
            score = 1
        important_cols.append((col, score))

    important_cols.sort(key=lambda x: x[1], reverse=True)

    for col, _ in important_cols[:2]:
        s = num_stats.get(col, {})
        if s and 'mean' not in s:
            continue
        mean_val = s.get('mean', 0)
        min_val = s.get('min', 0)
        max_val = s.get('max', 0)
        metrics.append({
            'label': f'Avg {col}',
            'value': _fmt_num(mean_val),
            'context': f'Range: {_fmt_num(min_val)} – {_fmt_num(max_val)}',
            'icon': '📈',
        })

    # Key categorical metric (most diverse category)
    if cat_cols:
        best_cat = None
        max_unique = 0
        for col in cat_cols:
            s = cat_stats.get(col, {})
            unique = s.get('unique_count', 0)
            if unique > max_unique:
                max_unique = unique
                best_cat = col
        if best_cat and cat_stats.get(best_cat):
            cs = cat_stats[best_cat]
            metrics.append({
                'label': f'{best_cat} Groups',
                'value': str(cs.get('unique_count', 0)),
                'context': f'Most common: "{cs.get("mode", "?")}" ({cs.get("mode_pct", 0):.1f}%)',
                'icon': '🏷️',
            })

    # Date range if applicable
    if dt_cols and dt_stats:
        first_dt = dt_cols[0]
        ds = dt_stats.get(first_dt, {})
        if ds.get('start') and ds.get('end'):
            metrics.append({
                'label': 'Time Range',
                'value': f'{ds.get("span_days", 0)} days',
                'context': f'{ds["start"][:10]} → {ds["end"][:10]}',
                'icon': '📅',
            })

    return metrics


def _summarize_anomalies(anomalies):
    """Convert anomaly detector output into a brief summary."""
    from processing.anomaly_detector import rank_top_anomalies

    summary = anomalies.get('summary', {})
    num_a = anomalies.get('numeric_anomalies', [])
    cat_a = anomalies.get('categorical_anomalies', [])

    # Group by severity
    by_severity = {'warning': [], 'info': [], 'critical': []}
    for a in num_a + cat_a:
        sev = a.get('severity', 'info')
        by_severity.setdefault(sev, []).append(a)

    # Use the ranked top-5 anomalies instead of simple count sorting
    ranked = rank_top_anomalies(anomalies, n=5)
    top_findings = [{
        'column': r.get('column', '?'),
        'type': r.get('type', '?'),
        'count': r.get('count', 0),
        'detail': r.get('detail', ''),
        'severity': r.get('severity', 'info'),
        'impact_label': r.get('impact_label', ''),
        'explanation': r.get('explanation', ''),
        'composite_score': r.get('composite_score', 0),
    } for r in ranked]

    return {
        'verdict': summary.get('verdict', 'No anomaly data available.'),
        'total_flags': summary.get('total_flags', 0),
        'severity': summary.get('severity', 'clean'),
        'affected_rows': summary.get('affected_rows', 0),
        'affected_pct': summary.get('affected_pct', 0),
        'by_severity': {k: len(v) for k, v in by_severity.items()},
        'top_findings': top_findings,
        'flagged_rows': anomalies.get('row_flags', [])[:20],
    }


def _compare_subgroups(df, num_cols, cat_cols, columns_info):
    """
    Auto-detect the best categorical column for grouping, then compare
    all numeric columns across subgroups.
    """
    result = {
        'available': False,
        'grouping_column': None,
        'groups': [],
        'comparisons': [],
        'summary': '',
    }

    if not cat_cols or not num_cols:
        result['summary'] = 'Subgroup comparison requires both categorical and numeric columns.'
        return result

    if len(df) < 10:
        result['summary'] = 'Dataset too small for meaningful subgroup comparison.'
        return result

    # Select best grouping column (2-15 groups, not too dominant)
    best_col = None
    best_score = -1

    for col in cat_cols:
        info = columns_info.get(col, {})
        if info.get('role') in ('ID', 'EXCLUDE'):
            continue

        n_unique = df[col].nunique()
        if n_unique < 2 or n_unique > 15:
            continue

        # Prefer 3-8 balanced groups
        vc = df[col].value_counts(normalize=True)
        balance = 1.0 - vc.std()  # lower std = more balanced
        size_score = 1.0 if 3 <= n_unique <= 8 else 0.7

        # Name-based bonus
        from config import CATEGORY_NAMES
        name_bonus = 1.3 if any(n in col.lower() for n in CATEGORY_NAMES) else 1.0

        score = balance * size_score * name_bonus
        if score > best_score:
            best_score = score
            best_col = col

    if not best_col:
        result['summary'] = 'No suitable grouping column found (need 2-15 balanced categories).'
        return result

    result['available'] = True
    result['grouping_column'] = best_col

    groups = df[best_col].dropna().unique().tolist()
    result['groups'] = [str(g) for g in groups]

    # Compare numeric columns across groups
    comparisons = []
    for num_col in num_cols[:8]:  # Max 8 numeric columns
        if num_col not in df.columns:
            continue

        info = columns_info.get(num_col, {})
        if info.get('role') in ('ID', 'CONSTANT', 'EXCLUDE'):
            continue

        group_stats = {}
        overall_mean = pd.to_numeric(df[num_col], errors='coerce').mean()

        for group in groups:
            mask = df[best_col] == group
            vals = pd.to_numeric(df.loc[mask, num_col], errors='coerce').dropna()

            if len(vals) < 2:
                continue

            mean_val = float(vals.mean())
            diff_from_overall = ((mean_val - overall_mean) / overall_mean * 100
                                 if overall_mean != 0 else 0)

            group_stats[str(group)] = {
                'mean': round(mean_val, 2),
                'median': round(float(vals.median()), 2),
                'count': len(vals),
                'diff_pct': round(diff_from_overall, 1),
            }

        if len(group_stats) >= 2:
            means = [v['mean'] for v in group_stats.values()]
            spread = max(means) - min(means)
            rel_spread = (spread / abs(overall_mean) * 100) if overall_mean != 0 else 0

            best_group = max(group_stats, key=lambda k: group_stats[k]['mean'])
            worst_group = min(group_stats, key=lambda k: group_stats[k]['mean'])

            comparisons.append({
                'column': num_col,
                'overall_mean': round(float(overall_mean), 2),
                'by_group': group_stats,
                'best_group': best_group,
                'worst_group': worst_group,
                'spread': round(float(spread), 2),
                'spread_pct': round(abs(rel_spread), 1),
                'significant': rel_spread > 10,
            })

    # Sort by most spread
    comparisons.sort(key=lambda c: c['spread_pct'], reverse=True)
    result['comparisons'] = comparisons

    # Generate summary
    sig_count = sum(1 for c in comparisons if c['significant'])
    if sig_count > 0:
        top = comparisons[0]
        result['summary'] = (
            f'Grouped by **{best_col}** ({len(groups)} groups): '
            f'{sig_count} of {len(comparisons)} metrics show significant variation. '
            f'Biggest difference: **{top["column"]}** — '
            f'"{top["best_group"]}" is {top["spread_pct"]}% above '
            f'"{top["worst_group"]}".'
        )
    else:
        result['summary'] = (
            f'Grouped by **{best_col}** ({len(groups)} groups): '
            f'No significant differences detected across subgroups. '
            f'Data is relatively uniform across all categories.'
        )

    return result


def _summarize_trends(df, dt_cols, num_cols, dt_stats):
    """Detect trends. Uses datetime if available, falls back to row-order analysis."""
    result = {
        'available': False,
        'trends': [],
        'summary': '',
    }

    if not num_cols:
        result['summary'] = 'No numeric columns available for trend analysis.'
        return result

    # ── TRY DATETIME-BASED TRENDS FIRST ──
    if dt_cols:
        dt_col = dt_cols[0]
        if dt_col in df.columns:
            try:
                dt_series = pd.to_datetime(df[dt_col], errors='coerce')
                valid_mask = dt_series.notna()
                if valid_mask.sum() >= 10:
                    result['available'] = True
                    sorted_idx = dt_series[valid_mask].sort_values().index
                    for num_col in num_cols[:4]:
                        if num_col not in df.columns:
                            continue
                        vals = pd.to_numeric(df.loc[sorted_idx, num_col], errors='coerce')
                        valid_vals = vals.dropna()
                        if len(valid_vals) < 10:
                            continue
                        mid = len(valid_vals) // 2
                        mean_first = valid_vals.iloc[:mid].mean()
                        mean_second = valid_vals.iloc[mid:].mean()
                        if mean_first == 0:
                            continue
                        change_pct = (mean_second - mean_first) / abs(mean_first) * 100
                        direction = 'increasing' if change_pct > 5 else 'decreasing' if change_pct < -5 else 'stable'
                        result['trends'].append({
                            'column': num_col,
                            'direction': direction,
                            'change_pct': round(change_pct, 1),
                            'first_half_avg': round(float(mean_first), 2),
                            'second_half_avg': round(float(mean_second), 2),
                            'detail': (f'{num_col}: {"↑" if change_pct > 0 else "↓"} '
                                       f'{abs(change_pct):.1f}% from early to late period '
                                       f'(avg {_fmt_num(mean_first)} → {_fmt_num(mean_second)})'),
                            'basis': 'time',
                        })
            except Exception:
                pass

    # ── FALLBACK: ROW-ORDER TRENDS (no datetime needed) ──
    if not result['trends'] and len(df) >= 20:
        result['available'] = True
        for num_col in num_cols[:6]:
            if num_col not in df.columns:
                continue
            vals = pd.to_numeric(df[num_col], errors='coerce').dropna()
            if len(vals) < 20:
                continue
            mid = len(vals) // 2
            first_half = vals.iloc[:mid]
            second_half = vals.iloc[mid:]
            mean_first = first_half.mean()
            mean_second = second_half.mean()
            if mean_first == 0:
                continue
            change_pct = (mean_second - mean_first) / abs(mean_first) * 100
            direction = 'increasing' if change_pct > 5 else 'decreasing' if change_pct < -5 else 'stable'
            # Also compute linear regression slope for confidence
            try:
                x = np.arange(len(vals), dtype=float)
                y = vals.values.astype(float)
                slope = np.polyfit(x, y, 1)[0]
                r_squared = 1 - np.sum((y - np.polyval(np.polyfit(x, y, 1), x))**2) / np.sum((y - y.mean())**2)
            except Exception:
                slope = 0
                r_squared = 0

            if abs(change_pct) > 3 or r_squared > 0.1:
                result['trends'].append({
                    'column': num_col,
                    'direction': direction,
                    'change_pct': round(change_pct, 1),
                    'first_half_avg': round(float(mean_first), 2),
                    'second_half_avg': round(float(mean_second), 2),
                    'r_squared': round(float(r_squared), 3),
                    'detail': (f'{num_col}: {"↑" if change_pct > 0 else "↓"} '
                               f'{abs(change_pct):.1f}% from first half to second half '
                               f'of rows (avg {_fmt_num(mean_first)} → {_fmt_num(mean_second)})'),
                    'basis': 'row_order',
                })

    # ── BUILD SUMMARY ──
    if result['trends']:
        increasing = [t for t in result['trends'] if t['direction'] == 'increasing']
        decreasing = [t for t in result['trends'] if t['direction'] == 'decreasing']
        stable = [t for t in result['trends'] if t['direction'] == 'stable']
        parts = []
        basis = result['trends'][0].get('basis', 'row_order')
        if basis == 'row_order':
            parts.append('Based on data ordering (no dates available)')
        if increasing:
            parts.append(f'{len(increasing)} metric(s) trending upward')
        if decreasing:
            parts.append(f'{len(decreasing)} metric(s) declining')
        if not increasing and not decreasing:
            parts.append('All metrics are stable')
        result['summary'] = '. '.join(parts) + '.'
    else:
        result['summary'] = 'No significant trends detected in the data.'

    return result


def _assess_readiness(df, schema, quality, anomalies):
    """Assess whether the data is ready for decision-making."""
    checks = []
    total_score = 0
    max_score = 0

    # Check 1: Completeness
    null_pct = df.isnull().mean().mean() * 100
    max_score += 25
    if null_pct < 1:
        checks.append({'check': 'Completeness', 'status': 'pass', 'detail': f'{100-null_pct:.1f}% complete', 'score': 25})
        total_score += 25
    elif null_pct < 5:
        checks.append({'check': 'Completeness', 'status': 'pass', 'detail': f'{100-null_pct:.1f}% complete (acceptable)', 'score': 20})
        total_score += 20
    elif null_pct < 15:
        checks.append({'check': 'Completeness', 'status': 'warn', 'detail': f'{null_pct:.1f}% missing — some columns may need cleaning', 'score': 12})
        total_score += 12
    else:
        checks.append({'check': 'Completeness', 'status': 'fail', 'detail': f'{null_pct:.1f}% missing — significant gaps in data', 'score': 5})
        total_score += 5

    # Check 2: Sample size
    max_score += 25
    n = len(df)
    if n >= 1000:
        checks.append({'check': 'Sample Size', 'status': 'pass', 'detail': f'{_fmt_count(n)} records — statistically robust', 'score': 25})
        total_score += 25
    elif n >= 100:
        checks.append({'check': 'Sample Size', 'status': 'pass', 'detail': f'{n} records — adequate for analysis', 'score': 20})
        total_score += 20
    elif n >= 30:
        checks.append({'check': 'Sample Size', 'status': 'warn', 'detail': f'{n} records — use caution with conclusions', 'score': 12})
        total_score += 12
    else:
        checks.append({'check': 'Sample Size', 'status': 'fail', 'detail': f'{n} records — too small for statistical reliability', 'score': 5})
        total_score += 5

    # Check 3: Anomaly level
    max_score += 25
    sev = anomalies.get('summary', {}).get('severity', 'clean')
    if sev == 'clean':
        checks.append({'check': 'Anomalies', 'status': 'pass', 'detail': 'No anomalies detected', 'score': 25})
        total_score += 25
    elif sev == 'minor':
        checks.append({'check': 'Anomalies', 'status': 'pass', 'detail': 'Minor anomalies only — acceptable', 'score': 20})
        total_score += 20
    elif sev == 'warning':
        checks.append({'check': 'Anomalies', 'status': 'warn', 'detail': 'Notable anomalies — review flagged items', 'score': 12})
        total_score += 12
    else:
        checks.append({'check': 'Anomalies', 'status': 'fail', 'detail': 'Critical anomalies — data cleaning required', 'score': 5})
        total_score += 5

    # Check 4: Data variety
    max_score += 25
    n_cols = len(df.columns)
    n_types = len([t for t in schema.get('separated', {}).values() if len(t) > 0])
    if n_cols >= 5 and n_types >= 2:
        checks.append({'check': 'Data Variety', 'status': 'pass', 'detail': f'{n_cols} columns, {n_types} data types represented', 'score': 25})
        total_score += 25
    elif n_cols >= 3:
        checks.append({'check': 'Data Variety', 'status': 'pass', 'detail': f'{n_cols} columns — reasonable for analysis', 'score': 18})
        total_score += 18
    else:
        checks.append({'check': 'Data Variety', 'status': 'warn', 'detail': f'Only {n_cols} columns — limited analysis scope', 'score': 10})
        total_score += 10

    readiness_pct = round(total_score / max_score * 100) if max_score > 0 else 0

    if readiness_pct >= 80:
        verdict = 'READY — Data is suitable for analysis and decision-making.'
        status = 'ready'
    elif readiness_pct >= 60:
        verdict = 'CAUTION — Data can be analyzed but with noted limitations.'
        status = 'caution'
    else:
        verdict = 'NOT READY — Significant data quality issues should be addressed first.'
        status = 'not_ready'

    return {
        'readiness_pct': readiness_pct,
        'status': status,
        'verdict': verdict,
        'checks': checks,
    }


def _fmt_count(n):
    """Format a count with K/M suffix."""
    if n >= 1_000_000:
        return f'{n/1_000_000:.1f}M'
    if n >= 1_000:
        return f'{n/1_000:.1f}K'
    return str(n)


def _fmt_num(val):
    """Format a number for display."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return '—'
    v = float(val)
    if abs(v) >= 1e6:
        return f'{v/1e6:.1f}M'
    if abs(v) >= 1e3:
        return f'{v/1e3:.1f}K'
    if abs(v) < 0.01 and v != 0:
        return f'{v:.4f}'
    return f'{v:.2f}'
