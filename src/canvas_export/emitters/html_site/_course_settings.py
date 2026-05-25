"""Instructor-facing course settings page.

Surfaces ``courses`` row fields (term, dates, visibility, default view) plus
the joined ``enrollment_term`` row. Linked from ``admin.html``.
"""

from __future__ import annotations

from html import escape
from typing import Any

from canvas_export.emitters.html_site._format import fmt_date
from canvas_export.model.course import Course


def _yes_no(v: Any) -> str:
    if v is None:
        return ""
    return "Yes" if bool(v) else "No"


def _row(label: str, value: str | None) -> str:
    if not value:
        return ""
    return f"<tr><th>{escape(label)}</th><td>{escape(value)}</td></tr>"


def course_settings_body(course: Course, term: dict[str, Any] | None) -> str:
    """Render a key/value table summarizing course-level configuration.

    Empty cells are dropped so a sparse fixture doesn't show a wall of blanks.
    """
    raw = course.raw
    rows: list[str] = []
    rows.append(_row("Course name", course.name))
    rows.append(_row("Course code", course.code or ""))
    sis = raw.get("sis_source_id")
    rows.append(_row("SIS ID", str(sis) if sis else ""))
    rows.append(_row("Workflow state", str(raw.get("workflow_state") or "")))
    rows.append(_row("Default view", str(raw.get("default_view") or "")))
    rows.append(_row("Time zone", str(raw.get("time_zone") or "")))
    rows.append(_row("License", str(raw.get("license") or "")))
    rows.append(_row("Start date", fmt_date(raw.get("start_at"))))
    rows.append(_row("End date", fmt_date(raw.get("end_at"))))
    rows.append(_row("Conclude date", fmt_date(raw.get("conclude_at"))))
    rows.append(_row("Course format", str(raw.get("course_format") or "")))
    rows.append(_row("Public", _yes_no(raw.get("is_public"))))
    rows.append(_row("Public syllabus", _yes_no(raw.get("public_syllabus"))))
    rows.append(_row("Open enrollment", _yes_no(raw.get("open_enrollment"))))
    rows.append(_row("Self enrollment", _yes_no(raw.get("self_enrollment"))))
    rows.append(
        _row(
            "Restrict enrollments to course dates",
            _yes_no(raw.get("restrict_enrollments_to_course_dates")),
        )
    )
    rows.append(_row("Hide final grades", _yes_no(raw.get("hide_final_grades"))))

    if term:
        rows.append(_row("Term", str(term.get("name") or "")))
        rows.append(_row("Term start", fmt_date(term.get("start_at"))))
        rows.append(_row("Term end", fmt_date(term.get("end_at"))))

    body_rows = "\n".join(r for r in rows if r)
    table = f'<table class="meta-table">\n<tbody>\n{body_rows}\n</tbody>\n</table>'
    banner = (
        '<div class="admin-banner"><strong>Course settings</strong> &mdash; '
        "instructor reference; mirrors the Canvas Course Settings panel.</div>\n"
    )
    return f"{banner}{table}"
