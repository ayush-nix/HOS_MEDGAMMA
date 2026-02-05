"""Utility functions for serializing MongoDB documents to JSON."""
from bson import ObjectId
from datetime import datetime


def make_json_serializable(data):
    """
    Recursively convert MongoDB documents to JSON-serializable format:
    - ObjectId → str
    - datetime → ISO format string
    - Works with nested lists/dicts
    """
    if isinstance(data, dict):
        return {k: make_json_serializable(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [make_json_serializable(item) for item in data]
    elif isinstance(data, ObjectId):
        return str(data)
    elif isinstance(data, datetime):
        return data.isoformat()
    else:
        return data







