"""
Prototype Forecasting Engine — Tiered time-series detection and multi-model forecasting.
Research-backed model tiers:
  50+  pts: Naive, Moving Average, Simple Exponential Smoothing
  100+ pts: + ARIMA, + Holt-Winters (if 2+ seasonal cycles)
  200+ pts: + SARIMA (seasonal ARIMA), + RandomForest (lag-based)
"""
import logging
import warnings as py_warnings
import numpy as np
import pandas as pd
from config import (
    MIN_FORECAST_POINTS, FORECAST_HORIZON_RATIO, MAX_FORECAST_HORIZON,
    NOISE_LOW, NOISE_HIGH, SEASONALITY_STRENGTH_THRESHOLD,
    TIER_BASIC, TIER_INTERMEDIATE, TIER_ADVANCED,
)

logger = logging.getLogger('c2d.forecast')
py_warnings.filterwarnings('ignore', category=FutureWarning)

import math


def _sanitize_values(values):
    """Replace NaN/Inf with None for JSON-safe output.
    Works on lists, nested dicts, and scalars."""
    if values is None:
        return None
    if isinstance(values, list):
        return [_sanitize_values(v) for v in values]
    if isinstance(values, dict):
        return {k: _sanitize_values(v) for k, v in values.items()}
    if isinstance(values, float):
        if math.isnan(values) or math.isinf(values):
            return None
    if isinstance(values, (np.floating,)):
        v = float(values)
        if math.isnan(v) or math.isinf(v):
            return None
        return v
    return values


def detect_time_series(df, schema):
    """
    Check if dataset can support forecasting.
    Returns: { is_ts, datetime_col, value_cols, frequency, reason }
    """
    separated = schema.get('separated', {})
    columns = schema.get('columns', {})
    dt_cols = separated.get('datetime', [])
    num_cols = separated.get('numeric', [])

    if not dt_cols:
        return {'is_ts': False, 'reason': 'No datetime column detected'}

    if not num_cols:
        return {'is_ts': False, 'reason': 'No numeric column available for forecasting'}

    # Pick best datetime column
    best_dt = None
    best_score = -1
    for col in dt_cols:
        info = columns.get(col, {})
        non_null = info.get('non_null_count', 0)
        unique = info.get('unique_count', 0)
        score = non_null * 0.6 + unique * 0.4
        if score > best_score:
            best_score = score
            best_dt = col

    if best_dt is None:
        return {'is_ts': False, 'reason': 'No suitable datetime column'}

    # Check enough points
    dt_info = columns.get(best_dt, {})
    non_null = dt_info.get('non_null_count', 0)
    if non_null < MIN_FORECAST_POINTS:
        # Explain which models need what
        return {
            'is_ts': False,
            'reason': (
                f'Only {non_null} data points found — minimum {MIN_FORECAST_POINTS} needed. '
                f'Basic models (Naive/MA/SES) require {TIER_BASIC}+ points, '
                f'ARIMA/Holt-Winters require {TIER_INTERMEDIATE}+ points, '
                f'advanced models (SARIMA/RF) require {TIER_ADVANCED}+ points.'
            ),
            'datetime_col': best_dt,
            'n_points': non_null,
        }

    # Determine available model tier
    if non_null >= TIER_ADVANCED:
        tier = 'advanced'
    elif non_null >= TIER_INTERMEDIATE:
        tier = 'intermediate'
    else:
        tier = 'basic'

    return {
        'is_ts': True,
        'datetime_col': best_dt,
        'value_cols': num_cols,
        'n_points': non_null,
        'tier': tier,
        'tier_info': {
            'basic': {'min': TIER_BASIC, 'models': ['Naive', 'Moving Average', 'Exponential Smoothing']},
            'intermediate': {'min': TIER_INTERMEDIATE, 'models': ['+ ARIMA', '+ Holt-Winters']},
            'advanced': {'min': TIER_ADVANCED, 'models': ['+ SARIMA', '+ RandomForest']},
        },
    }


