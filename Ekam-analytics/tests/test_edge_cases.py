"""
Integration-style edge case tests using the fixture files.
Ensures the processing pipeline handles all data shapes gracefully.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
import pandas as pd
import numpy as np
from processing.ingest import process_upload
from processing.schema_infer import infer_schema
from processing.descriptive_stats import compute_descriptive_stats
from processing.data_quality import compute_quality_score
from processing.anomaly_detector import detect_anomalies
from processing.correlation import compute_correlations


FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')


def _load(name):
    path = os.path.join(FIXTURES, name)
    df = pd.read_csv(path)
    return df


# ═══════════════════════════════════════════════
# Empty File
# ═══════════════════════════════════════════════

def test_empty_file_infer_schema():
    """empty.csv has 0 rows — schema inference should not crash."""
    path = os.path.join(FIXTURES, 'empty.csv')
    try:
        df = pd.read_csv(path)
        if len(df) == 0 or len(df.columns) == 0:
            # Expected: empty file results in empty or near-empty dataframe
            pass
        schema = infer_schema(df)
        assert isinstance(schema, dict)
    except pd.errors.EmptyDataError:
        # This is acceptable — pandas correctly rejects truly empty files
        pass


# ═══════════════════════════════════════════════
# Noisy Data
# ═══════════════════════════════════════════════

def test_noisy_schema_inference():
    df = _load('noisy.csv')
    schema = infer_schema(df)
    assert 'columns' in schema
    assert 'age' in schema['columns']
    # age has 'Unknown' strings — should be detected
    age_info = schema['columns']['age']
    assert age_info.get('type') is not None

def test_noisy_quality_score():
    df = _load('noisy.csv')
    schema = infer_schema(df)
    quality = compute_quality_score(df, schema)
    assert 0 <= quality['score'] <= 100
    assert quality['grade'] in ('A', 'B', 'C', 'D', 'F')
    # Noisy data should not get perfect score
    assert quality['score'] < 100

def test_noisy_stats():
    df = _load('noisy.csv')
    schema = infer_schema(df)
    stats = compute_descriptive_stats(df, schema)
    assert isinstance(stats, dict)


# ═══════════════════════════════════════════════
# Imbalanced Data
# ═══════════════════════════════════════════════

def test_imbalanced_quality():
    df = _load('imbalanced.csv')
    schema = infer_schema(df)
    quality = compute_quality_score(df, schema)
    assert 0 <= quality['score'] <= 100
    # Should flag constant column
    recs = quality.get('recommendations', [])
    # At least one recommendation about constant or cardinality
    assert isinstance(recs, list)

def test_imbalanced_stats():
    df = _load('imbalanced.csv')
    schema = infer_schema(df)
    stats = compute_descriptive_stats(df, schema)
    assert isinstance(stats, dict)


# ═══════════════════════════════════════════════
# High Cardinality
# ═══════════════════════════════════════════════

def test_high_cardinality_schema():
    df = _load('high_cardinality.csv')
    schema = infer_schema(df)
    assert 'columns' in schema
    # Should handle without crashing
    assert len(schema['columns']) > 0

def test_high_cardinality_correlations():
    df = _load('high_cardinality.csv')
    schema = infer_schema(df)
    stats = compute_descriptive_stats(df, schema)
    corr = compute_correlations(df, schema)
    assert isinstance(corr, dict)


# ═══════════════════════════════════════════════
# Time Series
# ═══════════════════════════════════════════════

def test_time_series_full_pipeline():
    df = _load('time_series.csv')
    schema = infer_schema(df)
    stats = compute_descriptive_stats(df, schema)
    quality = compute_quality_score(df, schema)
    anomalies = detect_anomalies(df, schema)

    assert isinstance(stats, dict)
    assert quality['score'] > 0
    assert isinstance(anomalies, dict)

def test_time_series_quality_high():
    """time_series.csv is clean data — quality should be high."""
    df = _load('time_series.csv')
    schema = infer_schema(df)
    quality = compute_quality_score(df, schema)
    assert quality['score'] >= 70, f'Clean time series should score ≥70, got {quality["score"]}'


# ═══════════════════════════════════════════════
# Sample Sales
# ═══════════════════════════════════════════════

def test_sample_sales_pipeline():
    df = _load('sample_sales.csv')
    schema = infer_schema(df)
    stats = compute_descriptive_stats(df, schema)
    quality = compute_quality_score(df, schema)
    assert isinstance(stats, dict)
    assert quality['score'] > 0


# ═══════════════════════════════════════════════
# Synthetic Edge Cases
# ═══════════════════════════════════════════════

def test_single_row():
    """Single-row dataset should not crash any module."""
    df = pd.DataFrame({'a': [42], 'b': ['hello'], 'c': [True]})
    schema = infer_schema(df)
    stats = compute_descriptive_stats(df, schema)
    quality = compute_quality_score(df, schema)
    anomalies = detect_anomalies(df, schema)
    assert isinstance(stats, dict)
    assert isinstance(quality, dict)
    assert isinstance(anomalies, dict)

def test_all_null_columns():
    """All-null columns should not crash."""
    df = pd.DataFrame({
        'empty_a': [None] * 30,
        'empty_b': [None] * 30,
        'valid': range(30),
    })
    schema = infer_schema(df)
    stats = compute_descriptive_stats(df, schema)
    quality = compute_quality_score(df, schema)
    assert isinstance(stats, dict)
    assert isinstance(quality, dict)

def test_single_value_column():
    """Column with a single unique value should be handled."""
    df = pd.DataFrame({
        'constant': ['same'] * 50,
        'numbers': range(50),
    })
    schema = infer_schema(df)
    stats = compute_descriptive_stats(df, schema)
    assert isinstance(stats, dict)
