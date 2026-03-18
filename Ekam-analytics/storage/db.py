"""
C2D Storage Layer — SQLite metadata operations.
Stores dataset metadata (schema, stats, file paths) for quick retrieval.
"""
import sqlite3
import json
import os
from datetime import datetime
from config import DB_PATH


def get_connection():
    """Get SQLite connection with row_factory for dict-like access."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create tables if they don't exist."""
    conn = get_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS datasets (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            original_name TEXT NOT NULL,
            upload_time TEXT NOT NULL,
            rows INTEGER,
            cols INTEGER,
            memory_bytes INTEGER,
            parquet_path TEXT,
            schema_json TEXT,
            stats_json TEXT,
            quality_json TEXT,
            status TEXT DEFAULT 'processing'
        )
    ''')
    conn.commit()
    conn.close()


def save_dataset(dataset_id, filename, original_name, rows, cols,
                 memory_bytes, parquet_path, schema_info=None,
                 stats_info=None, quality_info=None, status='ready'):
    """Insert or update a dataset record."""
    conn = get_connection()
    conn.execute('''
        INSERT OR REPLACE INTO datasets
            (id, filename, original_name, upload_time, rows, cols,
             memory_bytes, parquet_path, schema_json, stats_json,
             quality_json, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        dataset_id, filename, original_name,
        datetime.now().isoformat(), rows, cols, memory_bytes,
        parquet_path,
        json.dumps(schema_info) if schema_info else None,
        json.dumps(stats_info) if stats_info else None,
        json.dumps(quality_info) if quality_info else None,
        status,
    ))
    conn.commit()
    conn.close()


def update_dataset(dataset_id, **kwargs):
    """Update specific fields of a dataset record."""
    conn = get_connection()
    for key, value in kwargs.items():
        if key.endswith('_json') and not isinstance(value, str):
            value = json.dumps(value)
        conn.execute(
            f'UPDATE datasets SET {key} = ? WHERE id = ?',
            (value, dataset_id)
        )
    conn.commit()
    conn.close()


def get_dataset(dataset_id):
    """Retrieve a dataset record as dict."""
    conn = get_connection()
    row = conn.execute(
        'SELECT * FROM datasets WHERE id = ?', (dataset_id,)
    ).fetchone()
    conn.close()
    if row is None:
        return None
    result = dict(row)
    for key in ('schema_json', 'stats_json', 'quality_json'):
        if result.get(key):
            result[key] = json.loads(result[key])
    return result


def list_datasets():
    """List all datasets ordered by upload time descending."""
    conn = get_connection()
    rows = conn.execute(
        'SELECT id, original_name, upload_time, rows, cols, status '
        'FROM datasets ORDER BY upload_time DESC'
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_dataset(dataset_id):
    """Delete a dataset record."""
    conn = get_connection()
    conn.execute('DELETE FROM datasets WHERE id = ?', (dataset_id,))
    conn.commit()
    conn.close()


# Initialize DB on import
init_db()
