"""
C2D Schema Intelligence Engine — Column type inference with confidence scoring.
Handles: numeric, categorical, boolean, datetime, ID, constant, free text,
email, URL, currency, percentage, zip codes, phone numbers, IP addresses.
"""
import re
import logging
import numpy as np
import pandas as pd
from config import (
    SAMPLE_SIZE_FOR_INFERENCE, NUMERIC_THRESHOLD, DATETIME_THRESHOLD,
    BOOLEAN_THRESHOLD, ID_UNIQUE_RATIO, CONSTANT_THRESHOLD,
    LEADING_ZERO_THRESHOLD, DATE_FORMATS, BOOLEAN_VALUES,
    ID_NAMES, BUSINESS_NAMES, QUANTITY_NAMES, TIME_NAMES,
    CATEGORY_NAMES, DEMOGRAPHIC_NAMES,
)

logger = logging.getLogger('c2d.schema')


# ═══════════════════════════════════════════════════════════════
# PUBLIC API
# ═══════════════════════════════════════════════════════════════

def infer_schema(df):
    """
    Analyze every column and return a comprehensive schema dict.
    Returns: {
        'columns': { col_name: {type, role, confidence, ...} },
        'separated': { 'numeric': [...], 'categorical': [...], ... },
        'overview': { rows, cols, memory_mb, ... }
    }
    """
    schema = {'columns': {}, 'separated': {}, 'overview': {}}

    # Overview
    schema['overview'] = {
        'rows': len(df),
        'cols': len(df.columns),
        'memory_mb': round(df.memory_usage(deep=True).sum() / (1024 * 1024), 2),
        'duplicate_rows': int(df.duplicated().sum()),
        'duplicate_pct': round(df.duplicated().mean() * 100, 2),
    }

    # Per-column analysis
    for col in df.columns:
        schema['columns'][col] = _analyze_column(df[col], col, len(df))

    # Separate columns by role
    schema['separated'] = _separate_columns(schema['columns'])

    return schema


def separate_columns(schema):
    """Public wrapper for column separation."""
    return _separate_columns(schema.get('columns', {}))


# ═══════════════════════════════════════════════════════════════
# COLUMN ANALYSIS
# ═══════════════════════════════════════════════════════════════

def _analyze_column(series, col_name, total_rows):
    """Full analysis of a single column."""
    info = {}

    # Basic stats
    non_null = series.dropna()
    info['total_count'] = total_rows
    info['non_null_count'] = len(non_null)
    info['null_count'] = total_rows - len(non_null)
    info['null_pct'] = round(info['null_count'] / max(1, total_rows) * 100, 2)

    if len(non_null) == 0:
        info['type'] = 'empty'
        info['role'] = 'CONSTANT'
        info['confidence'] = 1.0
        return info

    # Uniqueness
    info['unique_count'] = int(non_null.nunique())
    info['unique_ratio'] = round(info['unique_count'] / max(1, len(non_null)), 4)

    # Sample values
    sample_n = min(len(non_null), SAMPLE_SIZE_FOR_INFERENCE)
    sample = non_null.sample(sample_n, random_state=42) if sample_n < len(non_null) else non_null

    sample_str = sample.astype(str)

    # Top values
    vc = non_null.value_counts()
    info['top_values'] = {str(k): int(v) for k, v in vc.head(5).items()}
    info['most_common'] = str(vc.index[0]) if len(vc) > 0 else None
    info['most_common_pct'] = round(vc.iloc[0] / len(non_null) * 100, 2) if len(vc) > 0 else 0

    # ── Type inference (priority order from decision plan) ──

    # Check special patterns first
    special_type = _check_special_patterns(sample_str, col_name)
    if special_type:
        info.update(special_type)
        info['role'] = _assign_role(info, col_name)
        return info

    # Priority 1: Boolean
    bool_result = _check_boolean(sample_str)
    if bool_result['is_boolean']:
        info['type'] = 'boolean'
        info['confidence'] = bool_result['confidence']
        info['role'] = _assign_role(info, col_name)
        return info

    # Priority 2: Datetime
    dt_result = _check_datetime(sample_str)
    if dt_result['is_datetime']:
        info['type'] = 'datetime'
        info['confidence'] = dt_result['confidence']
        info['detected_format'] = dt_result.get('format', 'mixed')
        info['role'] = _assign_role(info, col_name)
        return info

    # Priority 3: Numeric (integer)
    # Priority 4: Numeric (float)
    num_result = _check_numeric(sample_str, col_name)
    if num_result['is_numeric']:
        info['type'] = 'numeric'
        info['subtype'] = num_result.get('subtype', 'float')
        info['confidence'] = num_result['confidence']
        info['role'] = _assign_role(info, col_name)
        return info

    # Priority 5: Categorical vs Free Text
    info['type'] = 'categorical'
    avg_words = sample_str.str.split().str.len().mean()
    info['avg_word_count'] = round(avg_words, 1) if not np.isnan(avg_words) else 0

    if info['unique_ratio'] > 0.5 and info['avg_word_count'] > 3:
        info['type'] = 'text'
        info['confidence'] = 0.7
    elif info['unique_count'] <= 100:
        info['confidence'] = 0.85
    else:
        info['type'] = 'high_cardinality_categorical'
        info['confidence'] = 0.6

    info['role'] = _assign_role(info, col_name)
    return info


