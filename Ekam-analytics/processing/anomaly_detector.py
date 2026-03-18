"""
Anomaly Detector — Statistical outlier detection for any dataset.
Flags unusual rows and columns using IQR, Z-score, categorical rarity,
and cross-column correlation-breaking analysis.
Handles: small (<50 rows), medium, and large datasets gracefully.
"""
import logging
import numpy as np
import pandas as pd
from config import BUSINESS_NAMES, QUANTITY_NAMES

logger = logging.getLogger('prism.anomaly')


def detect_anomalies(df, schema):
    """
    Detect anomalies across all columns.
    Returns: {
        summary: { total_flags, affected_rows, severity },
        numeric_anomalies: [ { column, type, count, details } ],
        categorical_anomalies: [ ... ],
        row_flags: [ { row_index, flags: [...] } ],  (top 50)
    }
    """
    result = {
        'summary': {'total_flags': 0, 'affected_rows': 0, 'severity': 'clean'},
        'numeric_anomalies': [],
        'categorical_anomalies': [],
        'row_flags': [],
        'warnings': [],
    }

    if len(df) < 3:
        result['warnings'].append('Dataset too small for anomaly detection (< 3 rows)')
        return result

    columns_info = schema.get('columns', {})
    separated = schema.get('separated', {})
    row_flag_map = {}  # row_index → list of flag dicts

    # ── Sample large datasets for speed ────────────────────
    SAMPLE_LIMIT = 10_000
    scale_factor = 1.0
    df_work = df
    if len(df) > SAMPLE_LIMIT:
        scale_factor = len(df) / SAMPLE_LIMIT
        df_work = df.sample(n=SAMPLE_LIMIT, random_state=42)

    # ── Numeric Anomalies ──────────────────────────────────
    for col in separated.get('numeric', []):
        if col not in df_work.columns:
            continue
        info = columns_info.get(col, {})
        if info.get('role') in ('ID', 'CONSTANT', 'EXCLUDE'):
            continue

        series = pd.to_numeric(df_work[col], errors='coerce')
        valid = series.dropna()

        if len(valid) < 5:
            continue

        anomalies = _detect_numeric_anomalies(valid, col, len(df_work))

        if anomalies:
            for a in anomalies:
                # Extrapolate counts back to full dataset size
                if scale_factor > 1.0 and 'count' in a:
                    a['count'] = int(a['count'] * scale_factor)
                result['numeric_anomalies'].append(a)
                result['summary']['total_flags'] += a.get('count', 0)

                # Track per-row flags for IQR outliers (sample only)
                if a['type'] == 'iqr_outlier' and 'indices' in a:
                    for idx in a['indices'][:100]:
                        row_flag_map.setdefault(idx, []).append({
                            'column': col,
                            'type': 'outlier',
                            'value': _safe_val(series, idx),
                            'reason': a.get('detail', 'Statistical outlier'),
                        })

    # ── Categorical Anomalies ──────────────────────────────
    for col in separated.get('categorical', []):
        if col not in df_work.columns:
            continue
        info = columns_info.get(col, {})
        if info.get('role') in ('ID', 'CONSTANT', 'EXCLUDE'):
            continue

        anomalies = _detect_categorical_anomalies(df_work[col], col, len(df_work))
        if anomalies:
            for a in anomalies:
                if scale_factor > 1.0 and 'count' in a:
                    a['count'] = int(a['count'] * scale_factor)
                result['categorical_anomalies'].append(a)
                result['summary']['total_flags'] += a.get('count', 0)

    # ── Cross-Column Correlation-Breaking Anomalies ────────
    _detect_cross_column_anomalies(
        df_work, separated, columns_info, result, row_flag_map, scale_factor
    )

    # ── Missing Value Patterns ─────────────────────────────
    null_cols = []
    for col in df_work.columns:
        null_pct = df_work[col].isnull().mean() * 100
        if null_pct > 0:
            null_cols.append({'column': col, 'null_pct': round(null_pct, 1)})

    if null_cols:
        # Check for rows with many missing values
        row_null_counts = df_work.isnull().sum(axis=1)
        threshold = max(2, len(df_work.columns) * 0.5)
        sparse_rows = row_null_counts[row_null_counts >= threshold]
        if len(sparse_rows) > 0:
            sparse_count = int(len(sparse_rows) * scale_factor)
            result['numeric_anomalies'].append({
                'column': '(multiple)',
                'type': 'sparse_rows',
                'count': sparse_count,
                'detail': f'{sparse_count} rows have ≥{int(threshold)} missing fields '
                          f'({round(len(sparse_rows)/len(df_work)*100, 1)}% of data)',
                'severity': 'warning' if len(sparse_rows) / len(df_work) > 0.05 else 'info',
            })
            result['summary']['total_flags'] += sparse_count

    # ── Build Row Flags (top 50 most flagged rows) ─────────
    if row_flag_map:
        sorted_rows = sorted(row_flag_map.items(), key=lambda x: len(x[1]), reverse=True)
        for row_idx, flags in sorted_rows[:50]:
            result['row_flags'].append({
                'row_index': int(row_idx),
                'flag_count': len(flags),
                'flags': flags[:5],  # max 5 flags per row
            })

    # ── Summary ────────────────────────────────────────────
    total = result['summary']['total_flags']
    pct = total / max(1, len(df)) * 100
    result['summary']['affected_rows'] = len(row_flag_map)
    result['summary']['affected_pct'] = round(pct, 1)

    if pct > 15:
        result['summary']['severity'] = 'critical'
    elif pct > 5:
        result['summary']['severity'] = 'warning'
    elif total > 0:
        result['summary']['severity'] = 'minor'
    else:
        result['summary']['severity'] = 'clean'

    result['summary']['verdict'] = _generate_verdict(result)

    return result


