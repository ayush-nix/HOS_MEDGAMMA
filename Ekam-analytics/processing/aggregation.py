"""
C2D Dynamic Aggregation Engine — Groupby with smart defaults.
Handles: count/sum/mean/median/min/max/std/nunique,
auto-resample for datetime X, auto top-K, auto-binning for numeric X.
"""
import logging
import numpy as np
import pandas as pd

from config import (
    TOP_K_DEFAULT, MAX_BAR_CATEGORIES,
)

logger = logging.getLogger('c2d.aggregation')


def aggregate(df, x_col, y_col=None, agg_func='count', top_k=TOP_K_DEFAULT,
              sort_order='desc', schema=None):
    """
    Dynamic aggregation engine.
    Returns: { labels, values, chart_suggestion, meta, warnings }
    """
    warnings = []
    meta = {}

    if x_col not in df.columns:
        raise ValueError(f"Column '{x_col}' not found")
    if y_col and y_col not in df.columns:
        raise ValueError(f"Column '{y_col}' not found")
    if y_col and y_col == x_col:
        raise ValueError("X and Y must be different columns")

    # Get column info from schema
    x_info = schema.get('columns', {}).get(x_col, {}) if schema else {}
    y_info = schema.get('columns', {}).get(y_col, {}) if schema and y_col else {}
    x_type = x_info.get('type', _guess_type(df[x_col]))
    y_type = y_info.get('type', _guess_type(df[y_col]) if y_col else None)

    # ── Validate aggregation function for Y type ──
    agg_func = agg_func.lower()
    if agg_func in ('avg', 'average'):
        agg_func = 'mean'

    valid_aggs = _get_valid_aggs(y_type)
    if agg_func not in valid_aggs:
        fallback = 'count'
        warnings.append(
            f"'{agg_func}' not valid for {y_type} column. Using '{fallback}'."
        )
        agg_func = fallback

    # ── Prepare X column ──
    work_df = df[[x_col] + ([y_col] if y_col else [])].copy()

    # Handle datetime X → resample
    if x_type == 'datetime':
        work_df, resample_info = _handle_datetime_x(work_df, x_col)
        warnings.extend(resample_info.get('warnings', []))
        meta['resample_freq'] = resample_info.get('freq', None)

    # Handle high-cardinality numeric X → bin
    elif x_type == 'numeric':
        unique_count = df[x_col].nunique()
        if unique_count > MAX_BAR_CATEGORIES:
            work_df, bin_info = _bin_numeric_x(work_df, x_col)
            warnings.append(f"Numeric X binned into {bin_info['n_bins']} groups")
            meta['binned'] = True

    # ── Perform aggregation ──
    if y_col is None or agg_func == 'count':
        grouped = work_df.groupby(x_col).size().reset_index(name='value')
        meta['agg_description'] = f'Count per {x_col}'
    elif agg_func == 'nunique':
        grouped = work_df.groupby(x_col)[y_col].nunique().reset_index(name='value')
        meta['agg_description'] = f'Unique {y_col} per {x_col}'
    else:
        # Convert Y to numeric for numeric aggs
        work_df[y_col] = pd.to_numeric(work_df[y_col], errors='coerce')
        grouped = work_df.groupby(x_col)[y_col].agg(agg_func).reset_index(name='value')
        meta['agg_description'] = f'{agg_func.title()} of {y_col} per {x_col}'

    # Drop NaN values in result
    grouped = grouped.dropna(subset=['value'])

    if len(grouped) == 0:
        return {
            'labels': [], 'values': [],
            'chart_suggestion': 'bar',
            'meta': meta,
            'warnings': warnings + ['No data after aggregation'],
        }

    # ── Sort ──
    ascending = sort_order.lower() == 'asc'
    if x_type == 'datetime':
        grouped = grouped.sort_values(x_col, ascending=True)
    else:
        grouped = grouped.sort_values('value', ascending=ascending)

    # ── Top-K handling ──
    total_groups = len(grouped)
    meta['total_groups'] = total_groups

    if total_groups > top_k and x_type != 'datetime':
        top = grouped.head(top_k)
        others_val = grouped.iloc[top_k:]['value'].sum() if agg_func in ('count', 'sum') else None
        grouped = top
        meta['truncated'] = True
        meta['shown_groups'] = top_k
        if others_val is not None:
            others_row = pd.DataFrame([{x_col: 'Others', 'value': others_val}])
            grouped = pd.concat([grouped, others_row], ignore_index=True)
            warnings.append(f"Showing top {top_k} of {total_groups} groups (+ Others)")
    else:
        meta['truncated'] = False
        meta['shown_groups'] = total_groups

    # ── Chart suggestion ──
    chart = _suggest_chart(x_type, y_type, total_groups, agg_func)

    # ── Build response ──
    labels = grouped[x_col].astype(str).tolist()
    values = grouped['value'].round(4).tolist()

    # Replace inf/NaN in values
    values = [None if (v is not None and (np.isinf(v) if isinstance(v, float) else False))
              else v for v in values]

    return {
        'labels': labels,
        'values': values,
        'chart_suggestion': chart,
        'meta': meta,
        'warnings': warnings,
    }


