"""
C2D Data Quality Scoring — Health score (0–100) with breakdown and recommendations.
Now includes real values (actual counts) for each quality component.
"""
import logging
from typing import Dict, Any
import numpy as np
import pandas as pd

logger = logging.getLogger('c2d.quality')


def compute_quality_score(df, schema):
    """
    Compute data health score (0–100).
    Components: missing(25%), duplicates(15%), type_consistency(20%),
    outliers(15%), cardinality(10%), date_continuity(15%).
    
    Each component now includes real_values with affected/total/pct
    for transparent display on dashboard and PDF.
    """
    scores: Dict[str, Any] = {}
    recommendations = []
    real_values: Dict[str, Dict] = {}

    total_rows = len(df)
    total_cols_count = len(df.columns)
    total_cells = total_rows * total_cols_count

    # ── Missing values (25%) ──
    total_null_cells = int(df.isnull().sum().sum())
    null_pct = (total_null_cells / max(1, total_cells)) * 100
    if null_pct == 0:
        scores['missing'] = 25
    elif null_pct < 5:
        scores['missing'] = 22
    elif null_pct < 15:
        scores['missing'] = 17
    elif null_pct < 30:
        scores['missing'] = 10
        recommendations.append("Consider imputing or investigating columns with 15-30% missing data")
    elif null_pct < 50:
        scores['missing'] = 5
        recommendations.append("Significant missing data detected — review data collection process")
    else:
        scores['missing'] = 2
        recommendations.append("Majority of data is missing — dataset may be unreliable")

    real_values['missing'] = {
        'affected': total_null_cells,
        'total': total_cells,
        'pct': round(null_pct, 2),
        'unit': 'cells',
    }

    # ── Duplicates (15%) ──
    dup_count = int(df.duplicated().sum())
    dup_pct = (dup_count / max(1, total_rows)) * 100
    if dup_pct == 0:
        scores['duplicates'] = 15
    elif dup_pct < 1:
        scores['duplicates'] = 13
    elif dup_pct < 10:
        scores['duplicates'] = 9
        recommendations.append(f"{dup_pct:.1f}% duplicate rows — consider deduplication")
    elif dup_pct < 30:
        scores['duplicates'] = 5
        recommendations.append(f"High duplication rate ({dup_pct:.1f}%) — data may be log-style")
    else:
        scores['duplicates'] = 2
        recommendations.append(f"Extreme duplication ({dup_pct:.1f}%) — data may be corrupted")

    real_values['duplicates'] = {
        'affected': dup_count,
        'total': total_rows,
        'pct': round(dup_pct, 2),
        'unit': 'rows',
    }

    # ── Type consistency (20%) ──
    columns_info = schema.get('columns', {})
    total_cols = len(columns_info)
    high_confidence = sum(1 for c in columns_info.values()
                         if c.get('confidence', 0) >= 0.85)
    low_confidence_count = total_cols - high_confidence
    consistency_ratio = high_confidence / max(1, total_cols)
    scores['type_consistency'] = round(consistency_ratio * 20)

    if consistency_ratio < 0.7:
        recommendations.append("Some columns have ambiguous types — review schema inference results")

    real_values['type_consistency'] = {
        'affected': low_confidence_count,
        'total': total_cols,
        'pct': round((low_confidence_count / max(1, total_cols)) * 100, 2),
        'unit': 'columns',
    }

    # ── Outliers (15%) ──
    separated = schema.get('separated', {})
    num_cols = separated.get('numeric', [])
    total_outlier_count = 0
    total_valid_numeric = 0
    outlier_ratios = []
    if num_cols:
        for col in num_cols:
            if col in df.columns:
                s = pd.to_numeric(df[col], errors='coerce').dropna()
                if len(s) > 0:
                    total_valid_numeric += len(s)
                    q1, q3 = s.quantile(0.25), s.quantile(0.75)
                    iqr = q3 - q1
                    if iqr > 0:
                        outlier_count = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
                        total_outlier_count += outlier_count
                        outlier_ratios.append(outlier_count / len(s))

        if outlier_ratios:
            avg_outlier_ratio = np.mean(outlier_ratios)
            if avg_outlier_ratio < 0.01:
                scores['outliers'] = 15
            elif avg_outlier_ratio < 0.05:
                scores['outliers'] = 12
            elif avg_outlier_ratio < 0.10:
                scores['outliers'] = 8
                recommendations.append("Multiple columns have >5% outliers — consider investigation")
            else:
                scores['outliers'] = 4
                recommendations.append("High outlier rates — data may need cleaning")
        else:
            scores['outliers'] = 15
    else:
        scores['outliers'] = 15  # no numeric columns to check

    outlier_pct = (total_outlier_count / max(1, total_valid_numeric)) * 100 if total_valid_numeric > 0 else 0
    real_values['outliers'] = {
        'affected': total_outlier_count,
        'total': total_valid_numeric if total_valid_numeric > 0 else total_rows,
        'pct': round(outlier_pct, 2),
        'unit': 'values',
    }

    # ── Cardinality sanity (10%) ──
    id_cols = separated.get('id', [])
    constant_cols = separated.get('constant', [])
    problem_cols = len(id_cols) + len(constant_cols)
    useful_cols = total_cols - problem_cols
    cardinality_ratio = useful_cols / max(1, total_cols)
    scores['cardinality'] = round(cardinality_ratio * 10)

    if len(constant_cols) > 0:
        recommendations.append(f"{len(constant_cols)} constant column(s) found — these add no analytical value")

    real_values['cardinality'] = {
        'affected': problem_cols,
        'total': total_cols,
        'pct': round((problem_cols / max(1, total_cols)) * 100, 2),
        'unit': 'columns',
    }

    # ── Date continuity (15%) ──
    dt_cols = separated.get('datetime', [])
    best_gap_count = 0
    best_total_diffs = 0
    if dt_cols:
        best_score = 0
        for col in dt_cols:
            if col in df.columns:
                dt = pd.to_datetime(df[col], errors='coerce').dropna().sort_values()
                if len(dt) > 1:
                    diffs = dt.diff().dropna()
                    median_diff = diffs.median()
                    if median_diff.total_seconds() > 0:
                        gaps = diffs[diffs > median_diff * 3]
                        gap_ratio = len(gaps) / max(1, len(diffs))
                        col_score = max(0, 15 - int(gap_ratio * 30))
                        if col_score > best_score:
                            best_score = col_score
                            best_gap_count = len(gaps)
                            best_total_diffs = len(diffs)
        scores['date_continuity'] = best_score
        if best_score < 10:
            recommendations.append("Time series has gaps — may affect forecasting accuracy")
    else:
        scores['date_continuity'] = 15  # no datetime, not penalized

    date_gap_pct = (best_gap_count / max(1, best_total_diffs)) * 100 if best_total_diffs > 0 else 0
    real_values['date_continuity'] = {
        'affected': best_gap_count,
        'total': best_total_diffs if best_total_diffs > 0 else 0,
        'pct': round(date_gap_pct, 2),
        'unit': 'gaps',
    }

    # ── Total ──
    total = sum(scores.values())

    # Grade
    if total >= 85:
        grade = 'A'
    elif total >= 70:
        grade = 'B'
    elif total >= 55:
        grade = 'C'
    elif total >= 40:
        grade = 'D'
    else:
        grade = 'F'

    # ── Human-readable breakdown details ──
    max_scores = {
        'missing': 25, 'duplicates': 15, 'type_consistency': 20,
        'outliers': 15, 'cardinality': 10, 'date_continuity': 15,
    }
    def _status(score, max_s):
        pct = score / max(1, max_s) * 100
        if pct >= 90: return 'Excellent'
        if pct >= 70: return 'Good'
        if pct >= 50: return 'Fair'
        if pct >= 30: return 'Poor'
        return 'Critical'

    num_cols_count = len(separated.get('numeric', []))
    cat_cols_count = len(separated.get('categorical', []))
    dt_cols_count = len(separated.get('datetime', []))
    dominant_type = 'numeric' if num_cols_count >= cat_cols_count else 'categorical'

    # Helper to format counts nicely
    def _fmt(n):
        if n >= 1_000_000: return f'{n/1_000_000:.1f}M'
        if n >= 1_000: return f'{n/1_000:.1f}K'
        return str(n)

    breakdown_details = {
        'missing': {
            'label': 'Data Completeness',
            'score': scores.get('missing', 0),
            'max': 25,
            'status': _status(scores.get('missing', 0), 25),
            'detail': f'{_fmt(total_null_cells)}/{_fmt(total_cells)} cells missing ({null_pct:.1f}%)' if total_null_cells > 0 else '0 missing cells — 100% complete',
            'real_values': real_values['missing'],
        },
        'duplicates': {
            'label': 'Unique Records',
            'score': scores.get('duplicates', 0),
            'max': 15,
            'status': _status(scores.get('duplicates', 0), 15),
            'detail': f'{_fmt(dup_count)}/{_fmt(total_rows)} rows are duplicates ({dup_pct:.1f}%)' if dup_count > 0 else f'0/{_fmt(total_rows)} duplicates — all rows unique',
            'real_values': real_values['duplicates'],
        },
        'type_consistency': {
            'label': 'Data Composition',
            'score': scores.get('type_consistency', 0),
            'max': 20,
            'status': _status(scores.get('type_consistency', 0), 20),
            'detail': f'{high_confidence}/{total_cols} columns with strong type confidence' if total_cols > 0 else 'No columns to assess',
            'real_values': real_values['type_consistency'],
        },
        'outliers': {
            'label': 'Typical Values',
            'score': scores.get('outliers', 0),
            'max': 15,
            'status': _status(scores.get('outliers', 0), 15),
            'detail': f'{_fmt(total_outlier_count)}/{_fmt(total_valid_numeric)} outlier values ({outlier_pct:.1f}%)' if total_valid_numeric > 0 else 'No numeric columns to check',
            'real_values': real_values['outliers'],
        },
        'cardinality': {
            'label': 'Useful Variables',
            'score': scores.get('cardinality', 0),
            'max': 10,
            'status': _status(scores.get('cardinality', 0), 10),
            'detail': f'{useful_cols}/{total_cols} columns are analytically useful ({problem_cols} problematic)',
            'real_values': real_values['cardinality'],
        },
        'date_continuity': {
            'label': 'Timeline Tracking',
            'score': scores.get('date_continuity', 0),
            'max': 15,
            'status': _status(scores.get('date_continuity', 0), 15),
            'detail': ('No time-based data available' if not dt_cols else
                       (f'0 gaps — continuous timeline' if best_gap_count == 0 else
                        f'{best_gap_count}/{best_total_diffs} intervals have gaps ({date_gap_pct:.1f}%)')),
            'real_values': real_values['date_continuity'],
        },
    }

    return {
        'score': total,
        'grade': grade,
        'breakdown': scores,
        'breakdown_details': breakdown_details,
        'recommendations': recommendations,
        'meta': {
            'null_pct_avg': round(null_pct, 2),
            'duplicate_pct': round(dup_pct, 2),
            'type_confidence_avg': round(consistency_ratio * 100, 1),
            'total_rows': total_rows,
            'total_columns': total_cols,
        }
    }