def _detect_numeric_anomalies(series, col_name, total_rows):
    """Detect outliers using IQR and Z-score methods."""
    anomalies = []

    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1

    mean_val = series.mean()
    std_val = series.std()

    # ── IQR Outliers ──
    if iqr > 0:
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        outlier_mask = (series < lower) | (series > upper)
        outlier_count = int(outlier_mask.sum())

        if outlier_count > 0:
            outlier_vals = series[outlier_mask]
            indices = outlier_vals.index.tolist()

            anomalies.append({
                'column': col_name,
                'type': 'iqr_outlier',
                'count': outlier_count,
                'pct': round(outlier_count / total_rows * 100, 1),
                'detail': f'{outlier_count} values outside [{round(lower, 2)}, {round(upper, 2)}]',
                'severity': 'warning' if outlier_count / total_rows > 0.05 else 'info',
                'bounds': {'lower': round(float(lower), 2), 'upper': round(float(upper), 2)},
                'extreme_values': {
                    'min_outlier': round(float(outlier_vals.min()), 4),
                    'max_outlier': round(float(outlier_vals.max()), 4),
                },
                'indices': indices[:100],
            })

    # ── Extreme Z-scores (> 3σ) ──
    if std_val > 0:
        z_scores = ((series - mean_val) / std_val).abs()
        extreme = z_scores[z_scores > 3]
        if len(extreme) > 0:
            anomalies.append({
                'column': col_name,
                'type': 'extreme_zscore',
                'count': int(len(extreme)),
                'detail': f'{len(extreme)} values exceed 3 standard deviations from mean',
                'severity': 'warning',
            })

    # ── Suspicious Zeros ──
    zero_pct = (series == 0).mean() * 100
    if 1 < zero_pct < 30 and series.median() > 0:
        # Non-trivial zero presence in a positive-only column
        anomalies.append({
            'column': col_name,
            'type': 'suspicious_zeros',
            'count': int((series == 0).sum()),
            'pct': round(zero_pct, 1),
            'detail': f'{round(zero_pct, 1)}% of values are exactly zero — may indicate missing data',
            'severity': 'info',
        })

    # ── Negative Values in Likely-Positive Column ──
    neg_count = int((series < 0).sum())
    pos_pct = (series > 0).mean()
    if neg_count > 0 and pos_pct > 0.90:
        anomalies.append({
            'column': col_name,
            'type': 'unexpected_negatives',
            'count': neg_count,
            'detail': f'{neg_count} negative values in a predominantly positive column '
                      f'(range: {round(float(series.min()), 2)} to {round(float(series.max()), 2)})',
            'severity': 'warning',
        })

    return anomalies


