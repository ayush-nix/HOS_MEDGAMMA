"""
C2D Ingestion Engine — Robust file parsing for any format.
Handles CSV (multi-delimiter, multi-encoding, headerless), Excel (xlsx/xls),
JSON, Parquet, and archives (zip/tar). All edge cases from the decision plan.
"""
import os
import re
import csv
import uuid
import zipfile
import tarfile
import tempfile
import logging
import pandas as pd
import numpy as np
from io import StringIO

from config import (
    ENCODING_CASCADE, DELIMITER_CASCADE, CHUNK_SIZE,
    LARGE_FILE_THRESHOLD, UPLOAD_DIR, PARQUET_DIR, ALLOWED_EXTENSIONS,
    MAX_UPLOAD_SIZE_BYTES,
)

logger = logging.getLogger('c2d.ingest')


# ═══════════════════════════════════════════════════════════════
# PUBLIC API
# ═══════════════════════════════════════════════════════════════

def process_upload(saved_path, original_filename):
    """
    Master entry: receive a saved file path, validate, parse, save as parquet.
    The caller (FastAPI app) is responsible for saving the uploaded file to disk.
    Returns (file_id, parquet_path, df, warnings).
    """
    file_id = uuid.uuid4().hex[:12]
    warnings = []

    # ── Validate ──
    ext = _get_extension(original_filename)
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: .{ext}")

    if os.path.getsize(saved_path) > MAX_UPLOAD_SIZE_BYTES:
        os.remove(saved_path)
        raise ValueError(f"File exceeds {MAX_UPLOAD_SIZE_BYTES // (1024*1024)}MB limit")

    if os.path.getsize(saved_path) == 0:
        os.remove(saved_path)
        raise ValueError("File is empty")

    # ── Parse ──
    df, parse_warnings = read_file(saved_path, ext)
    warnings.extend(parse_warnings)

    if df is None or len(df) == 0:
        raise ValueError("File parsed but contains no data rows")

    # ── Clean ──
    df, clean_warnings = _clean_dataframe(df)
    warnings.extend(clean_warnings)

    # ── Save as Parquet ──
    parquet_path = os.path.join(PARQUET_DIR, f"{file_id}.parquet")
    df.to_parquet(parquet_path, index=False, engine='pyarrow')

    return file_id, parquet_path, df, warnings


def read_file(filepath, ext=None):
    """
    Read any supported file into a DataFrame.
    Returns (DataFrame, list_of_warnings).
    """
    if ext is None:
        ext = _get_extension(filepath)

    warnings = []

    if ext in ('csv', 'tsv', 'txt'):
        df, w = _read_csv(filepath)
        warnings.extend(w)
    elif ext in ('xlsx', 'xls', 'xlsb', 'ods'):
        df, w = _read_excel(filepath)
        warnings.extend(w)
    elif ext == 'json':
        df, w = _read_json(filepath)
        warnings.extend(w)
    elif ext in ('parquet', 'pq'):
        df, w = _read_parquet(filepath)
        warnings.extend(w)
    elif ext in ('zip', 'tar', 'gz', 'tar.gz'):
        df, w = _read_archive(filepath)
        warnings.extend(w)
    else:
        raise ValueError(f"Unsupported format: .{ext}")

    return df, warnings


# ═══════════════════════════════════════════════════════════════
# CSV PARSER — The hardest one. Cascade: encoding × delimiter.
# ═══════════════════════════════════════════════════════════════

