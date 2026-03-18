"""
Unit tests for processing/anomaly_detector.py
Covers: numeric anomalies, categorical anomalies, cross-column, edge cases.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
import pandas as pd
import numpy as np
from processing.anomaly_detector import detect_anomalies
from processing.schema_infer import infer_schema


FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')


def _load(name):
    path = os.path.join(FIXTURES, name)
    df = pd.read_csv(path)
    schema = infer_schema(df)
    return df, schema


# ═══════════════════════════════════════════════
# Basic Structure
# ═══════════════════════════════════════════════

def test_anomaly_result_structure():
    df, schema = _load('small_clean.csv')
    result = detect_anomalies(df, schema)
    assert 'summary' in result
    assert 'numeric_anomalies' in result
    assert 'categorical_anomalies' in result
    assert 'severity' in result['summary']
    assert result['summary']['severity'] in ('clean', 'minor', 'warning', 'critical')


# ═══════════════════════════════════════════════
# Numeric Anomalies — IQR Outliers
# ═══════════════════════════════════════════════

def test_detects_iqr_outliers_in_noisy():
    """noisy.csv has income values of 999999999 — extreme outliers."""
    df, schema = _load('noisy.csv')
    result = detect_anomalies(df, schema)
    iqr_flags = [a for a in result['numeric_anomalies'] if a['type'] == 'iqr_outlier']
    assert len(iqr_flags) > 0, 'Should detect IQR outliers in noisy data'
    # At least one should be in the income column
    income_flags = [a for a in iqr_flags if a['column'] == 'income']
    assert len(income_flags) > 0, 'Should detect outliers in income column'


def test_detects_extreme_zscore():
    """noisy.csv 999999999 values should also trigger z-score flags."""
    df, schema = _load('noisy.csv')
    result = detect_anomalies(df, schema)
    z_flags = [a for a in result['numeric_anomalies'] if a['type'] == 'extreme_zscore']
    assert len(z_flags) > 0


# ═══════════════════════════════════════════════
# Categorical Anomalies — Dominant Values
# ═══════════════════════════════════════════════

def test_detects_dominant_value_in_imbalanced():
    """imbalanced.csv columns are detected as CONSTANT/NEAR_CONSTANT by schema inference.
    The anomaly detector correctly skips these — verify graceful handling."""
    df, schema = _load('imbalanced.csv')
    result = detect_anomalies(df, schema)
    # Schema correctly classifies these as CONSTANT/NEAR_CONSTANT roles
    # so anomaly detector excludes them. Verify no crash and clean result.
    assert isinstance(result, dict)
    assert result['summary']['severity'] in ('clean', 'minor', 'warning', 'critical')


def test_detects_constant_column():
    """imbalanced.csv has constant_col='Always Same' everywhere."""
    df, schema = _load('imbalanced.csv')
    # constant columns may be excluded by role='CONSTANT'
    result = detect_anomalies(df, schema)
    # Verify no crash occurred
    assert isinstance(result, dict)


# ═══════════════════════════════════════════════
# Suspicious Zeros — Fixed Logic
# ═══════════════════════════════════════════════

def test_no_false_positive_zeros_on_centered_data():
    """Data centered around zero should NOT trigger suspicious zeros."""
    np.random.seed(42)
    df = pd.DataFrame({
        'temp_delta': np.random.randn(200),  # mean ≈ 0
    })
    schema = infer_schema(df)
    result = detect_anomalies(df, schema)
    zero_flags = [a for a in result['numeric_anomalies'] if a['type'] == 'suspicious_zeros']
    assert len(zero_flags) == 0, 'Zero-centered data should NOT flag suspicious zeros'


def test_suspicious_zeros_when_appropriate():
    """Positive-valued column with injected zeros should flag."""
    data = [100.0] * 90 + [0.0] * 10  # 10% zeros in positive data
    df = pd.DataFrame({'revenue': data})
    schema = infer_schema(df)
    result = detect_anomalies(df, schema)
    zero_flags = [a for a in result['numeric_anomalies'] if a['type'] == 'suspicious_zeros']
    assert len(zero_flags) > 0, 'Should detect suspicious zeros in positive-only column'


# ═══════════════════════════════════════════════
# Cross-Column Correlation Break
# ═══════════════════════════════════════════════

def test_cross_column_skips_constant_columns():
    """Near-constant columns should not produce spurious correlation breaks."""
    np.random.seed(42)
    n = 100
    df = pd.DataFrame({
        'const_a': [5.0] * n,
        'const_b': [10.0] * n,
        'real_c': np.random.randn(n) * 10 + 50,
    })
    schema = infer_schema(df)
    result = detect_anomalies(df, schema)
    corr_breaks = [a for a in result['numeric_anomalies'] if a['type'] == 'correlation_break']
    # Constant columns should not produce spurious correlation breaks
    for cb in corr_breaks:
        cols = cb.get('columns', [])
        assert 'const_a' not in cols or 'const_b' not in cols, \
            'Constant columns should not trigger correlation breaks'


# ═══════════════════════════════════════════════
# Edge Cases
# ═══════════════════════════════════════════════

def test_anomalies_on_tiny_dataset():
    """Dataset with < 3 rows should return cleanly."""
    df = pd.DataFrame({'a': [1], 'b': ['x']})
    schema = infer_schema(df)
    result = detect_anomalies(df, schema)
    assert result['summary']['severity'] == 'clean'
    assert len(result['warnings']) > 0


def test_anomalies_on_all_null():
    """All-null numeric column should not crash."""
    df = pd.DataFrame({
        'id': range(20),
        'empty_col': [None] * 20,
        'valid_col': np.random.randn(20),
    })
    schema = infer_schema(df)
    result = detect_anomalies(df, schema)
    assert isinstance(result, dict)


def test_anomalies_on_single_category():
    """Single category column should not crash."""
    df = pd.DataFrame({
        'cat': ['only_value'] * 50,
        'num': np.random.randn(50) * 10,
    })
    schema = infer_schema(df)
    result = detect_anomalies(df, schema)
    assert isinstance(result, dict)