def _detect_categorical_anomalies(series, col_name, total_rows):
    """Detect unusual patterns in categorical columns."""
    anomalies = []
    s = series.dropna().astype(str)

    if len(s) == 0:
        return anomalies

    vc = s.value_counts()
    vc_norm = s.value_counts(normalize=True)

    # ── Dominant Value (>80%) ──
    if len(vc_norm) > 1 and vc_norm.iloc[0] > 0.80:
        anomalies.append({
            'column': col_name,
            'type': 'dominant_value',
            'count': int(vc.iloc[0]),
            'detail': f'"{vc.index[0]}" accounts for {round(vc_norm.iloc[0]*100, 1)}% of all values — '
                      f'low information content',
            'severity': 'info',
        })

    # ── Rare Values (<1%) ──
    rare_mask = vc_norm < 0.01
    rare_count = int(rare_mask.sum())
    if rare_count > 0 and len(vc) > 5:
        rare_names = vc[rare_mask].index.tolist()[:5]
        anomalies.append({
            'column': col_name,
            'type': 'rare_values',
            'count': rare_count,
            'detail': f'{rare_count} categories appear in <1% of rows '
                      f'(e.g., {", ".join(str(r) for r in rare_names)})',
            'severity': 'info',
            'examples': [str(r) for r in rare_names],
        })

    # ── Possible Typos (very similar values) ──
    if 3 <= len(vc) <= 200:
        typos = _find_similar_values(vc.index.tolist())
        if typos:
            anomalies.append({
                'column': col_name,
                'type': 'possible_typos',
                'count': len(typos),
                'detail': f'{len(typos)} pair(s) of values look similar — possible typos or inconsistencies',
                'severity': 'warning',
                'pairs': typos[:5],
            })

    return anomalies


def _find_similar_values(values):
    """Find pairs of values that differ by only 1-2 characters (possible typos)."""
    pairs = []
    str_vals = [str(v).lower().strip() for v in values]

    for i in range(len(str_vals)):
        for j in range(i + 1, min(i + 50, len(str_vals))):  # limit comparisons
            a, b = str_vals[i], str_vals[j]
            if a == b:
                continue
            # Simple Levenshtein-like check for short strings
            if len(a) > 2 and len(b) > 2 and abs(len(a) - len(b)) <= 2:
                diff = sum(1 for x, y in zip(a, b) if x != y) + abs(len(a) - len(b))
                if diff <= 2 and diff > 0:
                    pairs.append({'a': values[i], 'b': values[j]})
    return pairs


def _safe_val(series, idx):
    """Safely get a value from a series."""
    try:
        v = series.iloc[idx] if isinstance(idx, int) else series.loc[idx]
        return round(float(v), 4) if pd.notna(v) else None
    except Exception:
        return None


def _detect_cross_column_anomalies(df, separated, columns_info, result, row_flag_map, scale_factor):
    """
    Detect rows where strongly-correlated column pairs break their expected relationship.
    If columns A and B have |r| >= 0.6, fit a linear model and flag rows with residual > 3σ.
    """
    num_cols = [c for c in separated.get('numeric', [])
                if c in df.columns and columns_info.get(c, {}).get('role') not in
                ('ID', 'CONSTANT', 'NEAR_CONSTANT', 'EXCLUDE')]

    if len(num_cols) < 2 or len(df) < 20:
        return

    # Limit to avoid O(n^2) explosion
    check_cols = num_cols[:15]
    corr_pairs_checked = 0
    MAX_PAIRS = 10

    for i in range(len(check_cols)):
        if corr_pairs_checked >= MAX_PAIRS:
            break
        for j in range(i + 1, len(check_cols)):
            if corr_pairs_checked >= MAX_PAIRS:
                break

            col_a, col_b = check_cols[i], check_cols[j]
            try:
                a_vals = pd.to_numeric(df[col_a], errors='coerce')
                b_vals = pd.to_numeric(df[col_b], errors='coerce')
                valid_mask = a_vals.notna() & b_vals.notna()
                a_clean = a_vals[valid_mask].values
                b_clean = b_vals[valid_mask].values

                if len(a_clean) < 20:
                    continue

                # Skip constant/near-constant columns (spurious high r)
                if np.std(a_clean) < 1e-8 or np.std(b_clean) < 1e-8:
                    continue

                # Check correlation strength first (fast)
                r = float(np.corrcoef(a_clean, b_clean)[0, 1])
                if abs(r) < 0.6:
                    continue

                corr_pairs_checked += 1

                # Fit linear model and compute residuals
                coeffs = np.polyfit(a_clean, b_clean, deg=1)
                predicted = np.polyval(coeffs, a_clean)
                residuals = b_clean - predicted
                res_std = np.std(residuals)

                if res_std == 0:
                    continue

                # Flag rows with |residual| > 3σ
                z_residuals = np.abs(residuals / res_std)
                outlier_mask = z_residuals > 3
                outlier_count = int(outlier_mask.sum())

                if outlier_count > 0:
                    scaled_count = int(outlier_count * scale_factor)
                    result['numeric_anomalies'].append({
                        'column': f'{col_a} × {col_b}',
                        'type': 'correlation_break',
                        'count': scaled_count,
                        'detail': (f'{scaled_count} records break the strong correlation '
                                   f'(r={r:.2f}) between "{col_a}" and "{col_b}" — '
                                   f'these rows have unexpectedly different values'),
                        'severity': 'warning' if outlier_count / len(a_clean) > 0.03 else 'info',
                        'correlation': round(r, 4),
                        'columns': [col_a, col_b],
                    })
                    result['summary']['total_flags'] += scaled_count

                    # Track row flags
                    valid_indices = df.index[valid_mask]
                    outlier_indices = valid_indices[outlier_mask]
                    for idx in outlier_indices[:50]:
                        row_flag_map.setdefault(idx, []).append({
                            'column': f'{col_a} × {col_b}',
                            'type': 'correlation_break',
                            'reason': f'Breaks expected relationship between {col_a} and {col_b}',
                        })
            except Exception:
                continue


