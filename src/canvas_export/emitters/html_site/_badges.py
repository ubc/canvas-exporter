"""Type / publish-state badges shown on pages and the index.

Kind is the content category (page, quiz, etc.) — always rendered.
State is the publish status — rendered only when it deviates from the default
"published" so normal content stays visually quiet.
"""

from __future__ import annotations

from html import escape
from typing import Any

_KIND_LABELS: dict[str, str] = {
    "page": "Page",
    "assignment": "Assignment",
    "quiz": "Quiz",
    "discussion": "Discussion",
    "announcement": "Announcement",
    "module": "Module",
}

_STATE_LABELS: dict[str, str] = {
    "published": "Published",
    "unpublished": "Unpublished",
    "scheduled": "Scheduled",
}


def kind_label(kind: str) -> str:
    return _KIND_LABELS.get(kind, kind.title())


def content_state(raw: Any) -> str:
    """Map a Canvas row's published-state into a stable label.

    Returns one of: ``published``, ``unpublished``, ``scheduled``.
    The CD2 column varies by content type:
    - pages/discussions/modules: workflow_state == 'active' is published
    - assignments: workflow_state == 'published'
    - quizzes: workflow_state == 'available' (or explicit ``published`` bool)
    - discussions: workflow_state == 'post_delayed' is scheduled
    Anything else falls back to "published" so we never accidentally label
    real content as unpublished from an unfamiliar enum value.
    """
    pub = raw.get("published") if isinstance(raw, dict) else None
    if pub is True:
        return "published"
    if pub is False:
        return "unpublished"
    ws = (raw.get("workflow_state") or "").lower() if isinstance(raw, dict) else ""
    if ws == "post_delayed":
        return "scheduled"
    if ws in {"active", "published", "available"}:
        return "published"
    if ws == "unpublished":
        return "unpublished"
    return "published"


def kind_badge_html(kind: str) -> str:
    return (
        f'<span class="badge badge-kind badge-kind-{escape(kind)}">'
        f"{escape(kind_label(kind))}</span>"
    )


def state_badge_html(state: str) -> str:
    """Return badge markup for a non-default state, or '' for ``published``."""
    if state == "published":
        return ""
    label = _STATE_LABELS.get(state, state.title())
    return f'<span class="badge badge-state badge-state-{escape(state)}">{escape(label)}</span>'


def badges_html(kind: str, state: str) -> str:
    """Type badge plus state pill (state pill omitted when default)."""
    return kind_badge_html(kind) + state_badge_html(state)
