"""
Key Driver Analysis — Identifies which columns most influence a target variable.
Uses correlation + variance analysis (no ML jargon). Works on any dataset size.
100% offline, no external APIs.
"""
import logging
import numpy as np
import pandas as pd

logger = logging.getLogger('prism.drivers')


def analyze_key_drivers(df, schema, stats):
    """
    For each numeric target column, identify the top driving factors.
    Returns: {
        targets: [
            {
                target: col_name,
                drivers: [ { column, influence_pct, relationship, detail } ],
                summary: str,
            }
        ]
    }
    """
    result = {'targets': [], 'warnings': []}

    columns_info = schema.get('columns', {})
    separated = schema.get('separated', {})
    num_cols = [c for c in separated.get('numeric', [])
                if c in df.columns and columns_info.get(c, {}).get('role')
                not in ('ID', 'CONSTANT', 'EXCLUDE')]
    cat_cols = [c for c in separated.get('categorical', [])
                if c in df.columns and columns_info.get(c, {}).get('role')
                not in ('ID', 'CONSTANT', 'EXCLUDE')]

    if len(num_cols) < 2 and len(cat_cols) == 0:
        result['warnings'].append('Need at least 2 analyzable columns for driver analysis')
        return result

    if len(df) < 5:
        result['warnings'].append('Dataset too small for reliable driver analysis (< 5 rows)')
        return result

    # ── Sample large datasets for speed ────────────────────
    SAMPLE_LIMIT = 10_000
    df_work = df
    if len(df) > SAMPLE_LIMIT:
        df_work = df.sample(n=SAMPLE_LIMIT, random_state=42)

    # Analyze top numeric columns as targets (max 5)
    target_cols = _select_targets(num_cols, columns_info, max_targets=5)

    for target in target_cols:
        drivers = _find_drivers(df_work, target, num_cols, cat_cols, columns_info)
        if drivers:
            summary = _summarize_drivers(target, drivers)
            result['targets'].append({
                'target': target,
                'drivers': drivers,
                'summary': summary,
            })

    return result


def _select_targets(num_cols, columns_info, max_targets=5):
    """Select the most interesting numeric columns as analysis targets."""
    from config import BUSINESS_NAMES, QUANTITY_NAMES

    scored = []
    for col in num_cols:
        info = columns_info.get(col, {})
        score = 0
        col_lower = col.lower()

        # Boost business-meaningful columns
        if any(name in col_lower for name in BUSINESS_NAMES):
            score += 5
        elif any(name in col_lower for name in QUANTITY_NAMES):
            score += 3

        # Prefer non-ID, non-constant columns with variance
        if info.get('role') == 'FEATURE':
            score += 2
        if info.get('unique_ratio', 0) < 0.9:
            score += 1

        scored.append((col, score))

    scored.sort(key=lambda x: x[1], reverse=True)
    return [c for c, _ in scored[:max_targets]]