def _generate_verdict(result):
    """Generate a plain-English verdict."""
    total = result['summary']['total_flags']
    sev = result['summary']['severity']
    n_num = len(result['numeric_anomalies'])
    n_cat = len(result['categorical_anomalies'])

    if sev == 'clean':
        return 'No anomalies detected — data appears clean and consistent.'
    elif sev == 'minor':
        return f'Minor: {total} flags found across {n_num + n_cat} check(s). Data is mostly clean.'
    elif sev == 'warning':
        return (f'Attention: {total} anomalies detected. '
                f'Review {n_num} numeric and {n_cat} categorical findings before analysis.')
    else:
        return (f'Critical: {total} flags — {result["summary"]["affected_pct"]}% of rows affected. '
                f'Data quality review strongly recommended before drawing conclusions.')


def rank_top_anomalies(anomalies, n=5):
    """
    Rank all detected anomalies and return the top N most impactful ones for PDF reports.

    Composite impact score:
        0.35 * severity_score  (how serious is the anomaly?)
        0.25 * relevance_score (does it affect important data patterns?)
        0.20 * prevalence_score (how many records affected?)
        0.20 * uniqueness_score (is this a novel finding vs. common noise?)

    Diversity: max 2 anomalies per column to avoid repetition.
    """
    all_anomalies = []
    for a in anomalies.get('numeric_anomalies', []):
        all_anomalies.append({**a, 'source': 'numeric'})
    for a in anomalies.get('categorical_anomalies', []):
        all_anomalies.append({**a, 'source': 'categorical'})

    if not all_anomalies:
        return []

    total_rows = anomalies.get('summary', {}).get('total_flags', 1) or 1

    # Severity mapping
    severity_map = {'critical': 1.0, 'warning': 0.7, 'info': 0.3}

    # Type-based relevance — keys match ACTUAL detection type names
    type_relevance = {
        'iqr_outlier': 0.9,
        'extreme_zscore': 1.0,       # from _detect_numeric_anomalies
        'suspicious_zeros': 0.6,     # from _detect_numeric_anomalies
        'unexpected_negatives': 0.8, # from _detect_numeric_anomalies
        'sparse_rows': 0.8,         # from detect_anomalies main
        'correlation_break': 0.95,   # from cross-column detection
        'dominant_value': 0.5,       # from _detect_categorical_anomalies
        'rare_values': 0.6,          # from _detect_categorical_anomalies
        'possible_typos': 0.9,       # from _detect_categorical_anomalies
    }

    # Business-column boost: anomalies in important columns matter more
    business_tokens = BUSINESS_NAMES | QUANTITY_NAMES

    scored = []
    for a in all_anomalies:
        count = a.get('count', 0)
        col = a.get('column', '')
        atype = a.get('type', '')
        sev = a.get('severity', 'info')

        severity_score = severity_map.get(sev, 0.3)
        relevance_score = type_relevance.get(atype, 0.5)

        if count > 0:
            prevalence_score = min(1.0, np.log1p(count) / np.log1p(total_rows))
        else:
            prevalence_score = 0.0

        same_type_count = sum(1 for x in all_anomalies if x.get('type') == atype)
        uniqueness_score = 1.0 / max(1, same_type_count)

        # Business-column context boost (up to 0.15 extra)
        col_tokens = set(col.lower().replace('_', ' ').replace('-', ' ').split())
        biz_boost = 0.15 if (col_tokens & business_tokens) else 0.0

        composite = (
            0.30 * severity_score +
            0.25 * relevance_score +
            0.20 * prevalence_score +
            0.15 * uniqueness_score +
            0.10 * (1.0 if biz_boost > 0 else 0.0)
        ) + biz_boost * 0.5  # Extra weight for business columns
        composite = min(1.0, composite)

        if composite >= 0.7:
            impact_label = '\U0001f534 High Impact'
        elif composite >= 0.45:
            impact_label = '\U0001f7e0 Medium Impact'
        else:
            impact_label = '\U0001f7e1 Low Impact'

        scored.append({
            'column': col,
            'type': atype,
            'count': count,
            'detail': a.get('detail', ''),
            'severity': sev,
            'source': a.get('source', ''),
            'composite_score': round(composite, 4),
            'impact_label': impact_label,
            'explanation': _build_anomaly_explanation(a),
        })

    scored.sort(key=lambda x: x['composite_score'], reverse=True)

    # Diversity enforcement: max 2 anomalies per column
    top = []
    col_counts = {}
    for item in scored:
        col = item['column']
        current_count = col_counts.get(col, 0)
        if current_count >= 2:
            continue
        col_counts[col] = current_count + 1
        top.append(item)
        if len(top) >= n:
            break

    return top