def _read_csv(filepath):
    """
    Try every combination of encoding × delimiter until one works.
    Also handles: no headers, BOM, mixed line endings.
    """
    warnings = []
    file_size = os.path.getsize(filepath)
    use_chunks = file_size > LARGE_FILE_THRESHOLD

    for encoding in ENCODING_CASCADE:
        for delimiter in DELIMITER_CASCADE:
            try:
                if use_chunks:
                    # Read a small sample first to validate
                    sample = pd.read_csv(
                        filepath, encoding=encoding, sep=delimiter,
                        nrows=100, on_bad_lines='warn'
                    )
                else:
                    sample = pd.read_csv(
                        filepath, encoding=encoding, sep=delimiter,
                        nrows=100, on_bad_lines='warn'
                    )

                # Validate: must have >1 column (unless truly 1-column data)
                # and the first row shouldn't look like data got merged into one col
                if len(sample.columns) == 1 and delimiter != DELIMITER_CASCADE[-1]:
                    continue  # try next delimiter

                # Success path — now read full file
                if use_chunks:
                    chunks = pd.read_csv(
                        filepath, encoding=encoding, sep=delimiter,
                        chunksize=CHUNK_SIZE, on_bad_lines='warn',
                        low_memory=False,
                    )
                    df = pd.concat(chunks, ignore_index=True)
                    warnings.append(f"Large file ({file_size // (1024*1024)}MB) — processed in chunks")
                else:
                    df = pd.read_csv(
                        filepath, encoding=encoding, sep=delimiter,
                        on_bad_lines='warn', low_memory=False,
                    )

                if encoding != 'utf-8':
                    warnings.append(f"Encoding detected: {encoding}")
                if delimiter != ',':
                    delim_name = {';': 'semicolon', '\t': 'tab', '|': 'pipe'}.get(delimiter, delimiter)
                    warnings.append(f"Delimiter detected: {delim_name}")

                # Check for no-header situation
                df, header_warnings = _check_header(df)
                warnings.extend(header_warnings)

                return df, warnings

            except (UnicodeDecodeError, pd.errors.ParserError):
                continue
            except Exception as e:
                logger.warning(f"CSV parse attempt failed ({encoding}, {delimiter}): {e}")
                continue

    raise ValueError(
        "Could not parse CSV with any encoding/delimiter combination. "
        "Please verify the file format."
    )


def _check_header(df):
    """
    Detect if the first row is actually data (no real header).
    Heuristic: if ALL column names look like data values, assume no header.
    """
    warnings = []
    cols = list(df.columns)

    # If all column names are generic (Unnamed: X), pandas already handled it
    unnamed_count = sum(1 for c in cols if str(c).startswith('Unnamed'))
    if unnamed_count == len(cols):
        df.columns = [f'col_{i}' for i in range(len(cols))]
        warnings.append("No header detected — auto-named columns")
        return df, warnings

    # Check: do column names look like actual data?
    looks_like_data = 0
    for c in cols:
        c_str = str(c).strip()
        # If column name is a pure number or date-like, it's probably data
        try:
            float(c_str.replace(',', ''))
            looks_like_data += 1
            continue
        except ValueError:
            pass
        # Check if it matches a date pattern
        if re.match(r'^\d{1,4}[-/]\d{1,2}[-/]\d{1,4}$', c_str):
            looks_like_data += 1

    if looks_like_data > len(cols) * 0.5:
        # Re-read: the "header" is actually data
        # Prepend current columns as a data row
        new_row = pd.DataFrame([cols], columns=df.columns)
        df = pd.concat([new_row, df], ignore_index=True)
        df.columns = [f'col_{i}' for i in range(len(df.columns))]
        warnings.append("No header detected (first row looks like data) — auto-named columns")

    return df, warnings


# ═══════════════════════════════════════════════════════════════
# EXCEL PARSER
# ═══════════════════════════════════════════════════════════════

def _read_excel(filepath):
    """
    Read Excel file. Handle multi-sheet, merged cells.
    """
    warnings = []

    try:
        xl = pd.ExcelFile(filepath)
    except Exception as e:
        if 'password' in str(e).lower() or 'encrypted' in str(e).lower():
            raise ValueError("File is password protected — cannot parse")
        raise ValueError(f"Cannot read Excel file: {e}")

    sheets = xl.sheet_names
    if len(sheets) == 0:
        raise ValueError("Excel file has no sheets")

    if len(sheets) > 1:
        warnings.append(
            f"Multiple sheets detected: {sheets}. Using first sheet '{sheets[0]}'. "
            f"Other sheets available: {', '.join(sheets[1:])}"
        )

    df = xl.parse(sheets[0])

    if len(df) == 0:
        # Try other sheets
        for sheet in sheets[1:]:
            df = xl.parse(sheet)
            if len(df) > 0:
                warnings.append(f"First sheet was empty, using sheet '{sheet}'")
                break

    return df, warnings


# ═══════════════════════════════════════════════════════════════
# JSON PARSER
# ═══════════════════════════════════════════════════════════════

def _read_json(filepath):
    """Read JSON file. Handle arrays, nested objects, records."""
    warnings = []

    with open(filepath, 'r', encoding='utf-8') as f:
        raw = f.read()

    try:
        import json
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON: {e}")

    if isinstance(data, list):
        if len(data) == 0:
            raise ValueError("JSON array is empty")
        if isinstance(data[0], dict):
            df = pd.json_normalize(data, max_level=2)
        elif isinstance(data[0], list):
            df = pd.DataFrame(data)
            df.columns = [f'col_{i}' for i in range(len(df.columns))]
            warnings.append("JSON array of arrays — auto-named columns")
        else:
            df = pd.DataFrame({'value': data})
            warnings.append("JSON is a flat array — single column 'value'")
    elif isinstance(data, dict):
        # Could be {key: [values]} or nested
        try:
            df = pd.DataFrame(data)
        except ValueError:
            df = pd.json_normalize(data, max_level=2)
            warnings.append("Nested JSON — flattened to 2 levels")
    else:
        raise ValueError("Unsupported JSON structure")

    return df, warnings


