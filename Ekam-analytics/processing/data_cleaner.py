"""
Prototype Data Cleaner — Prepares data for charting with outlier capping,
null handling, and rare category grouping. Returns cleaned data + report.
"""
import logging
import numpy as np
import pandas as pd

logger = logging.getLogger('c2d.cleaner')


def clean_for_charting(df, schema):
    """
    Clean data for better chart readability.
    Returns: { cleaned_df, report }
    """
    cleaned = df.copy()
    report = {
        'outliers_capped': {},
        'nulls_handled': {},
        'categories_grouped': {},
        'total_modifications': 0,
    }

    columns_info = schema.get('columns', {})
    separated = schema.get('separated', {})

    # ── Impute Missing Values for Charting ──
    for col in separated.get('numeric', []):
        if col in df.columns and cleaned[col].isnull().sum() > 0:
            median_val = cleaned[col].median()
            if pd.notna(median_val):
                cleaned[col] = cleaned[col].fillna(median_val)
                report['nulls_handled'][col] = {'action': 'imputed_median'}

    for col in separated.get('categorical', []):
        if col in df.columns and cleaned[col].isnull().sum() > 0:
            mode_val = cleaned[col].mode()
            if not mode_val.empty:
                cleaned[col] = cleaned[col].fillna(mode_val[0])
                report['nulls_handled'][col] = {'action': 'imputed_mode'}
            else:
                cleaned[col] = cleaned[col].fillna('Unknown')
                report['nulls_handled'][col] = {'action': 'imputed_unknown'}

    # Skip aggressive outlier capping if dataset is too small
    if len(cleaned) < 10:
        return cleaned, report

    # ── Cap numeric outliers at IQR fences ──
    for col in separated.get('numeric', []):
        if col not in cleaned.columns:
            continue
        info = columns_info.get(col, {})
        if info.get('role') in ('ID', 'CONSTANT', 'EXCLUDE'):
            continue

        series = pd.to_numeric(cleaned[col], errors='coerce')
        q1 = series.quantile(0.25)
        q3 = series.quantile(0.75)
        iqr = q3 - q1
        if iqr == 0:
            continue

        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        outlier_mask = (series < lower) | (series > upper)
        count = int(outlier_mask.sum())

        if count > 0:
            cleaned[col] = series.clip(lower=lower, upper=upper)
            report['outliers_capped'][col] = {
                'count': count,
                'lower_fence': round(float(lower), 2),
                'upper_fence': round(float(upper), 2),
            }
            report['total_modifications'] += count

    # ── Group rare categories (< 2% frequency) into "Other" ──
    for col in separated.get('categorical', []):
        if col not in cleaned.columns:
            continue
        info = columns_info.get(col, {})
        if info.get('role') in ('ID', 'CONSTANT', 'EXCLUDE'):
            continue

        vc = cleaned[col].value_counts(normalize=True)
        rare = vc[vc < 0.02].index.tolist()
        if len(rare) > 1:
            cleaned[col] = cleaned[col].replace(rare, 'Other')
            report['categories_grouped'][col] = {
                'rare_count': len(rare),
                'grouped_into': 'Other',
            }
            report['total_modifications'] += len(rare)

    # Note: Nulls drop logic moved up to imputation strategy
    
    return cleaned, report


def get_cleaning_summary(report):
    """Generate a human-readable cleaning summary."""
    parts = []
    n_outlier_cols = len(report.get('outliers_capped', {}))
    total_outliers = sum(v['count'] for v in report.get('outliers_capped', {}).values())
    n_grouped_cols = len(report.get('categories_grouped', {}))
    n_null_cols = len(report.get('nulls_handled', {}))

    if total_outliers > 0:
        parts.append(f"{total_outliers} outliers capped in {n_outlier_cols} column(s)")
    if n_grouped_cols > 0:
        parts.append(f"Rare categories grouped in {n_grouped_cols} column(s)")
    if n_null_cols > 0:
        parts.append(f"{n_null_cols} column(s) have missing values (excluded from charts)")

    if not parts:
        return "No cleaning needed — data is already clean."
    return " • ".join(parts)
