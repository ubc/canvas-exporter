"""Date / submission-type formatting and the assignment metadata box."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from canvas_export.emitters._dates import to_utc
from canvas_export.emitters.html_site._envelope import meta_box
from canvas_export.model.course import Assignment

_SUBMISSION_TYPE_LABELS: dict[str, str] = {
    "online_text_entry": "Online text entry",
    "online_upload": "File upload",
    "online_url": "Website URL",
    "online_quiz": "Quiz",
    "media_recording": "Media recording",
    "student_annotation": "Student annotation",
    "discussion_topic": "Discussion",
    "external_tool": "External tool",
    "on_paper": "On paper",
    "none": "No submission",
}


def fmt_date(value: object) -> str:
    """Format an ISO-8601 timestamp as ``Feb 15, 2026 11:59 PM UTC``.

    Returns the input string unchanged on parse failure so we never lose data.
    """
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=UTC)
    else:
        s = str(value).replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return str(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
    return dt.strftime("%b %d, %Y %I:%M %p %Z").replace(" 0", " ")


def format_display_date(value: str | datetime | None) -> str | None:
    """Return ``Mar 3, 2026`` or None — date only, no time-of-day.

    Used for page/announcement metadata where time-of-day adds noise.
    """
    dt = to_utc(value)
    if dt is None:
        return None
    return dt.strftime("%b %d, %Y").replace(" 0", " ")


def page_meta_line(raw: Any) -> str | None:
    """``Last updated Mar 3, 2026`` for a wiki_pages row, or None."""
    formatted = format_display_date(raw.get("updated_at"))
    return f"Last updated {formatted}" if formatted else None


def discussion_meta_line(raw: Any) -> str | None:
    """``Posted Mar 3, 2026`` for a discussion_topics row, or None.

    Prefers ``posted_at`` (the topic publication date) over ``created_at``.
    """
    formatted = format_display_date(raw.get("posted_at") or raw.get("created_at"))
    return f"Posted {formatted}" if formatted else None


def humanize_submission_types(types: list[str]) -> str:
    if not types:
        return ""
    return ", ".join(_SUBMISSION_TYPE_LABELS.get(t, t) for t in types)


def assignment_meta_html(assign: Assignment) -> str:
    raw = assign.raw
    rows: list[tuple[str, str]] = []
    pts = raw.get("points_possible")
    if pts is not None:
        rows.append(("Points", f"{float(pts):.1f}"))
    rows.append(("Due", fmt_date(raw.get("due_at"))))
    rows.append(("Available from", fmt_date(raw.get("unlock_at"))))
    rows.append(("Available until", fmt_date(raw.get("lock_at"))))
    rows.append(("Submission types", humanize_submission_types(assign.submission_types)))
    return meta_box(rows)
