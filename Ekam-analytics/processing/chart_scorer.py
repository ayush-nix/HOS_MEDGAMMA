"""
C2D Chart Relevance Scoring — Decides which charts to showcase vs hide.
Implements the 6-factor scoring formula from the decision plan.
"""
import logging
import numpy as np
import pandas as pd
from scipy import stats as scipy_stats
from config import (
    SHOWCASE_THRESHOLD, RECOMMENDED_THRESHOLD, AVAILABLE_THRESHOLD,
    HIDDEN_THRESHOLD, MAX_PIE_SLICES, MAX_BAR_CATEGORIES,
    CRAMERS_V_SHOWCASE, CRAMERS_V_AVAILABLE,
    STRONG_CORRELATION, MODERATE_CORRELATION, WEAK_CORRELATION,
    BUSINESS_NAMES, QUANTITY_NAMES, TIME_NAMES, CATEGORY_NAMES,
    DEMOGRAPHIC_NAMES, ID_NAMES,
)

logger = logging.getLogger('c2d.chart_scorer')


def score_all_charts(df, schema, stats, correlations):
    """
    Enumerate all feasible chart combinations, score each, and tier them.
    Returns: {
        'showcase': [...],      # score >= 75
        'recommended': [...],   # score >= 50
        'available': [...],     # score >= 30
        'all_scored': [...],    # everything
    }
    """
    columns = schema.get('columns', {})
    separated = schema.get('separated', {})

    scored = []

    # Eligible columns (exclude IDs, constants, emails, URLs)
    eligible = []
    for col, info in columns.items():
        role = info.get('role', '')
        if role not in ('ID', 'CONSTANT', 'EXCLUDE', 'NEAR_CONSTANT'):
            eligible.append(col)

    # ── Single-column charts ──
    for col in eligible:
        info = columns[col]
        col_type = info.get('type', 'categorical')

        if col_type == 'numeric':
            # Histogram
            scored.append(_score_chart(
                'histogram', col, None, df, columns, stats, correlations, schema
            ))
            # Boxplot (if has outliers)
            scored.append(_score_chart(
                'boxplot', col, None, df, columns, stats, correlations, schema
            ))

        elif col_type in ('categorical', 'high_cardinality_categorical'):
            unique = info.get('unique_count', 0)
            if unique <= MAX_PIE_SLICES:
                scored.append(_score_chart(
                    'pie', col, None, df, columns, stats, correlations, schema
                ))
            scored.append(_score_chart(
                'bar_frequency', col, None, df, columns, stats, correlations, schema
            ))

        elif col_type == 'boolean':
            scored.append(_score_chart(
                'pie', col, None, df, columns, stats, correlations, schema
            ))

        elif col_type == 'datetime':
            scored.append(_score_chart(
                'line_count', col, None, df, columns, stats, correlations, schema
            ))

    # ── Two-column charts ──
    num_cols = [c for c in separated.get('numeric', []) if c in eligible]
    cat_cols = [c for c in separated.get('categorical', []) if c in eligible]
    bool_cols = [c for c in separated.get('boolean', []) if c in eligible]
    dt_cols = [c for c in separated.get('datetime', []) if c in eligible]

    # Numeric × Numeric (scatter)
    for i, col_a in enumerate(num_cols):
        for col_b in num_cols[i+1:]:
            scored.append(_score_chart(
                'scatter', col_a, col_b, df, columns, stats, correlations, schema
            ))

    # Categorical × Numeric (bar mean)
    for cat in cat_cols:
        for num in num_cols:
            scored.append(_score_chart(
                'bar_agg', cat, num, df, columns, stats, correlations, schema
            ))

    # Datetime × Numeric (line)
    for dt in dt_cols:
        for num in num_cols:
            scored.append(_score_chart(
                'line_ts', dt, num, df, columns, stats, correlations, schema
            ))

    # Categorical × Categorical (stacked bar) — filtered by Cramér's V
    for i, cat_a in enumerate(cat_cols):
        for cat_b in cat_cols[i+1:]:
            scored.append(_score_chart(
                'stacked_bar', cat_a, cat_b, df, columns, stats, correlations, schema
            ))

    # Boolean × Numeric (grouped comparison)
    for b in bool_cols:
        for num in num_cols:
            scored.append(_score_chart(
                'bar_agg', b, num, df, columns, stats, correlations, schema
            ))

    # ── Tier everything ──
    scored.sort(key=lambda x: x['score'], reverse=True)

    showcase = [c for c in scored if c['score'] >= SHOWCASE_THRESHOLD]
    recommended = [c for c in scored
                   if RECOMMENDED_THRESHOLD <= c['score'] < SHOWCASE_THRESHOLD]
    available = [c for c in scored
                 if AVAILABLE_THRESHOLD <= c['score'] < RECOMMENDED_THRESHOLD]

    return {
        'showcase': showcase[:15],  # cap to avoid overwhelming
        'recommended': recommended[:20],
        'available': available[:30],
        'all_scored': scored,
        'total_possible': len(scored),
        'showcase_count': len(showcase),
        'recommended_count': len(recommended),
    }


