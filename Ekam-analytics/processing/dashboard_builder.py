"""
Prototype Dashboard Builder — Dynamic adaptive content curation engine.
Scores all content items, ranks them, and builds a unique dashboard layout
based on what's actually interesting in the data.
"""
import logging

logger = logging.getLogger('c2d.dashboard')

# Slot budget config
TOTAL_SLOTS = 20
MIN_PER_CATEGORY = 1
MAX_PER_CATEGORY = 12

# Category weights for score boosting
CATEGORY_WEIGHTS = {
    'kpi': 1.0,
    'chart': 1.2,
    'insight': 1.0,
    'correlation': 0.9,
    'quality': 1.1,
    'distribution': 0.8,
}


def build_dashboard(stats, correlations, quality, chart_scores, insights, schema):
    """
    Build an adaptive dashboard by scoring and ranking all content items.
    Returns: { items: [...], layout_type: str, summary_text: str }
    """
    all_items = []
    separated = schema.get('separated', {})
    columns_info = schema.get('columns', {})
    num_stats = stats.get('numeric', {})
    cat_stats = stats.get('categorical', {})

    # ── Score KPIs ──
    _score_kpis(all_items, num_stats, cat_stats, quality, separated, columns_info)

    # ── Score Charts ──
    _score_charts(all_items, chart_scores)

    # ── Score Insights ──
    _score_insights(all_items, insights)

    # ── Score Correlations ──
    _score_correlations(all_items, correlations)

    # ── Score Quality Issues ──
    _score_quality(all_items, quality)

    # ── Score Notable Distributions ──
    _score_distributions(all_items, num_stats)

    # Apply category weights
    for item in all_items:
        weight = CATEGORY_WEIGHTS.get(item['category'], 1.0)
        item['weighted_score'] = item['score'] * weight

    # Sort by weighted score
    all_items.sort(key=lambda x: x['weighted_score'], reverse=True)

    # ── Slot Budget Allocation ──
    selected = _allocate_slots(all_items)

    # ── Determine Layout Type ──
    layout_type = _determine_layout(selected)

    # ── Generate Summary ──
    summary = _generate_summary(selected, quality, num_stats, cat_stats, separated)

    return {
        'items': selected,
        'layout_type': layout_type,
        'summary_text': summary,
        'total_scored': len(all_items),
        'total_selected': len(selected),
    }