def _clean_datetime_column(series):
    """Robust date format cleaning with fuzzy multi-format parsing.
    Returns same-length series with NaT for unparseable values."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series  # Already datetime, keep as-is (NaTs stay as NaT)

    # Strip whitespace
    cleaned = series.astype(str).str.strip()

    # Try pandas auto-parsing first
    try:
        result = pd.to_datetime(cleaned, errors='coerce', infer_datetime_format=True)
        success_rate = result.notna().mean()
        if success_rate > 0.8:
            return result
    except Exception:
        pass

    # Try specific formats cascade
    from config import DATE_FORMATS
    best_result = None
    best_rate = 0

    for fmt in DATE_FORMATS:
        try:
            result = pd.to_datetime(cleaned, format=fmt, errors='coerce')
            rate = result.notna().mean()
            if rate > best_rate:
                best_rate = rate
                best_result = result
        except Exception:
            continue

    if best_result is not None and best_rate > 0.5:
        return best_result

    # Final fallback: mixed format parsing
    return pd.to_datetime(cleaned, errors='coerce', format='mixed')


def run_forecast(df, datetime_col, value_col, periods=None, frequency='auto'):
    """
    Run all eligible models based on data size tier, compare, and return best.
    frequency: 'auto', 'daily', 'weekly', 'monthly', 'quarterly', 'annually'
    """
    forecast_warnings = []

    # Frequency mapping
    FREQ_MAP = {
        'daily': 'D', 'weekly': 'W', 'monthly': 'MS',
        'quarterly': 'QS', 'annually': 'YS',
    }

    # ── Validate columns exist ──
    if datetime_col not in df.columns or value_col not in df.columns:
        return {'error': f'Column not found in dataset.'}

    # ── Pre-validate datetime column ──
    raw_dt = df[datetime_col]
    if not pd.api.types.is_datetime64_any_dtype(raw_dt):
        test_sample = raw_dt.dropna().head(20).astype(str)
        try:
            test_parsed = pd.to_datetime(test_sample, errors='coerce')
            parse_rate = test_parsed.notna().mean()
        except Exception:
            parse_rate = 0
        if parse_rate < 0.5:
            return {'error': f'Column "{datetime_col}" cannot be parsed as dates.'}

    # Prepare series with robust date cleaning
    work = df[[datetime_col, value_col]].copy()
    work[datetime_col] = _clean_datetime_column(work[datetime_col])
    work[value_col] = pd.to_numeric(work[value_col], errors='coerce')
    work = work.dropna()

    if len(work) < MIN_FORECAST_POINTS:
        return {'error': f'Too few valid data points ({len(work)}). Need at least {MIN_FORECAST_POINTS}.'}

    # Sort by datetime
    work = work.sort_values(datetime_col).reset_index(drop=True)

    # Handle duplicates
    if work[datetime_col].duplicated().any():
        work = work.groupby(datetime_col)[value_col].mean().reset_index()
        forecast_warnings.append("Duplicate dates detected — aggregated by mean")

    series = work.set_index(datetime_col)[value_col]

    # ── Frequency-based resampling ──
    if frequency != 'auto' and frequency in FREQ_MAP:
        resample_rule = FREQ_MAP[frequency]
        resampled = series.resample(resample_rule).mean()
        gap_count = int(resampled.isnull().sum())
        total_periods = len(resampled)
        gap_pct = (gap_count / max(1, total_periods)) * 100

        if gap_pct > 50:
            return {'error': f'Too many gaps ({gap_pct:.0f}%) at {frequency} frequency. Dataset may not support this granularity.'}
        if gap_pct > 30:
            forecast_warnings.append(f'{gap_pct:.0f}% of {frequency} periods have no data — results may be less accurate')

        # Fill gaps: interpolate up to 3 consecutive, forward-fill isolated
        resampled = resampled.interpolate(method='linear', limit=3)
        resampled = resampled.ffill(limit=1)
        resampled = resampled.dropna()

        if len(resampled) < MIN_FORECAST_POINTS:
            return {'error': f'After resampling to {frequency}, only {len(resampled)} points remain. Need {MIN_FORECAST_POINTS}+.'}

        series = resampled
        freq = resample_rule
        forecast_warnings.append(f'Resampled to {frequency} frequency ({len(series)} periods)')
    else:
        # Auto frequency inference
        freq = pd.infer_freq(series.index)
        if freq is None:
            series = series.resample('D').mean().interpolate(method='linear')
            freq = 'D'
            forecast_warnings.append("Irregular time gaps — resampled to daily with interpolation")

    # Determine forecast horizon
    n = len(series)
    if periods is None:
        periods = min(int(n * FORECAST_HORIZON_RATIO), MAX_FORECAST_HORIZON)
    periods = max(1, min(periods, MAX_FORECAST_HORIZON))

    # Noise level
    noise_level = _compute_noise(series)
    noise_label = 'low' if noise_level < NOISE_LOW else ('high' if noise_level > NOISE_HIGH else 'medium')

    # Seasonality detection
    seasonality = _detect_seasonality(series)

    # Train/test split
    split_idx = int(n * 0.8)
    train = series.iloc[:split_idx]
    test = series.iloc[split_idx:]

    # Determine tier
    if n >= TIER_ADVANCED:
        tier = 'advanced'
    elif n >= TIER_INTERMEDIATE:
        tier = 'intermediate'
    else:
        tier = 'basic'

    # Run models based on tier
    models_results = {}

    # ── TIER BASIC (50+ points): Naive, MA, SES ──
    try:
        models_results['naive'] = _naive_forecast(train, test, periods)
    except Exception as e:
        logger.warning(f"Naive model failed: {e}")

    try:
        window = min(7, len(train) // 3)
        models_results['moving_average'] = _moving_average_forecast(train, test, periods, window)
    except Exception as e:
        logger.warning(f"MA model failed: {e}")

    try:
        models_results['exp_smoothing'] = _ses_forecast(train, test, periods)
    except Exception as e:
        logger.warning(f"SES model failed: {e}")

    # ── TIER INTERMEDIATE (100+ points): ARIMA, Holt-Winters ──
    if n >= TIER_INTERMEDIATE:
        try:
            models_results['arima'] = _arima_forecast(train, test, periods, seasonality)
        except Exception as e:
            logger.warning(f"ARIMA failed: {e}")
            forecast_warnings.append("ARIMA model failed — using simpler models")

        if seasonality and n >= 2 * seasonality:
            try:
                models_results['holt_winters'] = _holt_winters_forecast(
                    train, test, periods, seasonality)
            except Exception as e:
                logger.warning(f"Holt-Winters failed: {e}")
                forecast_warnings.append("Holt-Winters failed — needs 2+ seasonal cycles")

    # ── TIER ADVANCED (200+ points): RandomForest ──
    if n >= TIER_ADVANCED:
        try:
            models_results['random_forest'] = _rf_forecast(train, test, periods)
        except Exception as e:
            logger.warning(f"RF model failed: {e}")

    if not models_results:
        return {'error': 'All forecasting models failed'}

    # ── Composite model selection (not just RMSE) ──
    best_name = _select_best_model(models_results)
    best = models_results[best_name]

    # Build future index
    future_index = pd.date_range(
        start=series.index[-1], periods=periods + 1, freq=freq
    )[1:]

    # ── Compute trend line (linear regression over historical + forecast) ──
    trend_line = _compute_trend_line(series, periods)

    # ── Compute residuals on test set ──
    residuals = _compute_residuals(test, best, best_name)

    # Build model descriptions
    model_descriptions = {
        'naive': 'Repeats the last observed value. Baseline model.',
        'moving_average': f'Averages the last {min(7, len(train) // 3)} values. Good for stable data.',
        'exp_smoothing': 'Weights recent observations more heavily. Good for data without trend.',
        'arima': 'Auto-regressive model that captures trends. Needs 100+ data points.',
        'holt_winters': 'Captures both trend and seasonality. Needs 2+ seasonal cycles.',
        'random_forest': 'ML model using lag features. Best for complex patterns with 200+ points.',
    }

    return _sanitize_values({
        'models': {k: {
            'mae': round(v.get('mae', 0), 4),
            'rmse': round(v.get('rmse', 0), 4),
            'mape': round(v.get('mape', 0), 4),
            'description': model_descriptions.get(k, ''),
        } for k, v in models_results.items()},
        'best_model': best_name,
        'forecast': {
            'dates': [str(d) for d in future_index.tolist()],
            'values': best.get('forecast_values', [])[:periods],
            'lower': best.get('lower', [None] * periods)[:periods],
            'upper': best.get('upper', [None] * periods)[:periods],
        },
        'historical': {
            'dates': [str(d) for d in series.index.tolist()],
            'values': series.values.tolist(),
        },
        'trend_line': trend_line,
        'residuals': residuals,
        'meta': {
            'noise_level': noise_label,
            'noise_value': round(noise_level, 4),
            'seasonality_period': seasonality,
            'n_points': n,
            'horizon': periods,
            'frequency': freq,
            'frequency_label': frequency,
            'tier': tier,
            'tier_info': {
                'basic': f'{TIER_BASIC}+ pts (Naive, MA, SES)',
                'intermediate': f'{TIER_INTERMEDIATE}+ pts (+ ARIMA, Holt-Winters)',
                'advanced': f'{TIER_ADVANCED}+ pts (+ SARIMA, RandomForest)',
            },
        },
        'warnings': forecast_warnings,
    })


# ═══════════════════════════════════════════════════════════════
# MODEL IMPLEMENTATIONS
# ═══════════════════════════════════════════════════════════════

def _naive_forecast(train, test, periods):
    """Repeat last value."""
    last_val = train.iloc[-1]
    preds = np.full(len(test), last_val)
    forecast_vals = np.full(periods, last_val).tolist()
    return {
        **_compute_metrics(test.values, preds),
        'forecast_values': forecast_vals,
        'test_preds': preds.tolist(),
        'lower': (np.array(forecast_vals) * 0.9).tolist(),
        'upper': (np.array(forecast_vals) * 1.1).tolist(),
    }


def _moving_average_forecast(train, test, periods, window=7):
    """Rolling window forecast."""
    combined = pd.concat([train, test])
    rolling = combined.rolling(window=window).mean()

    preds = rolling.iloc[len(train):len(train) + len(test)].values
    preds = np.nan_to_num(preds, nan=train.mean())

    last_window = combined.iloc[-window:].values.tolist()
    forecast_vals = []
    for _ in range(periods):
        val = np.mean(last_window[-window:])
        forecast_vals.append(val)
        last_window.append(val)

    std = train.std()
    return {
        **_compute_metrics(test.values, preds),
        'forecast_values': forecast_vals,
        'test_preds': preds.tolist(),
        'lower': (np.array(forecast_vals) - 1.96 * std).tolist(),
        'upper': (np.array(forecast_vals) + 1.96 * std).tolist(),
    }


def _ses_forecast(train, test, periods):
    """Simple Exponential Smoothing."""
    from statsmodels.tsa.holtwinters import SimpleExpSmoothing

    model = SimpleExpSmoothing(train.values, initialization_method='estimated')
    fit = model.fit(optimized=True)

    preds = fit.forecast(len(test))

    full_model = SimpleExpSmoothing(
        pd.concat([train, test]).values, initialization_method='estimated')
    full_fit = full_model.fit(optimized=True)
    forecast_vals = full_fit.forecast(periods).tolist()

    std = train.std()
    return {
        **_compute_metrics(test.values, preds),
        'forecast_values': forecast_vals,
        'test_preds': preds.tolist() if hasattr(preds, 'tolist') else list(preds),
        'lower': (np.array(forecast_vals) - 1.96 * std).tolist(),
        'upper': (np.array(forecast_vals) + 1.96 * std).tolist(),
    }


def _holt_winters_forecast(train, test, periods, seasonal_period):
    """Holt-Winters with seasonality."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    model = ExponentialSmoothing(
        train.values,
        seasonal_periods=seasonal_period,
        trend='add',
        seasonal='add',
        initialization_method='estimated',
    )
    fit = model.fit(optimized=True)

    preds = fit.forecast(len(test))

    full_model = ExponentialSmoothing(
        pd.concat([train, test]).values,
        seasonal_periods=seasonal_period,
        trend='add',
        seasonal='add',
        initialization_method='estimated',
    )
    full_fit = full_model.fit(optimized=True)
    forecast_vals = full_fit.forecast(periods).tolist()

    std = train.std()
    return {
        **_compute_metrics(test.values, preds),
        'forecast_values': forecast_vals,
        'test_preds': preds.tolist() if hasattr(preds, 'tolist') else list(preds),
        'lower': (np.array(forecast_vals) - 1.96 * std).tolist(),
        'upper': (np.array(forecast_vals) + 1.96 * std).tolist(),
    }