# ═══════════════════════════════════════════════════════════════
# TYPE CHECKERS
# ═══════════════════════════════════════════════════════════════

def _check_boolean(sample_str):
    """Check if values match boolean patterns."""
    lower = sample_str.str.lower().str.strip()
    match_count = lower.isin(BOOLEAN_VALUES).sum()
    ratio = match_count / max(1, len(sample_str))

    # Also check: must have very few unique values (2-3)
    unique = lower.nunique()
    if ratio > BOOLEAN_THRESHOLD and unique <= 3:
        return {'is_boolean': True, 'confidence': round(ratio, 3)}
    return {'is_boolean': False}


def _check_datetime(sample_str):
    """Try multiple date formats. Return best match."""
    best_ratio = 0
    best_format = None

    for fmt in DATE_FORMATS:
        parsed = 0
        for val in sample_str.head(200):
            try:
                pd.to_datetime(val, format=fmt)
                parsed += 1
            except (ValueError, TypeError):
                continue
        ratio = parsed / max(1, min(200, len(sample_str)))
        if ratio > best_ratio:
            best_ratio = ratio
            best_format = fmt

    # Also try pandas auto-parse as fallback
    try:
        auto_parsed = pd.to_datetime(sample_str.head(200), errors='coerce')
        auto_ratio = auto_parsed.notna().sum() / max(1, min(200, len(sample_str)))
        if auto_ratio > best_ratio:
            best_ratio = auto_ratio
            best_format = 'auto'
    except Exception:
        pass

    if best_ratio >= DATETIME_THRESHOLD:
        return {
            'is_datetime': True,
            'confidence': round(best_ratio, 3),
            'format': best_format,
        }
    return {'is_datetime': False}


def _check_numeric(sample_str, col_name):
    """Check if column is numeric. Handle currency, percentages, leading zeros."""
    # Strip common prefixes/suffixes
    cleaned = sample_str.str.strip()
    cleaned = cleaned.str.replace(r'^[$€£₹¥]', '', regex=True)
    cleaned = cleaned.str.replace(r'%$', '', regex=True)
    cleaned = cleaned.str.replace(r',', '', regex=True)

    parsed = 0
    int_like = 0
    leading_zeros = 0
    total = len(cleaned)

    for val in cleaned:
        val_s = str(val).strip()
        if val_s in ('', 'nan', 'None', 'null', 'NA', 'N/A', '-', '--'):
            total -= 1  # Skip blanks for ratio calculation
            continue
        try:
            f = float(val_s)
            parsed += 1
            if f == int(f) and '.' not in val_s:
                int_like += 1
            # Check leading zeros
            if val_s.startswith('0') and len(val_s) > 1 and '.' not in val_s:
                leading_zeros += 1
        except (ValueError, OverflowError):
            continue

    if total == 0:
        return {'is_numeric': False}

    ratio = parsed / max(1, total)
    lz_ratio = leading_zeros / max(1, parsed)

    # Leading zeros check: zip codes, product codes, etc.
    if lz_ratio > LEADING_ZERO_THRESHOLD:
        # Check column name too
        name_lower = col_name.lower()
        if any(kw in name_lower for kw in ('zip', 'pin', 'code', 'postal', 'phone', 'fax')):
            return {'is_numeric': False}  # treat as categorical

    if ratio >= NUMERIC_THRESHOLD:
        subtype = 'integer' if int_like / max(1, parsed) > 0.95 else 'float'
        return {
            'is_numeric': True,
            'confidence': round(ratio, 3),
            'subtype': subtype,
        }
    return {'is_numeric': False}