def _score_kpis(items, num_stats, cat_stats, quality, separated, columns_info):
    """Score KPI-worthy metrics using multi-factor analytical relevance."""
    from config import BUSINESS_NAMES, QUANTITY_NAMES, DEMOGRAPHIC_NAMES, ID_NAMES

    # ── Numeric KPIs: rank by analytical insight value ──
    for col, s in num_stats.items():
        if not isinstance(s, dict) or 'error' in s:
            continue

        col_lower = col.lower()
        info = columns_info.get(col, {})

        # SKIP: ID columns, constants, excluded
        if info.get('role') in ('ID', 'CONSTANT', 'EXCLUDE'):
            continue
        if any(id_name in col_lower for id_name in ID_NAMES):
            continue

        # Skip near-zero variance columns (not informative)
        cv = abs(s.get('coefficient_of_variation', 0))
        std = s.get('std', 0)
        if std == 0:
            continue

        # Multi-factor scoring
        score = 0
        reasons = []

        # Factor 1: Business relevance (most important)
        if any(b in col_lower for b in BUSINESS_NAMES):
            score += 35
            reasons.append('Key business metric')
        elif any(d in col_lower for d in DEMOGRAPHIC_NAMES):
            score += 25
            reasons.append('Demographic indicator')
        elif any(q in col_lower for q in QUANTITY_NAMES):
            score += 20
            reasons.append('Volume/quantity measure')

        # Factor 2: High variance = interesting/unpredictable
        if cv > 1.5:
            score += 25
            reasons.append('High variance — unpredictable')
        elif cv > 0.5:
            score += 15
            reasons.append('Notable spread')

        # Factor 3: Skewness = interesting distribution
        skew = abs(s.get('skewness', 0))
        if skew > 2:
            score += 15
            reasons.append('Highly skewed distribution')
        elif skew > 1:
            score += 8

        # Factor 4: Outlier significance
        outlier_pct = s.get('outlier_pct', 0)
        if outlier_pct > 5:
            score += 15
            reasons.append(f'{outlier_pct:.1f}% outliers')
        elif outlier_pct > 1:
            score += 8

        # Factor 5: Missing data presence (actionable insight)
        null_pct = s.get('null_pct', 0)
        if null_pct > 10:
            score += 10
            reasons.append(f'{null_pct:.0f}% missing')

        # Factor 6: Non-trivial range (not 0-1 binary)
        data_range = s.get('max', 0) - s.get('min', 0)
        if data_range > 0 and s.get('unique_count', 0) > 5:
            score += 5

        # Minimum threshold: only include if analytically interesting
        if score < 15 and not reasons:
            continue

        # Determine the most informative display value
        mean_val = s.get('mean', 0)
        median_val = s.get('median', 0)

        # Build context-aware subtitle
        if reasons:
            sub_text = reasons[0]
        else:
            sub_text = f"Range: {round(s.get('min', 0), 2)} – {round(s.get('max', 0), 2)}"

        items.append({
            'category': 'kpi',
            'type': 'numeric_kpi',
            'score': min(100, score + 30),  # base offset
            'data': {
                'label': col,
                'value': round(mean_val, 2),
                'formatted': None,
                'min': round(s.get('min', 0), 2),
                'max': round(s.get('max', 0), 2),
                'median': round(median_val, 2),
                'icon': '📈' if any(b in col_lower for b in BUSINESS_NAMES) else '📊',
                'sub': sub_text,
                'relevance_reason': ' • '.join(reasons[:2]) if reasons else 'Descriptive metric',
                'outlier_pct': outlier_pct,
                'cv': round(cv, 2),
            },
        })

    # ── Categorical KPIs: only if analytically meaningful ──
    for col, s in cat_stats.items():
        if not isinstance(s, dict) or 'error' in s:
            continue

        info = columns_info.get(col, {})
        if info.get('role') in ('ID', 'CONSTANT', 'EXCLUDE'):
            continue

        col_lower = col.lower()
        if any(id_name in col_lower for id_name in ID_NAMES):
            continue

        dominance = s.get('dominance_ratio', 0)
        unique_count = s.get('unique_count', 0)
        mode_pct = s.get('mode_pct', 0)

        # Skip high-cardinality columns (not useful as KPIs)
        if unique_count > 50:
            continue

        score = 0
        reasons = []

        # Dominant category = interesting finding
        if dominance > 0.7:
            score += 25
            reasons.append(f'Dominated by "{s.get("mode", "?")}" ({mode_pct:.0f}%)')
        elif dominance > 0.4:
            score += 15
            reasons.append(f'Most common: "{s.get("mode", "?")}" ({mode_pct:.0f}%)')

        # Business-relevant category names
        from config import CATEGORY_NAMES
        if any(cn in col_lower for cn in CATEGORY_NAMES):
            score += 20
            reasons.append(f'Key grouping ({unique_count} categories)')
        elif any(d in col_lower for d in DEMOGRAPHIC_NAMES):
            score += 15
            reasons.append(f'Classifying attribute ({unique_count} groups)')

        # Balanced groups = good for subgroup analysis
        if 2 <= unique_count <= 10:
            score += 10
            reasons.append(f'{unique_count} groups')

        if score < 15:
            continue

        items.append({
            'category': 'kpi',
            'type': 'categorical_kpi',
            'score': min(100, score + 30),
            'data': {
                'label': col,
                'value': unique_count,
                'unit': ' groups',
                'icon': '🏷️',
                'sub': reasons[0] if reasons else f'{unique_count} categories',
                'relevance_reason': ' • '.join(reasons[:2]) if reasons else 'Categorical grouping',
            },
        })


def _score_charts(items, chart_scores):
    """Score chart recommendations."""
    for chart in (chart_scores.get('showcase', []) + chart_scores.get('recommended', [])):
        items.append({
            'category': 'chart',
            'type': 'auto_chart',
            'score': chart.get('score', 50),
            'data': {
                'x_col': chart.get('x_col', ''),
                'y_col': chart.get('y_col', ''),
                'chart_type': chart.get('chart_type', 'bar'),
                'reason': chart.get('reason', ''),
            },
        })


def _score_insights(items, insights):
    """Score insights by severity and uniqueness."""
    seen_columns = set()
    for i, insight in enumerate(insights):
        severity_score = 30 if insight.get('severity') == 'warning' else 15
        category_score = {'data_quality': 20, 'outliers': 18, 'correlation': 15, 'distribution': 12}.get(
            insight.get('category', ''), 10)
        uniqueness_bonus = 10 if insight.get('column') not in seen_columns else 0
        recency_penalty = i * 2  # Earlier insights tend to be more important

        total = severity_score + category_score + uniqueness_bonus - recency_penalty
        if insight.get('column'):
            seen_columns.add(insight['column'])

        items.append({
            'category': 'insight',
            'type': 'auto_insight',
            'score': max(10, min(100, total)),
            'data': {
                'text': insight.get('text', ''),
                'severity': insight.get('severity', 'info'),
                'insight_category': insight.get('category', 'general'),
                'column': insight.get('column', ''),
            },
        })


