"""
C2D Correlation Engine — Pearson, Spearman, Cramér's V, and missingness matrix.
Auto-filters ID/constant columns. Provides top correlated pairs.
"""
import logging
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, spearmanr

logger = logging.getLogger('c2d.correlation')


def compute_correlations(df, schema):
    """
    Compute correlation matrices for numeric columns.
    Also computes Cramér's V for categorical pairs.
    Returns: { pearson, spearman, labels, top_pairs, cramers_v, missingness }
    """
    result = {}
    separated = schema.get('separated', {})
    columns_info = schema.get('columns', {})

    # ── Numeric correlations ──
    num_cols = [c for c in separated.get('numeric', [])
                if c in df.columns and columns_info.get(c, {}).get('role') not in
                ('ID', 'CONSTANT', 'NEAR_CONSTANT')]

    if len(num_cols) >= 2:
        # Limit columns for performance
        from config import MAX_CORRELATION_COLUMNS
        if len(num_cols) > MAX_CORRELATION_COLUMNS:
            num_cols = num_cols[:MAX_CORRELATION_COLUMNS]

        numeric_df = df[num_cols].apply(pd.to_numeric, errors='coerce')

        # Pearson
        pearson = numeric_df.corr(method='pearson')
        result['pearson'] = {
            'matrix': pearson.round(4).values.tolist(),
            'labels': num_cols,
        }

        # Spearman
        spearman = numeric_df.corr(method='spearman')
        result['spearman'] = {
            'matrix': spearman.round(4).values.tolist(),
            'labels': num_cols,
        }

        # Top correlated pairs
        result['top_pairs'] = _get_top_pairs(pearson, n=15)

        # Categorized correlations (most correlated, inverse, independent)
        result['categorized'] = _get_categorized_correlations(pearson)
    else:
        result['pearson'] = {'matrix': [], 'labels': []}
        result['spearman'] = {'matrix': [], 'labels': []}
        result['top_pairs'] = []
        result['categorized'] = {'strongest': [], 'inverse': [], 'independent': []}

    # ── Categorical correlations (Cramér's V) ──
    cat_cols = [c for c in separated.get('categorical', [])
                if c in df.columns and columns_info.get(c, {}).get('role') not in
                ('ID', 'CONSTANT', 'NEAR_CONSTANT', 'EXCLUDE')]

    if len(cat_cols) >= 2:
        result['cramers_v'] = _compute_cramers_v_matrix(df, cat_cols)
    else:
        result['cramers_v'] = {'matrix': [], 'labels': [], 'pairs': []}

    # ── Missingness matrix ──
    result['missingness'] = _compute_missingness(df)

    return result


def _get_top_pairs(corr_matrix, n=15):
    """Extract top N strongest correlations (excluding self-correlation)."""
    pairs = []
    cols = corr_matrix.columns.tolist()

    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            val = corr_matrix.iloc[i, j]
            if not np.isnan(val):
                pairs.append({
                    'col_a': cols[i],
                    'col_b': cols[j],
                    'pearson': round(float(val), 4),
                    'strength': _correlation_strength(abs(val)),
                })

    pairs.sort(key=lambda x: abs(x['pearson']), reverse=True)
    return pairs[:n]


def _correlation_strength(r):
    """Label correlation strength."""
    if r >= 0.7:
        return 'strong'
    elif r >= 0.5:
        return 'moderate'
    elif r >= 0.3:
        return 'weak'
    return 'negligible'