def _find_drivers(df, target, num_cols, cat_cols, columns_info):
    """Find which columns most influence the target."""
    drivers = []
    target_series = pd.to_numeric(df[target], errors='coerce').dropna()

    if len(target_series) < 5:
        return drivers

    # ── Numeric-to-Numeric: Correlation-based influence ──
    for col in num_cols:
        if col == target:
            continue
        series = pd.to_numeric(df[col], errors='coerce')

        # Align on common non-null indices
        combined = pd.DataFrame({'target': target_series, 'feature': series}).dropna()
        if len(combined) < 5:
            continue

        try:
            corr = combined['target'].corr(combined['feature'])
        except Exception:
            continue

        if pd.isna(corr):
            continue

        abs_corr = abs(corr)
        if abs_corr < 0.05:
            continue

        relationship = 'positive' if corr > 0 else 'negative'
        strength = _strength_label(abs_corr)

        detail = _build_numeric_detail(col, target, corr, combined)

        drivers.append({
            'column': col,
            'type': 'numeric',
            'correlation': round(float(corr), 4),
            'abs_correlation': round(abs_corr, 4),
            'relationship': relationship,
            'strength': strength,
            'detail': detail,
        })

    # ── Categorical-to-Numeric: Group variance analysis ──
    for col in cat_cols:
        series = df[col].copy()
        combined = pd.DataFrame({'target': target_series, 'group': series}).dropna()

        if len(combined) < 5:
            continue

        groups = combined.groupby('group')['target']
        n_groups = groups.ngroups

        if n_groups < 2 or n_groups > 50:
            continue

        try:
            group_means = groups.mean()
            overall_mean = combined['target'].mean()
            overall_var = combined['target'].var()

            if overall_var == 0:
                continue

            # Eta-squared: proportion of variance explained by the grouping
            ss_between = sum(len(g) * (g.mean() - overall_mean) ** 2
                             for _, g in groups)
            ss_total = combined['target'].var() * (len(combined) - 1)
            eta_sq = ss_between / ss_total if ss_total > 0 else 0
            eta_sq = max(0, min(1, eta_sq))

            if eta_sq < 0.01:
                continue

            # Find the extreme groups
            best_group = group_means.idxmax()
            worst_group = group_means.idxmin()
            spread_pct = ((group_means.max() - group_means.min()) /
                          overall_mean * 100) if overall_mean != 0 else 0

            detail = (f'Groups under "{col}" explain {round(eta_sq * 100, 1)}% '
                      f'of variation in {target}. '
                      f'Highest: "{best_group}" (avg {_fmt(group_means.max())}), '
                      f'Lowest: "{worst_group}" (avg {_fmt(group_means.min())}). '
                      f'Spread: {round(abs(spread_pct), 1)}%.')

            strength = _strength_label(eta_sq ** 0.5)

            drivers.append({
                'column': col,
                'type': 'categorical',
                'eta_squared': round(float(eta_sq), 4),
                'abs_correlation': round(float(eta_sq ** 0.5), 4),
                'relationship': 'grouped',
                'strength': strength,
                'detail': detail,
                'group_stats': {
                    'n_groups': n_groups,
                    'best': {'name': str(best_group), 'mean': _fmt(group_means.max())},
                    'worst': {'name': str(worst_group), 'mean': _fmt(group_means.min())},
                    'spread_pct': round(abs(spread_pct), 1),
                },
            })
        except Exception as e:
            logger.debug(f"Driver analysis error for {col} → {target}: {e}")
            continue

    # Sort by influence and compute influence percentages
    drivers.sort(key=lambda d: d['abs_correlation'], reverse=True)
    drivers = drivers[:8]  # Top 8 drivers

    # Normalize to influence percentages
    total_corr = sum(d['abs_correlation'] for d in drivers)
    if total_corr > 0:
        for d in drivers:
            d['influence_pct'] = round(d['abs_correlation'] / total_corr * 100, 1)
    else:
        for d in drivers:
            d['influence_pct'] = 0

    return drivers


def _build_numeric_detail(col, target, corr, combined):
    """Build a plain-English detail string for a numeric driver."""
    abs_corr = abs(corr)
    direction = 'increases' if corr > 0 else 'decreases'

    if abs_corr >= 0.7:
        return (f'Strong link: as {col} rises, {target} {direction} proportionally '
                f'(r = {corr:.3f}). This is a key driver.')
    elif abs_corr >= 0.5:
        return (f'Notable link: {col} and {target} move {"together" if corr > 0 else "in opposite directions"} '
                f'(r = {corr:.3f}). Worth investigating.')
    elif abs_corr >= 0.3:
        return (f'Moderate link between {col} and {target} (r = {corr:.3f}). '
                f'Some influence but other factors also matter.')
    else:
        return (f'Weak but present: {col} has a slight {"positive" if corr > 0 else "negative"} '
                f'association with {target} (r = {corr:.3f}).')


def _strength_label(r):
    """Label the strength of a relationship."""
    if r >= 0.7:
        return 'strong'
    elif r >= 0.5:
        return 'notable'
    elif r >= 0.3:
        return 'moderate'
    elif r >= 0.1:
        return 'weak'
    return 'negligible'


def _summarize_drivers(target, drivers):
    """Generate a plain-English summary for a target."""
    if not drivers:
        return f'No significant drivers found for {target}.'

    top = drivers[0]
    summary = f'**{target}** is most influenced by **{top["column"]}** '

    if top['type'] == 'numeric':
        summary += f'({top["relationship"]} correlation, r = {top["correlation"]:.3f})'
    else:
        gs = top.get('group_stats', {})
        summary += f'(varies by group: "{gs.get("best", {}).get("name", "?")}" highest, '
        summary += f'"{gs.get("worst", {}).get("name", "?")}" lowest)'

    if len(drivers) > 1:
        others = [d['column'] for d in drivers[1:3]]
        summary += f'. Also influenced by: {", ".join(others)}.'
    else:
        summary += '.'

    return summary


def _fmt(val):
    """Format a numeric value for display."""
    if val is None or pd.isna(val):
        return '—'
    v = float(val)
    if abs(v) >= 1e6:
        return f'{v/1e6:.1f}M'
    if abs(v) >= 1e3:
        return f'{v/1e3:.1f}K'
    return f'{v:.2f}'
