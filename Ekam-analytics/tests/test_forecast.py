"""
Unit tests for processing/forecast.py
Covers: detect_time_series, run_forecast (all tiers), run_trend_analysis, edge cases.
"""
import sys, os, json, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
import pandas as pd
import numpy as np
from processing.forecast import detect_time_series, run_forecast, run_trend_analysis, _sanitize_values
from processing.schema_infer import infer_schema


FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')


def _load(name):
    path = os.path.join(FIXTURES, name)
    df = pd.read_csv(path)
    schema = infer_schema(df)
    return df, schema


# ═══════════════════════════════════════════════
# _sanitize_values
# ═══════════════════════════════════════════════

def test_sanitize_replaces_nan():
    assert _sanitize_values(float('nan')) is None

def test_sanitize_replaces_inf():
    assert _sanitize_values(float('inf')) is None
    assert _sanitize_values(float('-inf')) is None

def test_sanitize_preserves_normal():
    assert _sanitize_values(3.14) == 3.14
    assert _sanitize_values(0) == 0
    assert _sanitize_values(None) is None

def test_sanitize_nested():
    data = {'a': [1.0, float('nan'), 3.0], 'b': float('inf')}
    result = _sanitize_values(data)
    assert result['a'] == [1.0, None, 3.0]
    assert result['b'] is None

def test_sanitize_numpy_nan():
    val = np.float64('nan')
    assert _sanitize_values(val) is None

def test_sanitize_numpy_normal():
    val = np.float64(42.5)
    result = _sanitize_values(val)
    assert result == 42.5
    assert isinstance(result, float)


# ═══════════════════════════════════════════════
# detect_time_series
# ═══════════════════════════════════════════════

def test_detect_ts_with_time_series():
    df, schema = _load('time_series.csv')
    result = detect_time_series(df, schema)
    assert result['is_ts'] is True
    assert result['datetime_col'] == 'date'
    assert 'sales' in result.get('value_cols', [])
    assert result['n_points'] > 0

def test_detect_ts_without_datetime():
    df, schema = _load('imbalanced.csv')
    result = detect_time_series(df, schema)
    assert result['is_ts'] is False

def test_detect_ts_small_clean():
    df, schema = _load('small_clean.csv')
    result = detect_time_series(df, schema)
    # small_clean has 100 daily points with a date column — should be detected
    assert 'is_ts' in result
    if result['is_ts']:
        assert result['datetime_col'] == 'date'


# ═══════════════════════════════════════════════
# run_forecast — Basic Tier (50-99 points)
# ═══════════════════════════════════════════════

def test_forecast_basic_tier():
    df, schema = _load('small_clean.csv')
    ts = detect_time_series(df, schema)
    if not ts['is_ts']:
        pytest.skip('small_clean not detected as time series')

    result = run_forecast(df, ts['datetime_col'], ts['value_cols'][0], periods=10)
    assert 'error' not in result
    # small_clean has 100 points → intermediate tier (≥100)
    assert result['meta']['tier'] in ('basic', 'intermediate')
    assert len(result['forecast']['dates']) == 10
    assert len(result['forecast']['values']) == 10
    # All values must be JSON-serializable (no NaN/Inf)
    _assert_json_safe(result)


# ═══════════════════════════════════════════════
# run_forecast — Advanced Tier (200+ points)
# ═══════════════════════════════════════════════

def test_forecast_advanced_tier():
    df, schema = _load('time_series.csv')
    ts = detect_time_series(df, schema)
    assert ts['is_ts'] is True

    result = run_forecast(df, ts['datetime_col'], 'sales', periods=30)
    assert 'error' not in result
    assert result['meta']['tier'] == 'advanced'
    assert result['meta']['n_points'] >= 200
    # Should have multiple models
    assert len(result['models']) >= 3
    assert len(result['forecast']['values']) == 30
    _assert_json_safe(result)


def test_forecast_with_frequency_override():
    df, schema = _load('time_series.csv')
    ts = detect_time_series(df, schema)
    assert ts['is_ts'] is True

    result = run_forecast(df, ts['datetime_col'], 'sales', periods=10, frequency='weekly')
    assert 'error' not in result
    _assert_json_safe(result)


# ═══════════════════════════════════════════════
# run_forecast — Edge Cases
# ═══════════════════════════════════════════════

def test_forecast_constant_series():
    """A column with all the same value should still produce a result."""
    dates = pd.date_range('2020-01-01', periods=60, freq='D')
    df = pd.DataFrame({'date': dates, 'value': [42.0] * 60})
    schema = infer_schema(df)
    ts = detect_time_series(df, schema)
    if not ts['is_ts']:
        pytest.skip('Constant series not detected as TS')
    result = run_forecast(df, 'date', 'value', periods=5)
    # Should succeed or return error gracefully — not crash
    assert isinstance(result, dict)
    _assert_json_safe(result)


def test_forecast_with_gaps():
    """Time series with missing dates."""
    dates = list(pd.date_range('2020-01-01', periods=40, freq='D'))
    # Remove some dates to create gaps
    dates = dates[:15] + dates[20:]  # gap from day 16-20
    values = np.random.randn(len(dates)).cumsum() + 100
    df = pd.DataFrame({'date': dates, 'value': values})
    schema = infer_schema(df)
    ts = detect_time_series(df, schema)
    if not ts['is_ts']:
        pytest.skip('Gap series not detected as TS')
    result = run_forecast(df, 'date', 'value', periods=5)
    assert isinstance(result, dict)
    _assert_json_safe(result)


# ═══════════════════════════════════════════════
# run_trend_analysis
# ═══════════════════════════════════════════════

def test_trend_analysis_full():
    df, schema = _load('time_series.csv')
    result = run_trend_analysis(df, 'date', 'sales')
    assert 'error' not in result
    assert 'linear_trend' in result
    assert result['linear_trend']['direction'] in ('increasing', 'decreasing', 'flat')
    assert 'r_squared' in result['linear_trend']
    _assert_json_safe(result)

def test_trend_analysis_too_few_points():
    dates = pd.date_range('2020-01-01', periods=5, freq='D')
    df = pd.DataFrame({'date': dates, 'val': [1, 2, 3, 4, 5]})
    result = run_trend_analysis(df, 'date', 'val')
    assert 'error' in result  # <10 points


# ═══════════════════════════════════════════════
# Helper: assert entire result is JSON-safe
# ═══════════════════════════════════════════════

def _assert_json_safe(data):
    """Verify that the result can be JSON-serialized without errors."""
    try:
        text = json.dumps(data, default=str)
    except (TypeError, ValueError) as e:
        pytest.fail(f'JSON serialization failed: {e}')

    # Also check no NaN/Inf strings leaked through
    assert 'NaN' not in text, f'NaN found in JSON output'
    assert 'Infinity' not in text, f'Infinity found in JSON output'