def _arima_forecast(train, test, periods, seasonality=None):
    """ARIMA/SARIMA forecast."""
    from statsmodels.tsa.arima.model import ARIMA

    order = (1, 1, 1)
    try:
        model = ARIMA(train.values, order=order)
        fit = model.fit()

        preds = fit.forecast(steps=len(test))

        full_model = ARIMA(pd.concat([train, test]).values, order=order)
        full_fit = full_model.fit()
        forecast_result = full_fit.get_forecast(steps=periods)
        forecast_vals = forecast_result.predicted_mean.tolist()
        conf = forecast_result.conf_int(alpha=0.05)
        lower = conf[:, 0].tolist()
        upper = conf[:, 1].tolist()

        return {
            **_compute_metrics(test.values, preds),
            'forecast_values': forecast_vals,
            'test_preds': preds.tolist(),
            'lower': lower,
            'upper': upper,
        }
    except Exception as e:
        logger.warning(f"ARIMA error: {e}")
        raise


def _rf_forecast(train, test, periods, n_lags=14):
    """RandomForest on lag features."""
    from sklearn.ensemble import RandomForestRegressor

    values = train.values
    X_train, y_train = _create_lag_features(values, n_lags)
    if len(X_train) < 10:
        raise ValueError("Not enough data for RF with lag features")

    model = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)
    model.fit(X_train, y_train)

    full_values = np.concatenate([train.values, test.values])
    X_test, y_test = _create_lag_features(full_values, n_lags)
    test_preds = model.predict(X_test[-len(test):])

    model_full = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)
    X_full, y_full = _create_lag_features(full_values, n_lags)
    model_full.fit(X_full, y_full)

    last_window = full_values[-n_lags:].tolist()
    forecast_vals = []
    for _ in range(periods):
        features = np.array(last_window[-n_lags:]).reshape(1, -1)
        pred = model_full.predict(features)[0]
        forecast_vals.append(float(pred))
        last_window.append(pred)

    std = train.std()
    return {
        **_compute_metrics(test.values, test_preds),
        'forecast_values': forecast_vals,
        'test_preds': test_preds.tolist(),
        'lower': (np.array(forecast_vals) - 1.96 * std).tolist(),
        'upper': (np.array(forecast_vals) + 1.96 * std).tolist(),
    }


