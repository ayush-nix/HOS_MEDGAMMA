"""
C2D Insights Engine — Rule-based textual insight generation.
Produces auto-summaries per column and dataset from computed stats.
"""
import logging
import itertools

logger = logging.getLogger('c2d.insights')


def generate_insights(stats, correlations, schema, quality):
    """
    Generate human-readable textual insights from analytics results.
    Returns a list of insight dicts: [{text, category, severity, column}]
    """
    insights = []

    # ── Dataset-level insights ──
    overview = schema.get('overview', {})
    if overview.get('duplicate_pct', 0) > 5:
        insights.append({
            'text': f"Dataset has {overview['duplicate_pct']}% duplicate rows "
                    f"({overview['duplicate_rows']} duplicates out of {overview['rows']} rows)",
            'category': 'data_quality',
            'severity': 'warning' if overview['duplicate_pct'] > 10 else 'info',
        })

    # Quality score insight (dropped from textual insights as it's typically shown as a KPI)
    # We will let the KPI handling take care of overall dataset quality representation.

    # ── Numeric column insights ──
    num_stats = stats.get('numeric', {})
    for col, s in num_stats.items():
        if isinstance(s, dict) and 'error' not in s:
            # Skewness
            skew = s.get('skewness', 0)
            if abs(skew) > 2:
                direction = 'higher' if skew > 0 else 'lower'
                insights.append({
                    'text': f"Most values in '{col}' are concentrated at the {direction} end of its range. "
                            f"The median ({s.get('median', 'N/A')}) is a better typical value than the average.",
                    'category': 'distribution',
                    'severity': 'info',
                    'column': col,
                })
            elif abs(skew) > 1:
                direction = 'higher' if skew > 0 else 'lower'
                insights.append({
                    'text': f"Values in '{col}' tend to cluster towards the {direction} side.",
                    'category': 'distribution',
                    'severity': 'info',
                    'column': col,
                })

            # Outliers
            outlier_pct = s.get('outlier_pct', 0)
            if outlier_pct > 5:
                insights.append({
                    'text': f"'{col}' has an unusually high number of extreme values ({outlier_pct:.1f}% of the data). "
                            "These outliers might skew overall averages.",
                    'category': 'outliers',
                    'severity': 'warning' if outlier_pct > 10 else 'info',
                    'column': col,
                })

            # Zeros
            zero_pct = s.get('zero_pct', 0)
            if zero_pct > 20:
                insights.append({
                    'text': f"'{col}' has {zero_pct:.1f}% zero values — may indicate missing data "
                            f"encoded as zeros",
                    'category': 'data_quality',
                    'severity': 'info',
                    'column': col,
                })

            # High CV (coefficient of variation)
            cv = abs(s.get('coefficient_of_variation', 0))
            if cv > 1.5:
                insights.append({
                    'text': f"Values in '{col}' vary drastically, meaning this metric is highly unpredictable.",
                    'category': 'distribution',
                    'severity': 'info',
                    'column': col,
                })

            # Negative values
            neg = s.get('negative_count', 0)
            if neg > 0 and s.get('min', 0) < 0:
                insights.append({
                    'text': f"'{col}' contains {neg} negative values (min={s.get('min', 'N/A')})",
                    'category': 'distribution',
                    'severity': 'info',
                    'column': col,
                })

    # ── Categorical column insights ──
    cat_stats = stats.get('categorical', {})
    for col, s in cat_stats.items():
        if isinstance(s, dict) and 'error' not in s:
            # Dominance — but skip if binary/trivial (≤3 unique values is obvious)
            dominance = s.get('dominance_ratio', 0)
            unique = s.get('unique_count', 1)
            if dominance > 0.8 and unique > 3:
                insights.append({
                    'text': f"'{col}' is dominated by '{s.get('mode', '?')}' "
                            f"({s.get('mode_pct', 0):.1f}% of values)",
                    'category': 'distribution',
                    'severity': 'warning',
                    'column': col,
                })
            elif dominance > 0.6 and unique > 5:
                top_vals = s.get('top_values', {})
                top_names = [str(k) for k in itertools.islice(top_vals.keys(), 3)]
                coverage = sum(v.get('pct', 0) for v in itertools.islice(top_vals.values(), 3) if isinstance(v, dict))
                # Only report if coverage is surprising (not all values already covered)
                if coverage < 95 and len(top_names) > 0:
                    insights.append({
                        'text': f"Top 3 values in '{col}' ({', '.join(top_names)}) "
                                f"cover {coverage:.1f}% of data",
                        'category': 'distribution',
                        'severity': 'info',
                        'column': col,
                    })

            # Rare categories
            rare = s.get('rare_category_count', 0)
            unique = s.get('unique_count', 1)
            if rare > 0 and rare / max(1, unique) > 0.5:
                insights.append({
                    'text': f"'{col}' has a long tail: {rare} of {unique} categories "
                            f"each appear in <1% of rows",
                    'category': 'distribution',
                    'severity': 'info',
                    'column': col,
                })

    # ── Correlation insights ──
    if correlations:
        top_pairs = correlations.get('top_pairs', [])
        for pair in top_pairs[:5]:
            r = pair.get('pearson', 0)
            if abs(r) >= 0.7:
                direction = 'increases' if r > 0 else 'decreases'
                insights.append({
                    'text': f"There is a strong mathematical relationship between '{pair['col_a']}' and '{pair['col_b']}'. "
                            f"When one increases, the other reliably {direction}.",
                    'category': 'correlation',
                    'severity': 'info',
                })
            elif abs(r) >= 0.5:
                direction = 'increases' if r > 0 else 'decreases'
                insights.append({
                    'text': f"There is a noticeable trend where as '{pair['col_a']}' increases, "
                            f"'{pair['col_b']}' typically {direction}.",
                    'category': 'correlation',
                    'severity': 'info',
                })

        # Cramér's V insights
        cramers = correlations.get('cramers_v', {})
        for pair in cramers.get('pairs', [])[:3]:
            v = pair.get('cramers_v', 0)
            if v >= 0.3:
                insights.append({
                    'text': f"There is a strong connection between a row's '{pair['col_a']}' and its '{pair['col_b']}' category.",
                    'category': 'correlation',
                    'severity': 'info',
                })

    # ── Missingness insights ──
    if correlations:
        miss = correlations.get('missingness', {})
        cols_with_nulls = miss.get('columns_with_nulls', [])
        if cols_with_nulls:
            per_col = miss.get('per_column', {})
            severe = [(c, per_col[c]['null_pct'])
                      for c in cols_with_nulls
                      if per_col.get(c, {}).get('null_pct', 0) > 30]
            if severe:
                severe.sort(key=lambda x: x[1], reverse=True)
                worst = severe[0]
                insights.append({
                    'text': f"'{worst[0]}' has {worst[1]:.1f}% missing values — "
                            f"highest in the dataset",
                    'category': 'data_quality',
                    'severity': 'warning',
                    'column': worst[0],
                })

    # ── Sort by severity ──
    severity_order = {'warning': 0, 'info': 1}
    insights.sort(key=lambda x: severity_order.get(x.get('severity', 'info'), 2))

    # ── Deduplicate by exact text ──
    seen_texts = set()
    cleaned_insights = []
    for insight in insights:
        if insight['text'] not in seen_texts:
            seen_texts.add(insight['text'])
            cleaned_insights.append(insight)

    return cleaned_insights
