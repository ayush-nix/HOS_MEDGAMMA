"""
C2D Descriptive Statistics Engine — Full statistical profiling.
Numeric: mean, median, std, var, skew, kurtosis, percentiles, IQR, outliers.
Categorical: frequency, entropy, dominance, rare categories.
Datetime: range, gaps, frequency, monotonicity.
"""
import logging
import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

logger = logging.getLogger('c2d.stats')


def compute_descriptive_stats(df, schema):
    """
    Compute full descriptive statistics based on inferred schema.
    Returns dict with numeric_stats, categorical_stats, datetime_stats.
    """
    result = {
        'numeric': {},
        'categorical': {},
        'datetime': {},
        'boolean': {},
    }

    separated = schema.get('separated', {})

    # Numeric columns
    for col in separated.get('numeric', []):
        if col in df.columns:
            result['numeric'][col] = _numeric_stats(df[col])

    # Categorical columns
    for col in separated.get('categorical', []):
        if col in df.columns:
            result['categorical'][col] = _categorical_stats(df[col])

    # Boolean columns
    for col in separated.get('boolean', []):
        if col in df.columns:
            result['boolean'][col] = _boolean_stats(df[col])

    # Datetime columns
    for col in separated.get('datetime', []):
        if col in df.columns:
            result['datetime'][col] = _datetime_stats(df[col])

    return result


def _numeric_stats(series):
    """Full numeric column statistics."""
    total = len(series)
    coerced = pd.to_numeric(series, errors='coerce')
    null_count = int(coerced.isna().sum())
    s = coerced.dropna()

    if len(s) == 0:
        return {'error': 'No valid numeric values', 'null_count': null_count, 'total_count': total}

    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1

    # Outlier detection (IQR method)
    lower_fence = q1 - 1.5 * iqr
    upper_fence = q3 + 1.5 * iqr
    outliers = s[(s < lower_fence) | (s > upper_fence)]

    # Skewness & Kurtosis
    skew_val = float(scipy_stats.skew(s, nan_policy='omit'))
    kurt_val = float(scipy_stats.kurtosis(s, nan_policy='omit'))

    # Histogram — 20 bins for inline visualization
    try:
        n_bins = min(20, max(5, int(np.sqrt(len(s)))))
        hist_counts, hist_edges = np.histogram(s, bins=n_bins)
        hist_bins = [round(float(e), 4) for e in hist_edges]
        hist_values = [int(c) for c in hist_counts]
    except Exception:
        hist_bins, hist_values = [], []

    return {
        'count': int(s.count()),
        'total_count': total,
        'null_count': null_count,
        'mean': round(float(s.mean()), 4),
        'median': round(float(s.median()), 4),
        'std': round(float(s.std()), 4),
        'variance': round(float(s.var()), 4),
        'min': round(float(s.min()), 4),
        'max': round(float(s.max()), 4),
        'range': round(float(s.max() - s.min()), 4),
        'q1': round(q1, 4),
        'q3': round(q3, 4),
        'iqr': round(iqr, 4),
        'skewness': round(skew_val, 4),
        'kurtosis': round(kurt_val, 4),
        'p5': round(float(s.quantile(0.05)), 4),
        'p25': round(q1, 4),
        'p50': round(float(s.quantile(0.50)), 4),
        'p75': round(q3, 4),
        'p95': round(float(s.quantile(0.95)), 4),
        'outlier_count': int(len(outliers)),
        'outlier_pct': round(len(outliers) / max(1, len(s)) * 100, 2),
        'lower_fence': round(lower_fence, 4),
        'upper_fence': round(upper_fence, 4),
        'coefficient_of_variation': round(
            float(s.std() / s.mean()) if s.mean() != 0 else 0, 4
        ),
        'sum': round(float(s.sum()), 4),
        'zeros': int((s == 0).sum()),
        'zero_pct': round((s == 0).sum() / max(1, len(s)) * 100, 2),
        'negative_count': int((s < 0).sum()),
        'histogram_bins': hist_bins,
        'histogram_counts': hist_values,
    }


def _categorical_stats(series):
    """Full categorical column statistics."""
    total = len(series)
    null_count = int(series.isna().sum())
    s = series.dropna().astype(str)

    if len(s) == 0:
        return {'error': 'No valid values', 'null_count': null_count, 'total_count': total}

    vc = s.value_counts()
    vc_norm = s.value_counts(normalize=True)

    # Entropy
    probs = vc_norm.values
    entropy = float(-np.sum(probs * np.log2(probs + 1e-10)))

    # Dominance ratio
    dominance = float(vc_norm.iloc[0]) if len(vc_norm) > 0 else 0

    # Rare categories (< 1% frequency)
    rare = int((vc_norm < 0.01).sum())

    # Top 10 frequencies — as array for consistent JS consumption
    top_10 = [{'value': str(k), 'count': int(v), 'pct': round(v / len(s) * 100, 2)}
              for k, v in vc.head(10).items()]

    return {
        'count': int(len(s)),
        'total_count': total,
        'null_count': null_count,
        'unique_count': int(s.nunique()),
        'mode': str(vc.index[0]) if len(vc) > 0 else None,
        'mode_frequency': int(vc.iloc[0]) if len(vc) > 0 else 0,
        'mode_pct': round(dominance * 100, 2),
        'entropy': round(entropy, 4),
        'dominance_ratio': round(dominance, 4),
        'rare_category_count': rare,
        'top_values': top_10,
        'bottom_values': {str(k): int(v) for k, v in vc.tail(5).items()},
    }


def _boolean_stats(series):
    """Boolean column statistics."""
    s = series.dropna().astype(str).str.lower().str.strip()

    true_vals = {'true', 'yes', 'y', 't', '1', 'on'}
    false_vals = {'false', 'no', 'n', 'f', '0', 'off'}

    true_count = int(s.isin(true_vals).sum())
    false_count = int(s.isin(false_vals).sum())
    total = true_count + false_count

    return {
        'count': int(len(s)),
        'true_count': true_count,
        'false_count': false_count,
        'true_pct': round(true_count / max(1, total) * 100, 2),
        'false_pct': round(false_count / max(1, total) * 100, 2),
        'ratio': round(true_count / max(1, false_count), 4),
    }


def _datetime_stats(series):
    """Datetime column statistics."""
    try:
        dt = pd.to_datetime(series, errors='coerce')
    except Exception:
        return {'error': 'Cannot parse as datetime'}

    valid = dt.dropna()
    if len(valid) == 0:
        return {'error': 'No valid datetime values'}

    sorted_dt = valid.sort_values()
    diffs = sorted_dt.diff().dropna()

    # Frequency guess
    if len(diffs) > 0:
        mode_diff = diffs.mode()
        freq_guess = str(mode_diff.iloc[0]) if len(mode_diff) > 0 else 'irregular'
    else:
        freq_guess = 'single_value'

    # Gap detection
    if len(diffs) > 0:
        median_diff = diffs.median()
        gaps = diffs[diffs > median_diff * 3]
        gap_count = int(len(gaps))
    else:
        gap_count = 0

    return {
        'count': int(len(valid)),
        'start': str(valid.min()),
        'end': str(valid.max()),
        'span_days': int((valid.max() - valid.min()).days),
        'is_monotonic': bool(valid.is_monotonic_increasing),
        'frequency_guess': freq_guess,
        'gap_count': gap_count,
        'unique_dates': int(valid.nunique()),
    }