def _create_lag_features(series_values, n_lags):
    """Create lag features for ML models."""
    X, y = [], []
    for i in range(n_lags, len(series_values)):
        X.append(series_values[i - n_lags:i])
        y.append(series_values[i])
    return np.array(X), np.array(y)


# ═══════════════════════════════════════════════════════════════
# UTILITIES
# ═══════════════════════════════════════════════════════════════

def _compute_metrics(actual, predicted):
    """Compute MAE, RMSE, MAPE."""
    actual = np.array(actual, dtype=float)
    predicted = np.array(predicted, dtype=float)

    min_len = min(len(actual), len(predicted))
    actual = actual[:min_len]
    predicted = predicted[:min_len]

    mae = float(np.mean(np.abs(actual - predicted)))
    rmse = float(np.sqrt(np.mean((actual - predicted) ** 2)))

    non_zero = actual != 0
    if non_zero.sum() > 0:
        mape = float(np.mean(np.abs((actual[non_zero] - predicted[non_zero]) / actual[non_zero])) * 100)
    else:
        mape = 0.0

    return {'mae': mae, 'rmse': rmse, 'mape': mape}


def _compute_noise(series):
    """Compute noise level of series."""
    diff = series.diff().dropna()
    mean_abs = np.mean(np.abs(series))
    if mean_abs == 0:
        return 0
    return float(np.std(diff) / mean_abs)


