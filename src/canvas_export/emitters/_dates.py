"""Shared date parsing for emitters.

Canvas timestamps arrive as ISO 8601 strings (sometimes with a trailing ``Z``)
or, occasionally, as already-parsed ``datetime`` objects. Parsing is centralised
here so the HTML, WXR, and any future emitter agree on edge cases.
"""

from __future__ import annotations

from datetime import UTC, datetime


def to_utc(iso: str | datetime | None) -> datetime | None:
    """Coerce an ISO 8601 string or datetime to a tz-aware UTC datetime."""
    if not iso:
        return None
    try:
        if isinstance(iso, datetime):
            return iso.astimezone(UTC) if iso.tzinfo else iso.replace(tzinfo=UTC)
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone(UTC)
    except ValueError, AttributeError, TypeError:
        return None