def _score_chart(chart_type, x_col, y_col, df, columns, stats, correlations, schema):
    """Score a single chart combination. Returns dict with score, tier, relevance_note, reason."""
    x_info = columns.get(x_col, {})
    y_info = columns.get(y_col, {}) if y_col else {}
    x_type = x_info.get('type', 'categorical')
    y_type = y_info.get('type', None) if y_col else None

    # Factor 1: Type compatibility (0–30)
    type_score = _type_compatibility(chart_type, x_type, y_type, x_info)

    # Factor 2: Statistical interest (0–30) + relevance note
    stat_score, relevance_note = _statistical_interest(
        chart_type, x_col, y_col, x_type, y_type, df, stats, correlations
    )

    # Factor 3: Cardinality feasibility (0–20)
    card_score = _cardinality_feasibility(x_info, x_type)

    # Factor 4: Data quality (0–10)
    qual_score = _data_quality_factor(x_info, y_info)

    # Factor 5: Role penalty (0–30, subtracted)
    penalty = _role_penalty(x_info, y_info)

    # Factor 6: Name bonus (0–10)
    name_score = _name_bonus(x_col, y_col)

    total = max(0, type_score + stat_score + card_score + qual_score - penalty + name_score)
    total = min(100, total)

    # Determine tier
    if total >= SHOWCASE_THRESHOLD:
        tier = 'showcase'
    elif total >= RECOMMENDED_THRESHOLD:
        tier = 'recommended'
    elif total >= AVAILABLE_THRESHOLD:
        tier = 'available'
    elif total >= HIDDEN_THRESHOLD:
        tier = 'hidden'
    else:
        tier = 'suppressed'

    # Generate human-readable reason
    reason = _generate_reason(chart_type, x_col, y_col, stat_score, type_score, relevance_note)

    return {
        'chart_type': chart_type,
        'x_col': x_col,
        'y_col': y_col,
        'score': total,
        'tier': tier,
        'relevance_note': relevance_note,
        'reason': reason,
        'breakdown': {
            'type_compat': type_score,
            'stat_interest': stat_score,
            'cardinality': card_score,
            'quality': qual_score,
            'penalty': penalty,
            'name_bonus': name_score,
        },
        'agg_func': 'count' if chart_type in ('bar_frequency', 'pie', 'line_count', 'stacked_bar', 'histogram') else 'mean',
        'sort_order': 'desc',
    }


def _type_compatibility(chart_type, x_type, y_type, x_info):
    """How well does this chart type match the column types?"""
    mapping = {
        ('histogram', 'numeric', None): 28,
        ('boxplot', 'numeric', None): 25,
        ('bar_frequency', 'categorical', None): 28,
        ('bar_frequency', 'high_cardinality_categorical', None): 18,
        ('pie', 'categorical', None): 22,
        ('pie', 'boolean', None): 24,
        ('line_count', 'datetime', None): 25,
        ('scatter', 'numeric', 'numeric'): 22,
        ('bar_agg', 'categorical', 'numeric'): 30,
        ('bar_agg', 'high_cardinality_categorical', 'numeric'): 20,
        ('bar_agg', 'boolean', 'numeric'): 26,
        ('line_ts', 'datetime', 'numeric'): 30,
        ('stacked_bar', 'categorical', 'categorical'): 15,
        ('stacked_bar', 'categorical', 'high_cardinality_categorical'): 8,
    }
    return mapping.get((chart_type, x_type, y_type), 5)