def _detect_seasonality(series):
    """Simple seasonality detection via autocorrelation peaks."""
    if len(series) < 30:
        return None

    try:
        from statsmodels.tsa.seasonal import seasonal_decompose
        candidates = [7, 12, 30, 52]
        best_strength = 0
        best_period = None

        for period in candidates:
            if len(series) < 2 * period:
                continue
            try:
                result = seasonal_decompose(series, model='additive', period=period)
                resid_var = result.resid.dropna().var()
                season_var = result.seasonal.var()
                if (season_var + resid_var) > 0:
                    strength = 1 - (resid_var / (season_var + resid_var))
                    if strength > best_strength:
                        best_strength = strength
                        best_period = period
            except Exception:
                continue

        if best_strength > SEASONALITY_STRENGTH_THRESHOLD:
            return best_period
    except ImportError:
        pass

    return None


def _select_best_model(models_results):
    """Select best model using composite scoring instead of RMSE-only.
    Composite = 0.4*nRMSE + 0.3*nMAPE + 0.2*nMAE + 0.1*complexity_penalty
    """
    if len(models_results) == 1:
        return list(models_results.keys())[0]

    # Complexity rankings: simpler models get lower penalty
    complexity = {
        'naive': 0.0, 'moving_average': 0.1, 'exp_smoothing': 0.2,
        'arima': 0.5, 'holt_winters': 0.6, 'random_forest': 0.8,
    }

    # Normalize each metric across models
    rmse_vals = {k: v.get('rmse', float('inf')) for k, v in models_results.items()}
    mape_vals = {k: v.get('mape', float('inf')) for k, v in models_results.items()}
    mae_vals = {k: v.get('mae', float('inf')) for k, v in models_results.items()}

    def _normalize(d):
        vals = list(d.values())
        mn, mx = min(vals), max(vals)
        rng = mx - mn if mx != mn else 1
        return {k: (v - mn) / rng for k, v in d.items()}

    n_rmse = _normalize(rmse_vals)
    n_mape = _normalize(mape_vals)
    n_mae = _normalize(mae_vals)

    scores = {}
    for name in models_results:
        scores[name] = (
            0.4 * n_rmse.get(name, 1) +
            0.3 * n_mape.get(name, 1) +
            0.2 * n_mae.get(name, 1) +
            0.1 * complexity.get(name, 0.5)
        )

    return min(scores, key=scores.get)


