"""Shared UTC datetime helpers.

Every timestamp returned by the backend API should be timezone-aware
(ISO 8601 with explicit UTC offset) so that JavaScript's ``new Date()``
never interprets it as local time.

Usage::

    from api.v1.utils.timezone import utc_now, utc_now_iso

    utc_now()      # → datetime(…, tzinfo=timezone.utc)
    utc_now_iso()  # → "2026-04-24T10:00:00Z"
"""

from datetime import datetime, timezone


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string with trailing ``Z``."""
    return utc_now().isoformat().replace("+00:00", "Z")