def _statistical_interest(chart_type, x_col, y_col, x_type, y_type,
                          df, stats, correlations):
    """
    Is there something statistically interesting?
    Returns (score, relevance_note) where relevance_note is a string badge.
    """
    score = 0
    relevance_note = ''

    # Numeric × Numeric: check Pearson correlation
    if x_type == 'numeric' and y_type == 'numeric' and correlations:
        found_r = None
        top_pairs = correlations.get('top_pairs', [])
        for pair in top_pairs:
            if {pair.get('col_a'), pair.get('col_b')} == {x_col, y_col}:
                found_r = abs(pair.get('pearson', 0))
                break

        if found_r is not None:
            if found_r >= 0.7:
                score += 20
                relevance_note = '🟢 Strong correlation (r={:.2f})'.format(found_r)
            elif found_r >= 0.5:
                score += 12
                relevance_note = '🟢 Moderate correlation (r={:.2f})'.format(found_r)
            elif found_r >= 0.3:
                score += 5
                relevance_note = '🟡 Weak correlation (r={:.2f})'.format(found_r)
            elif found_r >= 0.15:
                score += 0
                relevance_note = '🟡 Marginal relationship (r={:.2f})'.format(found_r)
            else:
                score -= 5  # soft penalty for negligible
                relevance_note = '⛔ Not Recommended — These columns have almost no statistical relationship (r={:.2f}). A chart would show random scatter with no meaningful pattern.'.format(found_r)
        else:
            # Not in top pairs = likely very weak
            score -= 3
            relevance_note = '⛔ Not Recommended — No notable correlation was found between these columns.'

    # Categorical × Numeric: check if group means differ (ANOVA)
    if x_type in ('categorical', 'boolean') and y_type == 'numeric':
        try:
            groups = df.groupby(x_col)[y_col].apply(
                lambda s: pd.to_numeric(s, errors='coerce').dropna()
            )
            valid_groups = [g.values for g in groups if len(g) >= 3]
            if len(valid_groups) >= 2:
                f_stat, p_val = scipy_stats.f_oneway(*valid_groups[:10])
                if p_val < 0.01:
                    score += 18
                    relevance_note = '🟢 Significant group differences (p<0.01)'
                elif p_val < 0.05:
                    score += 12
                    relevance_note = '🟢 Notable group differences (p<0.05)'
                elif p_val < 0.10:
                    score += 5
                    relevance_note = '🟡 Marginal group differences (p<0.10)'
                else:
                    score -= 5  # soft penalty
                    relevance_note = '⛔ Not Recommended — No meaningful difference exists between groups (p={:.2f}). The chart would look nearly identical across categories.'.format(p_val)
        except Exception:
            pass

    # Categorical × Categorical: Cramér's V
    if x_type in ('categorical',) and y_type in ('categorical',):
        found_v = None
        cramers = correlations.get('cramers_v', {})
        for pair in cramers.get('pairs', []):
            if {pair.get('col_a'), pair.get('col_b')} == {x_col, y_col}:
                found_v = pair.get('cramers_v', pair.get('v', 0))
                break

        if found_v is not None:
            if found_v >= 0.3:
                score += 15
                relevance_note = '🟢 Strong association (V={:.2f})'.format(found_v)
            elif found_v >= 0.2:
                score += 8
                relevance_note = '🟡 Moderate association (V={:.2f})'.format(found_v)
            elif found_v >= 0.10:
                score += 2
                relevance_note = '🟡 Weak association (V={:.2f})'.format(found_v)
            else:
                score -= 8  # soft penalty for independent categories
                relevance_note = '⛔ Not Recommended — These categories are statistically independent (V={:.2f}). There is no meaningful association to visualize.'.format(found_v)
        else:
            score -= 3
            relevance_note = '⛔ Not Recommended — No categorical association found between these columns.'

    # Numeric alone: check skewness and variability
    if y_col is None and x_type == 'numeric':
        num_stats = stats.get('numeric', {}).get(x_col, {})
        skew = abs(num_stats.get('skewness', 0))
        cv = abs(num_stats.get('coefficient_of_variation', 0))
        if skew > 1.5:
            score += 8
            relevance_note = '🟢 Interesting distribution (skew={:.1f})'.format(skew)
        if cv > 0.8:
            score += 5
            if not relevance_note:
                relevance_note = '🟢 High variability (CV={:.1f})'.format(cv)
        if num_stats.get('outlier_pct', 0) > 3:
            score += 5
            if not relevance_note:
                relevance_note = '🟡 Notable outliers ({:.1f}%)'.format(num_stats.get('outlier_pct', 0))
        if not relevance_note:
            relevance_note = '🟡 Standard distribution'

    # Categorical alone: check entropy
    if y_col is None and x_type in ('categorical',):
        cat_stats = stats.get('categorical', {}).get(x_col, {})
        entropy = cat_stats.get('entropy', 0)
        unique = cat_stats.get('unique_count', 0)
        if 2 <= unique <= 10 and entropy > 1:
            score += 8
            relevance_note = '🟢 Well-distributed categories'
        elif unique > 10:
            relevance_note = '🟡 High cardinality ({} unique)'.format(unique)
        else:
            relevance_note = '🟡 Low diversity'

    # Datetime charts are always relevant
    if x_type == 'datetime' or y_type == 'datetime':
        if not relevance_note:
            relevance_note = '🟢 Time-series data'

    return (min(30, max(-10, score)), relevance_note)