def _get_categorized_correlations(corr_matrix, top_n=10):
    """
    Categorize correlations into three groups:
    - strongest: highest absolute correlation (positive)
    - inverse: strongest negative correlations
    - independent: closest to zero (most independent)
    """
    cols = corr_matrix.columns.tolist()
    all_pairs = []

    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            val = corr_matrix.iloc[i, j]
            if not np.isnan(val):
                all_pairs.append({
                    'col_a': cols[i],
                    'col_b': cols[j],
                    'pearson': round(float(val), 4),
                    'strength': _correlation_strength(abs(val)),
                })

    # Strongest positive correlations
    strongest = sorted(
        [p for p in all_pairs if p['pearson'] > 0.1],
        key=lambda x: x['pearson'], reverse=True
    )[:top_n]

    # Strongest inverse (negative) correlations
    inverse = sorted(
        [p for p in all_pairs if p['pearson'] < -0.1],
        key=lambda x: x['pearson']
    )[:top_n]

    # Most independent (closest to zero)
    independent = sorted(
        all_pairs,
        key=lambda x: abs(x['pearson'])
    )[:top_n]

    return {
        'strongest': strongest,
        'inverse': inverse,
        'independent': independent,
    }


def _compute_cramers_v_matrix(df, cat_cols):
    """Compute Cramér's V for all categorical column pairs."""
    n = len(cat_cols)
    matrix = np.zeros((n, n))
    pairs = []

    for i in range(n):
        matrix[i][i] = 1.0
        for j in range(i + 1, n):
            try:
                v = _cramers_v(df[cat_cols[i]], df[cat_cols[j]])
            except Exception:
                v = 0.0
            matrix[i][j] = v
            matrix[j][i] = v

            if v > 0.1:
                pairs.append({
                    'col_a': cat_cols[i],
                    'col_b': cat_cols[j],
                    'cramers_v': round(v, 4),
                    'strength': _cramers_strength(v),
                })

    pairs.sort(key=lambda x: x['cramers_v'], reverse=True)

    return {
        'matrix': np.round(matrix, 4).tolist(),
        'labels': cat_cols,
        'pairs': pairs[:15],
    }


def _cramers_v(col_x, col_y):
    """Compute Cramér's V — association between two categorical columns."""
    contingency = pd.crosstab(col_x.fillna('__NULL__'), col_y.fillna('__NULL__'))

    if contingency.shape[0] < 2 or contingency.shape[1] < 2:
        return 0.0

    chi2, p, dof, expected = chi2_contingency(contingency)
    n = contingency.sum().sum()
    min_dim = min(contingency.shape) - 1

    if min_dim == 0 or n == 0:
        return 0.0

    # Bias-corrected Cramér's V
    phi2 = chi2 / n
    r, k = contingency.shape
    phi2_corrected = max(0, phi2 - ((k - 1) * (r - 1)) / (n - 1))
    r_corrected = r - ((r - 1) ** 2) / (n - 1)
    k_corrected = k - ((k - 1) ** 2) / (n - 1)
    min_corrected = min(r_corrected - 1, k_corrected - 1)

    if min_corrected <= 0:
        return 0.0

    return float(np.sqrt(phi2_corrected / min_corrected))


def _cramers_strength(v):
    """Label Cramér's V strength."""
    if v >= 0.4:
        return 'strong'
    elif v >= 0.2:
        return 'moderate'
    elif v >= 0.1:
        return 'weak'
    return 'negligible'


def _compute_missingness(df):
    """
    Compute missingness pattern matrix.
    Returns: column-level null stats + pairwise co-missing.
    """
    null_counts = df.isnull().sum()
    null_pcts = (df.isnull().mean() * 100).round(2)

    columns_with_nulls = null_counts[null_counts > 0].index.tolist()

    per_column = {}
    for col in df.columns:
        per_column[col] = {
            'null_count': int(null_counts[col]),
            'null_pct': float(null_pcts[col]),
        }

    return {
        'per_column': per_column,
        'total_null_cells': int(df.isnull().sum().sum()),
        'total_cells': int(df.shape[0] * df.shape[1]),
        'overall_null_pct': round(df.isnull().sum().sum() / max(1, df.shape[0] * df.shape[1]) * 100, 2),
        'columns_with_nulls': columns_with_nulls,
    }
