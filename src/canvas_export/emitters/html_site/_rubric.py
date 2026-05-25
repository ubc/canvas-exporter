"""Rubric HTML rendering — instructor-facing criteria/ratings table."""

from __future__ import annotations

from html import escape
from typing import Any

from canvas_export.emitters.html_site._envelope import meta_box
from canvas_export.model.course import Rubric


def _bool_label(v: Any) -> str:
    if v is None:
        return ""
    return "Yes" if bool(v) else "No"


def _associations_block(
    associations: list[tuple[str, str, dict[str, Any]]],
    rubric: Rubric,
) -> str:
    """Render the per-association config table.

    Each entry is ``(assignment_title, href, raw_association_dict)``. The
    table shows the flags Canvas tracks on each association (use_for_grading,
    hide_points, hide_score_total, purpose).
    """
    if not associations:
        return ""
    free_form = bool(rubric.raw.get("free_form_criterion_comments"))
    rows: list[str] = []
    for title, href, ra in associations:
        link = f'<a href="{escape(href)}">{escape(title)}</a>' if href else escape(title)
        rows.append(
            "<tr>"
            f"<td>{link}</td>"
            f"<td>{_bool_label(ra.get('use_for_grading'))}</td>"
            f"<td>{_bool_label(ra.get('hide_points'))}</td>"
            f"<td>{_bool_label(ra.get('hide_score_total'))}</td>"
            f"<td>{escape(str(ra.get('purpose') or ''))}</td>"
            "</tr>"
        )
    table = (
        '<table class="rubric-associations">\n'
        "<thead><tr>"
        "<th>Assignment</th><th>Used for grading</th><th>Hide points</th>"
        "<th>Hide score total</th><th>Purpose</th>"
        "</tr></thead>\n"
        f"<tbody>\n{chr(10).join(rows)}\n</tbody>\n</table>"
    )
    note = (
        "<p><em>Free-form criterion comments are enabled — graders write "
        "comments per criterion instead of selecting a fixed rating.</em></p>"
        if free_form
        else ""
    )
    return f"<h2>Associations</h2>\n{note}{table}"


def rubric_body(
    rubric: Rubric,
    associations: list[tuple[str, str, dict[str, Any]]] | None = None,
) -> str:
    """Render one rubric as a criteria/ratings table.

    *associations* is a list of ``(assignment_title, href, raw_association_dict)``
    for each assignment that uses this rubric. The raw association dict is
    rendered as a small flags table so instructors see use_for_grading /
    hide_points / hide_score_total / purpose.
    """
    associations = associations or []
    rows: list[str] = []
    for crit in rubric.criteria:
        desc = escape(str(crit.get("description") or ""))
        long_desc = crit.get("long_description")
        if long_desc:
            desc = f"{desc}<br/><em>{escape(str(long_desc))}</em>"
        pts = crit.get("points")
        pts_cell = (
            f'<td class="rubric-criterion-points">{float(pts):g} pts</td>'
            if pts is not None
            else "<td></td>"
        )
        rating_parts: list[str] = []
        for rating in crit.get("ratings") or []:
            r_pts = rating.get("points")
            r_pts_str = f"{float(r_pts):g} pts" if r_pts is not None else ""
            r_desc = escape(str(rating.get("description") or ""))
            r_long = rating.get("long_description")
            cell = f"<strong>{r_desc}</strong>"
            if r_pts_str:
                cell += f' <span class="rubric-criterion-points">({r_pts_str})</span>'
            if r_long:
                cell += f"<br/>{escape(str(r_long))}"
            rating_parts.append(f"<td>{cell}</td>")
        rating_cells = "".join(rating_parts) or "<td></td>"
        rows.append(f"<tr><td>{desc}</td>{pts_cell}{rating_cells}</tr>")

    table = (
        '<table class="rubric-table">\n'
        '<thead><tr><th>Criterion</th><th>Points</th><th colspan="99">Ratings</th></tr></thead>\n'
        f"<tbody>\n{''.join(rows)}\n</tbody>\n</table>"
        if rows
        else "<p><em>No criteria defined.</em></p>"
    )

    pts_total = rubric.points_possible
    meta = meta_box([("Total points", f"{pts_total:.1f}")] if pts_total else [])

    assoc_block = _associations_block(associations, rubric)

    banner = (
        '<div class="admin-banner"><strong>Rubric</strong> &mdash; '
        "instructor view of the grading criteria.</div>\n"
    )
    return f"{banner}{meta}\n{table}\n{assoc_block}"
