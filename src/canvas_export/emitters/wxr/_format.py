"""Date / status / value-shape helpers shared by WXR emit code."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from canvas_export.emitters._dates import to_utc

_FALLBACK_DATE = "2000-01-01 00:00:00"
_FALLBACK_PUBDATE = "Sat, 01 Jan 2000 00:00:00 +0000"


def parse_date(iso: str | datetime | None) -> tuple[str, str]:
    """Return (wp_date, rfc2822_date) from an ISO 8601 string or datetime, or fallback values."""
    dt = to_utc(iso)
    if dt is None:
        return _FALLBACK_DATE, _FALLBACK_PUBDATE
    return dt.strftime("%Y-%m-%d %H:%M:%S"), dt.strftime("%a, %d %b %Y %H:%M:%S +0000")


def format_dt(iso: str | datetime | None) -> str | None:
    """Human-readable UTC datetime (e.g. 'Feb 15, 2026 23:59 UTC') or None."""
    dt = to_utc(iso)
    return dt.strftime("%b %d, %Y %H:%M UTC") if dt else None


def pick_date(raw: Any) -> str | datetime | None:
    """Prefer updated_at, fall back to created_at — matches MBZ timemodified.

    Accepts any row TypedDict with optional ``updated_at`` / ``created_at``.
    """
    return raw.get("updated_at") or raw.get("created_at")


def pick_discussion_date(raw: Any) -> str | datetime | None:
    """Publication date for a Canvas discussion / announcement.

    WXR ``<pubDate>`` and ``<wp:post_date>`` are publication timestamps —
    for an announcement that's when it went out (``posted_at``), not when
    an instructor last edited it. Falls back to updated_at then created_at
    so old rows without ``posted_at`` keep working.
    """
    return raw.get("posted_at") or raw.get("updated_at") or raw.get("created_at")


def status(raw: Any) -> str:
    """Map Canvas published-state to WordPress post status (publish/draft).

    Canvas uses different shapes per item type:
    - pages/discussions: workflow_state == 'active' is published
    - assignments: workflow_state == 'published'
    - quizzes: workflow_state == 'available' OR explicit `published` bool
    """
    pub = raw.get("published")
    if pub is True:
        return "publish"
    if pub is False:
        return "draft"
    ws = (raw.get("workflow_state") or "").lower()
    return "publish" if ws in {"active", "published", "available"} else "draft"


def fmt_points(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return f"{float(value):g}"
    except TypeError, ValueError:
        return None


def split_csv_or_json(value: Any) -> list[str]:
    """Canvas submission_types/allowed_extensions arrives as CSV, JSON list,
    Postgres array literal (CD2 returns enum arrays as ``'{a,b}'`` strings),
    or Rails YAML dump (``'---\\n- ipynb\\n'``)."""
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    s = str(value).strip()
    if s.startswith("---"):
        return [
            line[2:].strip()
            for line in s.splitlines()
            if line.startswith("- ") and line[2:].strip()
        ]
    if s.startswith("["):
        import json as _json

        try:
            parsed = _json.loads(s)
        except ValueError, TypeError:
            parsed = None
        if isinstance(parsed, list):
            return [str(v).strip() for v in parsed if str(v).strip()]
    if s.startswith("{") and s.endswith("}"):
        s = s[1:-1]
    return [t.strip().strip('"') for t in s.split(",") if t.strip()]