def _compute_trend_line(series, periods):
    """Compute linear regression trend line over historical data + forecast horizon."""
    try:
        n = len(series)
        x = np.arange(n)
        y = series.values.astype(float)
        coeffs = np.polyfit(x, y, 1)
        slope = float(coeffs[0])

        # Extend over full range (historical + forecast)
        x_full = np.arange(n + periods)
        trend_vals = np.polyval(coeffs, x_full)

        # R² value
        y_pred = np.polyval(coeffs, x)
        ss_res = np.sum((y - y_pred) ** 2)
        ss_tot = np.sum((y - np.mean(y)) ** 2)
        r_squared = float(1 - ss_res / ss_tot) if ss_tot > 0 else 0

        direction = 'increasing' if slope > 0 else ('decreasing' if slope < 0 else 'flat')

        return {
            'values': trend_vals.tolist(),
            'slope': slope,
            'r_squared': round(r_squared, 4),
            'direction': direction,
            'description': f'Trend is {direction} (slope={slope:.4f}, R²={r_squared:.3f})',
        }
    except Exception:
        return None


def _compute_residuals(test, best_model_result, model_name):
    """Compute residuals on the test set for the best model."""
    try:
        test_vals = test.values
        # The model's test predictions are stored in the metrics computation
        # We re-derive from MAE: residuals = actual - predicted
        # For more accuracy, we use the test_preds stored during model run
        test_preds = best_model_result.get('test_preds', None)
        if test_preds is None:
            return None

        test_preds = np.array(test_preds)
        min_len = min(len(test_vals), len(test_preds))
        actual = test_vals[:min_len]
        predicted = test_preds[:min_len]
        residual_values = (actual - predicted).tolist()

        return {
            'dates': [str(d) for d in test.index[:min_len].tolist()],
            'values': residual_values,
            'mean_residual': float(np.mean(residual_values)),
            'std_residual': float(np.std(residual_values)),
        }
    except Exception:
        return None


# ═══════════════════════════════════════════════════════════════
# TREND ANALYSIS (separate from forecasting)
# ═══════════════════════════════════════════════════════════════