# ═══════════════════════════════════════════════════════════════
# PARQUET PARSER
# ═══════════════════════════════════════════════════════════════

def _read_parquet(filepath):
    """Read Parquet file directly."""
    try:
        df = pd.read_parquet(filepath, engine='pyarrow')
        return df, []
    except Exception as e:
        raise ValueError(f"Cannot read Parquet file: {e}")


# ═══════════════════════════════════════════════════════════════
# ARCHIVE PARSER
# ═══════════════════════════════════════════════════════════════

def _read_archive(filepath):
    """
    Extract archive, find data files inside, parse the first one.
    Rejects executables.
    """
    warnings = []
    data_extensions = {'csv', 'tsv', 'txt', 'xlsx', 'xls', 'json', 'parquet'}
    dangerous_extensions = {'exe', 'bat', 'sh', 'cmd', 'ps1', 'py', 'js'}

    with tempfile.TemporaryDirectory() as tmpdir:
        # Extract
        if zipfile.is_zipfile(filepath):
            with zipfile.ZipFile(filepath, 'r') as zf:
                names = zf.namelist()
                # Security: check for path traversal
                for name in names:
                    if '..' in name or name.startswith('/'):
                        raise ValueError("Archive contains unsafe paths")
                zf.extractall(tmpdir)
        elif tarfile.is_tarfile(filepath):
            with tarfile.open(filepath, 'r:*') as tf:
                names = tf.getnames()
                for name in names:
                    if '..' in name or name.startswith('/'):
                        raise ValueError("Archive contains unsafe paths")
                tf.extractall(tmpdir)
        else:
            raise ValueError("Unsupported archive format")

        # Find data files
        data_files = []
        for root, dirs, files in os.walk(tmpdir):
            for f in files:
                ext = _get_extension(f)
                if ext in dangerous_extensions:
                    warnings.append(f"Skipped potentially dangerous file: {f}")
                    continue
                if ext in data_extensions:
                    data_files.append(os.path.join(root, f))

        if not data_files:
            raise ValueError("No supported data files found in archive")

        if len(data_files) > 1:
            warnings.append(
                f"Archive contains {len(data_files)} data files. "
                f"Using: {os.path.basename(data_files[0])}"
            )

        # Parse the first data file
        df, parse_warnings = read_file(data_files[0])
        warnings.extend(parse_warnings)

    return df, warnings


# ═══════════════════════════════════════════════════════════════
# DATA CLEANING
# ═══════════════════════════════════════════════════════════════

def _clean_dataframe(df):
    """
    Post-parse cleaning applied to every dataset:
    - Strip whitespace from string columns
    - Drop all-null columns
    - Handle duplicate column names
    - Remove trailing empty columns (from trailing commas)
    """
    warnings = []

    # Strip whitespace from string columns
    for col in df.select_dtypes(include=['object']).columns:
        df[col] = df[col].astype(str).str.strip()
        df[col] = df[col].replace({'nan': np.nan, 'None': np.nan, '': np.nan})

    # Drop all-null columns
    null_cols = df.columns[df.isnull().all()].tolist()
    if null_cols:
        df = df.drop(columns=null_cols)
        warnings.append(f"Dropped {len(null_cols)} all-null column(s): {null_cols[:5]}")

    # Handle duplicate column names
    cols = list(df.columns)
    seen = {}
    new_cols = []
    for c in cols:
        c_str = str(c)
        if c_str in seen:
            seen[c_str] += 1
            new_name = f"{c_str}_{seen[c_str]}"
            new_cols.append(new_name)
            warnings.append(f"Renamed duplicate column '{c_str}' → '{new_name}'")
        else:
            seen[c_str] = 0
            new_cols.append(c_str)
    df.columns = new_cols

    return df, warnings


# ═══════════════════════════════════════════════════════════════
# UTILITIES
# ═══════════════════════════════════════════════════════════════

def _get_extension(filename):
    """Get file extension, handling .tar.gz."""
    name = filename.lower()
    if name.endswith('.tar.gz'):
        return 'tar.gz'
    return name.rsplit('.', 1)[-1] if '.' in name else ''
