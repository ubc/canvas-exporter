"""Instructor-facing assignment-groups page.

Surfaces the grading group hierarchy: name, weight (when the course uses
``percent`` weighting), drop-lowest / drop-highest rules, and never-drop
assignment titles. Linked from ``admin.html``.

The student-facing index already groups assignments by ``assignment_group``
but doesn't expose the *rules* — that's what this page is for.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from html import escape
from typing import Any

from canvas_export.model.course import Assignment

log = logging.getLogger(__name__)


def _parse_rules(value: Any) -> dict[str, Any]:
    """Return the parsed rules dict.

    Canvas stores ``rules`` either as a colon/newline-separated string
    (``drop_lowest:1\\ndrop_highest:0\\nnever_drop:1,2,3``) or as a JSON
    object. Both shapes show up in real-world CD2; tolerate either.
    """
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return {}
        if s.startswith("{"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    return parsed
            except (ValueError, TypeError):
                return {}
            return {}
        # Colon/newline form: split on newlines or semicolons.
        out: dict[str, Any] = {}
        for line in s.replace(";", "\n").splitlines():
            if ":" not in line:
                continue
            key, _, val = line.partition(":")
            key = key.strip()
            val = val.strip()
            if not key:
                continue
            if key == "never_drop":
                out[key] = [v.strip() for v in val.split(",") if v.strip()]
            else:
                try:
                    out[key] = int(val)
                except ValueError:
                    out[key] = val
        return out
    return {}


def assignment_groups_body(
    groups: Sequence[Mapping[str, Any]],
    assignments: Sequence[Mapping[str, Any]],
    *,
    weighting_scheme: str | None,
) -> str:
    """Render an admin-only table of assignment groups + their rules.

    *weighting_scheme* is ``courses.group_weighting_scheme`` ("percent" or
    other); when it's "percent" the Weight column is meaningful, otherwise
    weights are informational only.
    """
    if not groups:
        return ""

    title_by_id: dict[str, str] = {}
    for a in assignments:
        aid = a.get("id")
        if aid is None:
            continue
        # Assignment() wants the row in its TypedDict shape; the runtime
        # contract is a Mapping, so cast() to keep ty happy without copying.
        title_by_id[str(aid)] = Assignment(a).title  # ty: ignore[invalid-argument-type]

    is_percent = (weighting_scheme or "").lower() == "percent"
    rows: list[str] = []
    groups_sorted = sorted(
        groups, key=lambda g: (int(g.get("position") or 0), str(g.get("id") or ""))
    )
    for g in groups_sorted:
        gid = str(g.get("id") or "")
        name = str(g.get("name") or f"Group {gid}")
        weight = g.get("group_weight")
        weight_cell = f"{float(weight):.1f}%" if weight is not None and is_percent else (
            f"{float(weight):.1f}" if weight is not None else ""
        )
        rules = _parse_rules(g.get("rules"))
        drop_lowest = rules.get("drop_lowest") or 0
        drop_highest = rules.get("drop_highest") or 0
        never_drop_ids = rules.get("never_drop") or []
        if isinstance(never_drop_ids, list) and never_drop_ids:
            never_drop_titles = ", ".join(
                title_by_id.get(str(i), str(i)) for i in never_drop_ids
            )
        else:
            never_drop_titles = ""
        rows.append(
            "<tr>"
            f'<td>{escape(name)}</td>'
            f"<td>{escape(weight_cell)}</td>"
            f"<td>{drop_lowest or ''}</td>"
            f"<td>{drop_highest or ''}</td>"
            f"<td>{escape(never_drop_titles)}</td>"
            "</tr>"
        )

    weighting_note = (
        f"<p><em>Course weighting scheme: <strong>{escape(weighting_scheme or 'equally-weighted')}</strong>.</em></p>"
    )
    table = (
        '<table class="assignment-groups-table">\n'
        "<thead><tr>"
        "<th>Group</th><th>Weight</th><th>Drop lowest</th><th>Drop highest</th>"
        "<th>Never drop</th>"
        "</tr></thead>\n"
        f"<tbody>\n{chr(10).join(rows)}\n</tbody>\n</table>"
    )
    banner = (
        '<div class="admin-banner"><strong>Assignment groups</strong> &mdash; '
        "the gradebook hierarchy and per-group rules. Drop rules apply per "
        "student to the lowest/highest scores in each group.</div>\n"
    )
    return f"{banner}{weighting_note}\n{table}"