def _build_anomaly_explanation(anomaly):
    """Build a human-readable explanation for a single anomaly finding."""
    atype = anomaly.get('type', '')
    col = anomaly.get('column', '')
    count = anomaly.get('count', 0)
    detail = anomaly.get('detail', '')

    # Always generate human explanation regardless of detail
    human = _human_explanation(atype, col, count, detail, anomaly)
    return human


def _human_explanation(atype, col, count, detail, anomaly):
    """
    Generate a plain-English explanation that any non-technical person can understand.
    Focus on: What happened? Why does it matter? What should I do?
    """
    explanations = {
        'iqr_outlier': (
            f'We found {count} unusual values in "{col}" that are significantly '
            f'higher or lower than what\'s typical in this data. Think of it like '
            f'finding a few test scores of 200 in a class where most students scored '
            f'between 60-90. These could be data entry mistakes, or genuinely '
            f'exceptional cases worth investigating.'
        ),
        'extreme_zscore': (
            f'{count} value(s) in "{col}" are extremely far from the average — '
            f'they fall in the most unusual 0.3% of all values. This is like '
            f'someone being 7 feet tall in a room of average-height people. '
            f'It\'s rare enough that it\'s worth checking if this is a typo or '
            f'a genuinely exceptional data point.'
        ),
        'suspicious_zeros': (
            f'"{col}" has some zero values, but most other values in this column '
            f'are positive numbers. These zeros might not be real zeros — they '
            f'could be missing data that was recorded as "0" instead of being '
            f'left blank. If so, they could skew your averages and totals.'
        ),
        'unexpected_negatives': (
            f'"{col}" has {count} negative values, but this column mostly contains '
            f'positive numbers. Negative values here seem unusual — like having a '
            f'negative age or negative price. Check if these are data entry errors '
            f'or if they represent something like returns or adjustments.'
        ),
        'sparse_rows': (
            f'{count} rows in your data have a large number of empty fields across '
            f'multiple columns. These incomplete records may not be reliable enough '
            f'to include in analysis since too much information is missing.'
        ),
        'correlation_break': (
            f'{count} records don\'t follow an otherwise strong pattern between two '
            f'related columns. Normally these columns move together very closely, '
            f'but these specific records are exceptions. They could indicate data '
            f'errors for those entries, or genuinely special situations that '
            f'deserve closer examination.'
        ),
        'dominant_value': (
            f'Almost all entries in "{col}" have the same value. When nearly '
            f'everything is identical, this column doesn\'t add much useful '
            f'information for analysis — it\'s like asking "what color is the sky?" '
            f'when the answer is always "blue."'
        ),
        'rare_values': (
            f'"{col}" contains {count} very uncommon categories that appear in '
            f'less than 1% of records. These might be typos, outdated categories, '
            f'or genuinely rare cases. Consider whether they should be grouped '
            f'together or investigated individually.'
        ),
        'possible_typos': (
            f'We found {count} pairs of values in "{col}" that look almost '
            f'identical — they differ by just 1-2 characters (like "Maneger" vs '
            f'"Manager"). These are likely spelling mistakes that should be '
            f'corrected for accurate analysis.'
        ),
    }
    return explanations.get(atype,
        f'An unusual pattern was detected in "{col}" affecting {count} records. '
        f'Review these entries to decide if they need attention.'
    )