def _check_special_patterns(sample_str, col_name):
    """Detect emails, URLs, IPs, etc."""
    sample_100 = sample_str.head(100)
    name_lower = col_name.lower()

    # Email
    email_count = sample_100.str.match(
        r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$', na=False
    ).sum()
    if email_count / max(1, len(sample_100)) > 0.5:
        return {'type': 'email', 'confidence': 0.9}

    # URL
    url_count = sample_100.str.match(
        r'^(https?://|www\.)', na=False
    ).sum()
    if url_count / max(1, len(sample_100)) > 0.5:
        return {'type': 'url', 'confidence': 0.9}

    # IP address
    ip_count = sample_100.str.match(
        r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', na=False
    ).sum()
    if ip_count / max(1, len(sample_100)) > 0.5:
        return {'type': 'ip_address', 'confidence': 0.85}

    return None


# ═══════════════════════════════════════════════════════════════
# ROLE ASSIGNMENT
# ═══════════════════════════════════════════════════════════════

def _assign_role(info, col_name):
    """Assign functional role based on type + stats."""
    name_lower = col_name.lower().strip()
    col_type = info.get('type', 'categorical')

    # Special types
    if col_type in ('email', 'url', 'ip_address'):
        return 'EXCLUDE'

    # Constant
    if info.get('unique_count', 0) <= 1:
        return 'CONSTANT'

    # Near-constant
    if info.get('most_common_pct', 0) >= CONSTANT_THRESHOLD * 100:
        return 'NEAR_CONSTANT'

    # ID detection
    if info.get('unique_ratio', 0) >= ID_UNIQUE_RATIO:
        if col_type in ('numeric', 'text', 'high_cardinality_categorical'):
            # Name-based check
            if any(kw in name_lower for kw in ID_NAMES):
                return 'ID'
            if col_type == 'numeric' and info.get('subtype') == 'integer' and info.get('unique_ratio', 0) > 0.99:
                return 'ID'

    # Datetime
    if col_type == 'datetime':
        if info.get('unique_ratio', 0) > 0.5:
            return 'DATETIME_INDEX'
        return 'CATEGORICAL_FEATURE'  # datetime with few unique = used as category

    # Boolean
    if col_type == 'boolean':
        return 'BOOLEAN_FEATURE'

    # Numeric
    if col_type == 'numeric':
        return 'NUMERIC_FEATURE'

    # Categorical
    if col_type == 'categorical':
        return 'CATEGORICAL_FEATURE'

    if col_type == 'high_cardinality_categorical':
        return 'HIGH_CARD_CATEGORICAL'

    if col_type == 'text':
        return 'FREE_TEXT'

    return 'CATEGORICAL_FEATURE'


# ═══════════════════════════════════════════════════════════════
# COLUMN SEPARATION
# ═══════════════════════════════════════════════════════════════

def _separate_columns(columns_dict):
    """Group columns by their role and type."""
    groups = {
        'numeric': [],
        'categorical': [],
        'datetime': [],
        'boolean': [],
        'id': [],
        'constant': [],
        'text': [],
        'excluded': [],
    }

    for col_name, info in columns_dict.items():
        role = info.get('role', 'CATEGORICAL_FEATURE')
        if role == 'NUMERIC_FEATURE':
            groups['numeric'].append(col_name)
        elif role in ('CATEGORICAL_FEATURE', 'HIGH_CARD_CATEGORICAL'):
            groups['categorical'].append(col_name)
        elif role == 'DATETIME_INDEX':
            groups['datetime'].append(col_name)
        elif role == 'BOOLEAN_FEATURE':
            groups['boolean'].append(col_name)
        elif role == 'ID':
            groups['id'].append(col_name)
        elif role in ('CONSTANT', 'NEAR_CONSTANT'):
            groups['constant'].append(col_name)
        elif role == 'FREE_TEXT':
            groups['text'].append(col_name)
        elif role == 'EXCLUDE':
            groups['excluded'].append(col_name)

    return groups