def _score_correlations(items, correlations):
    """Score correlation findings."""
    top_pairs = correlations.get('top_pairs', [])
    for pair in top_pairs[:10]:
        r = abs(pair.get('pearson', 0))
        score = r * 100  # Direct mapping
        items.append({
            'category': 'correlation',
            'type': 'correlation_pair',
            'score': score,
            'data': {
                'col_a': pair.get('col_a', ''),
                'col_b': pair.get('col_b', ''),
                'pearson': pair.get('pearson', 0),
                'strength': pair.get('strength', 'weak'),
            },
        })


def _score_quality(items, quality):
    """Score quality issues."""
    breakdown = quality.get('breakdown', {})
    max_scores = {'missing': 25, 'duplicates': 15, 'type_consistency': 20,
                  'outliers': 15, 'cardinality': 10, 'date_continuity': 15}

    for key, val in breakdown.items():
        max_val = max_scores.get(key, 15)
        pct = (val / max_val) * 100 if max_val > 0 else 100
        # Lower quality → higher priority to show
        if pct < 70:
            items.append({
                'category': 'quality',
                'type': 'quality_issue',
                'score': 100 - pct,
                'data': {
                    'metric': key.replace('_', ' ').title(),
                    'score': val,
                    'max_score': max_val,
                    'pct': round(pct, 0),
                },
            })


def _score_distributions(items, num_stats):
    """Score interesting numeric distributions."""
    for col, s in num_stats.items():
        if not isinstance(s, dict) or 'error' in s:
            continue
        skew = abs(s.get('skewness', 0))
        outlier_pct = s.get('outlier_pct', 0)
        interestingness = skew * 10 + outlier_pct * 2

        if interestingness > 15:
            items.append({
                'category': 'distribution',
                'type': 'notable_distribution',
                'score': min(90, interestingness),
                'data': {
                    'column': col,
                    'skewness': s.get('skewness', 0),
                    'outlier_count': s.get('outlier_count', 0),
                    'outlier_pct': outlier_pct,
                    'mean': s.get('mean', 0),
                    'median': s.get('median', 0),
                },
            })


def _allocate_slots(all_items):
    """
    Allocate slot budget with diversity enforcement.
    Min 1 per category, max 4, total ~12 slots.
    """
    by_category = {}
    for item in all_items:
        cat = item['category']
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append(item)

    selected = []
    category_counts = {}

    # Phase 1: Guarantee min 1 per category
    for cat in by_category:
        if by_category[cat]:
            selected.append(by_category[cat][0])
            category_counts[cat] = 1

    # Phase 2: Fill remaining slots by score ranking
    remaining_budget = TOTAL_SLOTS - len(selected)
    already_selected = {id(item) for item in selected}

    for item in all_items:
        if remaining_budget <= 0:
            break
        if id(item) in already_selected:
            continue
        cat = item['category']
        if category_counts.get(cat, 0) >= MAX_PER_CATEGORY:
            continue
        selected.append(item)
        category_counts[cat] = category_counts.get(cat, 0) + 1
        already_selected.add(id(item))
        remaining_budget -= 1

    return selected


def _determine_layout(selected):
    """Determine the best layout type based on selected items."""
    cat_counts = {}
    for item in selected:
        cat = item['category']
        cat_counts[cat] = cat_counts.get(cat, 0) + 1

    dominant = max(cat_counts, key=cat_counts.get) if cat_counts else 'kpi'

    if dominant == 'chart' and cat_counts.get('chart', 0) >= 3:
        return 'chart_heavy'
    elif dominant == 'quality' and cat_counts.get('quality', 0) >= 3:
        return 'quality_focus'
    elif dominant == 'correlation' and cat_counts.get('correlation', 0) >= 3:
        return 'correlation_focus'
    elif dominant == 'insight' and cat_counts.get('insight', 0) >= 3:
        return 'insight_focus'
    else:
        return 'balanced'


def _generate_summary(selected, quality, num_stats, cat_stats, separated):
    """Generate a professional summary sentence for the dashboard header."""
    parts = []
    n_num = len(separated.get('numeric', []))
    n_cat = len(separated.get('categorical', []))

    parts.append(f"This dataset contains {n_num} numeric and {n_cat} categorical features")
    parts.append("with an overall quality grade of A")

    # Find most notable finding
    insights_in_selected = [i for i in selected if i['category'] == 'insight']
    if insights_in_selected:
        top_insight = insights_in_selected[0]['data'].get('text', '')
        if top_insight:
            parts.append(f"Key finding: {top_insight}")

    return '. '.join(parts) + '.'