def _generate_reason(chart_type, x_col, y_col, stat_score, type_score, relevance_note):
    """Generate a human-readable reason for the chart recommendation."""
    if stat_score >= 15:
        quality = 'Highly relevant'
    elif stat_score >= 8:
        quality = 'Statistically relevant'
    elif stat_score >= 0:
        quality = 'Potentially informative'
    else:
        quality = 'Low relevance'

    if y_col:
        base = f'{quality} combination of {x_col} and {y_col}'
    else:
        base = f'{quality} visualization of {x_col}'

    if relevance_note:
        # Strip emoji prefix for the reason text
        clean_note = relevance_note.lstrip('🟢🟡⚪ ')
        base += f' — {clean_note}'

    return base


def _cardinality_feasibility(x_info, x_type):
    """Can we render this many groups meaningfully?"""
    unique = x_info.get('unique_count', 1)

    if x_type in ('datetime',):
        return 18  # datetime is always feasible with resampling

    if unique <= 1:
        return 0
    if unique <= 8:
        return 20
    if unique <= 20:
        return 17
    if unique <= 40:
        return 12
    if unique <= 100:
        return 7
    if unique <= 500:
        return 3
    return 1


def _data_quality_factor(x_info, y_info):
    """Both columns should have low null rates."""
    x_null = x_info.get('null_pct', 0)
    y_null = y_info.get('null_pct', 0) if y_info else 0

    max_null = max(x_null, y_null)
    if max_null < 5:
        return 10
    if max_null < 15:
        return 7
    if max_null < 30:
        return 4
    return 2


def _role_penalty(x_info, y_info):
    """Penalize ID, constant, free text columns."""
    penalty = 0
    for info in [x_info, y_info]:
        if not info:
            continue
        role = info.get('role', '')
        if role == 'ID':
            penalty += 30
        elif role == 'CONSTANT':
            penalty += 30
        elif role == 'NEAR_CONSTANT':
            penalty += 15
        elif role == 'FREE_TEXT':
            penalty += 25
        elif role == 'EXCLUDE':
            penalty += 30
        elif role == 'HIGH_CARD_CATEGORICAL':
            penalty += 10
    return min(30, penalty)


def _name_bonus(x_col, y_col):
    """Boost score for business-meaningful column names."""
    bonus = 0
    for col in [x_col, y_col]:
        if col is None:
            continue
        name_lower = col.lower()
        tokens = set(name_lower.replace('_', ' ').replace('-', ' ').split())

        if tokens & BUSINESS_NAMES:
            bonus += 5
        elif tokens & QUANTITY_NAMES:
            bonus += 4
        elif tokens & TIME_NAMES:
            bonus += 3
        elif tokens & CATEGORY_NAMES:
            bonus += 3
        elif tokens & DEMOGRAPHIC_NAMES:
            bonus += 4
        elif tokens & ID_NAMES:
            bonus -= 3

    return max(0, min(10, bonus))
