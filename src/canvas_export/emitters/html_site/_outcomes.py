"""Instructor-facing learning outcomes page.

Surfaces ``learning_outcomes`` (definitions) and ``learning_outcome_groups``
(course-scoped hierarchy). The Canvas data model also nests outcomes inside
outcome groups via ``content_tags`` with ``context_type='LearningOutcomeGroup'``,
but the current SQL (``queries.OUTCOME_LINKS_SQL``) only fetches the *course*-
context content_tags, so per-outcome group membership isn't available here.
We render the group tree by title only and list outcomes flat below it.
"""

from __future__ import annotations

import json
import logging
from html import escape
from typing import Any

log = logging.getLogger(__name__)


def _parse_ratings(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return []
    if isinstance(value, list):
        return [r for r in value if isinstance(r, dict)]
    return []


def _outcome_html(outcome: dict[str, Any]) -> str:
    title = escape(str(outcome.get("title") or outcome.get("display_name") or "Outcome"))
    description = outcome.get("description") or ""  # Already HTML in CD2.
    mastery = outcome.get("mastery_points")
    pts_poss = outcome.get("points_possible")
    rows: list[str] = []
    if mastery is not None:
        rows.append(f"<strong>Mastery:</strong> {float(mastery):g}")
    if pts_poss is not None:
        rows.append(f"<strong>Points possible:</strong> {float(pts_poss):g}")
    method = outcome.get("calculation_method")
    if method:
        ci = outcome.get("calculation_int")
        rows.append(
            f"<strong>Calculation:</strong> {escape(str(method))}"
            + (f" ({ci})" if ci is not None else "")
        )
    meta = (
        f'<p class="outcome-meta">{" &middot; ".join(rows)}</p>' if rows else ""
    )

    ratings = _parse_ratings(outcome.get("ratings") or outcome.get("data"))
    if ratings:
        cells = "\n".join(
            f"<tr><td>{escape(str(r.get('description') or ''))}</td>"
            f"<td>{float(r.get('points') or 0):g}</td></tr>"
            for r in ratings
        )
        ratings_html = (
            '<table class="outcome-ratings">\n'
            "<thead><tr><th>Rating</th><th>Points</th></tr></thead>\n"
            f"<tbody>\n{cells}\n</tbody>\n</table>"
        )
    else:
        ratings_html = ""

    return (
        f'<li class="outcome-item">\n'
        f"<h3>{title}</h3>\n"
        f"{meta}\n"
        f"<div class=\"outcome-description\">{description}</div>\n"
        f"{ratings_html}\n"
        f"</li>"
    )


def _group_tree_html(groups: list[dict[str, Any]]) -> str:
    """Render outcome-group hierarchy as nested <ul>.

    Roots are the groups whose parent_outcome_group_id is null or refers to
    a group outside this list (e.g. the course's vanity root).
    """
    if not groups:
        return ""
    by_parent: dict[str | None, list[dict[str, Any]]] = {}
    ids = {str(g.get("id")) for g in groups if g.get("id") is not None}
    for g in groups:
        parent = g.get("parent_outcome_group_id")
        key = str(parent) if parent is not None and str(parent) in ids else None
        by_parent.setdefault(key, []).append(g)

    def render_node(node: dict[str, Any]) -> str:
        gid = str(node.get("id"))
        title = escape(str(node.get("title") or "Outcome group"))
        children = sorted(
            by_parent.get(gid, []),
            key=lambda g: (int(g.get("position") or 0), str(g.get("id") or "")),
        )
        sub = (
            "<ul>\n" + "\n".join(render_node(c) for c in children) + "\n</ul>"
            if children
            else ""
        )
        return f"<li>{title}{sub}</li>"

    roots = sorted(
        by_parent.get(None, []),
        key=lambda g: (int(g.get("position") or 0), str(g.get("id") or "")),
    )
    if not roots:
        return ""
    return (
        '<div class="outcome-tree">\n<h2>Outcome groups</h2>\n<ul>\n'
        + "\n".join(render_node(r) for r in roots)
        + "\n</ul>\n</div>"
    )


def outcomes_body(
    outcomes: list[dict[str, Any]],
    groups: list[dict[str, Any]],
    links: list[dict[str, Any]],
) -> str:
    """Render the outcomes page.

    *links* is currently informational only — it confirms each outcome is
    course-aligned (the same outcomes appear in *outcomes*). Returns empty
    string when there's no outcome data to render.
    """
    _ = links  # currently only used as a presence signal; outcomes are pre-filtered
    if not outcomes and not groups:
        return ""

    banner = (
        '<div class="admin-banner"><strong>Learning outcomes</strong> &mdash; '
        "outcomes aligned to this course. Per-assignment alignments aren't "
        "rendered in this view.</div>\n"
    )
    tree = _group_tree_html(groups)
    if outcomes:
        items = "\n".join(_outcome_html(o) for o in outcomes)
        outcomes_block = (
            f"<h2>Outcomes ({len(outcomes)})</h2>\n"
            f'<ul class="outcome-list">\n{items}\n</ul>'
        )
    else:
        outcomes_block = ""
    return f"{banner}{tree}\n{outcomes_block}"