def _handle_datetime_x(work_df, x_col):
    """Convert datetime X and auto-resample."""
    info = {'warnings': []}

    work_df[x_col] = pd.to_datetime(work_df[x_col], errors='coerce')
    valid = work_df[x_col].dropna()

    if len(valid) == 0:
        info['warnings'].append("No valid datetime values")
        return work_df, info

    span_days = (valid.max() - valid.min()).days

    # Auto-select granularity
    if span_days <= 60:
        freq = 'D'
        label = 'daily'
    elif span_days <= 365:
        freq = 'W'
        label = 'weekly'
    elif span_days <= 365 * 3:
        freq = 'M'
        label = 'monthly'
    else:
        freq = 'Q'
        label = 'quarterly'

    info['freq'] = label
    info['warnings'].append(f"Auto-resampled to {label} ({freq})")

    # Format for display
    fmt_map = {'D': '%Y-%m-%d', 'W': '%Y-W%V', 'M': '%Y-%m', 'Q': '%Y-Q'}
    work_df[x_col] = work_df[x_col].dt.to_period(freq).astype(str)

    return work_df, info


def _bin_numeric_x(work_df, x_col, n_bins=15):
    """Bin numeric X into equal-width buckets."""
    numeric_vals = pd.to_numeric(work_df[x_col], errors='coerce')
    work_df[x_col] = pd.cut(numeric_vals, bins=n_bins, precision=1).astype(str)
    return work_df, {'n_bins': n_bins}


def _get_valid_aggs(y_type):
    """Return valid aggregation functions based on Y column type."""
    if y_type is None:
        return {'count'}
    if y_type == 'numeric':
        return {'count', 'sum', 'mean', 'median', 'min', 'max', 'std', 'nunique'}
    if y_type == 'boolean':
        return {'count', 'sum', 'mean', 'nunique'}
    if y_type in ('categorical', 'high_cardinality_categorical'):
        return {'count', 'nunique'}
    if y_type == 'datetime':
        return {'count', 'min', 'max', 'nunique'}
    return {'count', 'nunique'}


def _suggest_chart(x_type, y_type, n_groups, agg_func):
    """Suggest chart type based on context."""
    if x_type == 'datetime':
        return 'line'
    if x_type == 'numeric' and y_type == 'numeric' and agg_func != 'count':
        return 'scatter'
    if n_groups <= 8 and agg_func == 'count' and y_type is None:
        return 'pie'
    if n_groups > MAX_BAR_CATEGORIES:
        return 'horizontalBar'
    return 'bar'


def _guess_type(series):
    """Quick type guess for a series when schema is not available."""
    if series is None:
        return None
    try:
        pd.to_numeric(series, errors='raise')
        return 'numeric'
    except (ValueError, TypeError):
        pass
    try:
        pd.to_datetime(series, errors='raise')
        return 'datetime'
    except (ValueError, TypeError):
        pass
    return 'categorical'