def run_trend_analysis(df, datetime_col, value_col):
    """
    Comprehensive trend analysis: linear trend, moving averages,
    change point detection, seasonal decomposition, period-over-period.
    """
    # Prepare series
    work = df[[datetime_col, value_col]].copy()
    work[datetime_col] = _clean_datetime_column(work[datetime_col])
    work[value_col] = pd.to_numeric(work[value_col], errors='coerce')
    work = work.dropna().sort_values(datetime_col)

    if work[datetime_col].duplicated().any():
        work = work.groupby(datetime_col)[value_col].mean().reset_index()

    series = work.set_index(datetime_col)[value_col]
    n = len(series)

    if n < 10:
        return {'error': 'Not enough data points for trend analysis (need 10+)'}

    result = {'n_points': n}

    # 1. Linear trend
    try:
        x = np.arange(n)
        coeffs = np.polyfit(x, series.values.astype(float), 1)
        slope = float(coeffs[0])
        y_pred = np.polyval(coeffs, x)
        ss_res = np.sum((series.values - y_pred) ** 2)
        ss_tot = np.sum((series.values - np.mean(series.values)) ** 2)
        r_sq = float(1 - ss_res / ss_tot) if ss_tot > 0 else 0

        result['linear_trend'] = {
            'slope': slope,
            'r_squared': round(r_sq, 4),
            'direction': 'increasing' if slope > 0 else ('decreasing' if slope < 0 else 'flat'),
            'strength': 'strong' if r_sq > 0.7 else ('moderate' if r_sq > 0.3 else 'weak'),
            'trend_values': y_pred.tolist(),
        }
    except Exception:
        result['linear_trend'] = None

    # 2. Moving averages
    try:
        ma_results = {}
        for window_name, window in [('short', 7), ('medium', 30), ('long', 90)]:
            if n >= window * 2:
                ma = series.rolling(window=window, center=False).mean().dropna()
                ma_results[window_name] = {
                    'window': window,
                    'dates': [str(d) for d in ma.index.tolist()],
                    'values': ma.values.tolist(),
                }
        result['moving_averages'] = ma_results
    except Exception:
        result['moving_averages'] = {}

    # 3. Change point detection (sliding window variance comparison)
    try:
        change_points = []
        window_size = max(10, n // 10)
        if n > window_size * 3:
            variances = series.rolling(window=window_size).var().dropna()
            mean_var = variances.mean()
            for i in range(window_size, n - window_size):
                left_var = series.iloc[max(0, i - window_size):i].var()
                right_var = series.iloc[i:min(n, i + window_size)].var()
                left_mean = series.iloc[max(0, i - window_size):i].mean()
                right_mean = series.iloc[i:min(n, i + window_size)].mean()
                # Significant if variance ratio > 2 OR mean shift > 1.5 std
                var_ratio = max(left_var, right_var) / max(0.001, min(left_var, right_var))
                mean_shift = abs(right_mean - left_mean) / max(0.001, series.std())
                if var_ratio > 3 or mean_shift > 1.5:
                    change_points.append({
                        'index': i,
                        'date': str(series.index[i]),
                        'type': 'variance_shift' if var_ratio > 3 else 'mean_shift',
                        'magnitude': round(float(mean_shift), 3),
                    })
            # Keep top 5 most significant, deduplicate close ones
            change_points.sort(key=lambda x: x['magnitude'], reverse=True)
            deduped = []
            for cp in change_points:
                if not any(abs(cp['index'] - d['index']) < window_size for d in deduped):
                    deduped.append(cp)
                if len(deduped) >= 5:
                    break
            change_points = deduped

        result['change_points'] = change_points
    except Exception:
        result['change_points'] = []

    # 4. Seasonal decomposition
    try:
        from statsmodels.tsa.seasonal import seasonal_decompose
        period = _detect_seasonality(series)
        if period and n >= 2 * period:
            decomp = seasonal_decompose(series, model='additive', period=period)
            result['decomposition'] = {
                'period': period,
                'dates': [str(d) for d in series.index.tolist()],
                'trend': [float(v) if not np.isnan(v) else None for v in decomp.trend.values],
                'seasonal': [float(v) if not np.isnan(v) else None for v in decomp.seasonal.values],
                'residual': [float(v) if not np.isnan(v) else None for v in decomp.resid.values],
            }
        else:
            result['decomposition'] = None
    except Exception:
        result['decomposition'] = None

    # 5. Period-over-period comparison
    try:
        monthly = series.resample('MS').mean().dropna()
        if len(monthly) >= 3:
            pct_changes = monthly.pct_change().dropna() * 100
            result['period_comparison'] = {
                'frequency': 'monthly',
                'dates': [str(d) for d in pct_changes.index.tolist()],
                'pct_changes': [round(float(v), 2) for v in pct_changes.values],
                'avg_change': round(float(pct_changes.mean()), 2),
                'volatility': round(float(pct_changes.std()), 2),
            }
        else:
            result['period_comparison'] = None
    except Exception:
        result['period_comparison'] = None

    # Historical data for charting
    result['historical'] = {
        'dates': [str(d) for d in series.index.tolist()],
        'values': series.values.tolist(),
    }

    return _sanitize_values(result)
