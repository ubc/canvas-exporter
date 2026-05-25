"""Render a Canvas question bank as an instructor-only HTML page.

Question banks aren't quizzes — they're a pool of reusable questions. This
renders the bank's questions one after another with answers always visible
(banks live on the admin index, not in student-facing nav).
"""

from __future__ import annotations

import logging
from html import escape

from canvas_export.emitters.html_site._quiz import question_html
from canvas_export.model.question_data import MalformedQuestion, parse_question_data

log = logging.getLogger(__name__)


def render_bank(
    title: str,
    questions: list[dict],
    used_by_quizzes: list[tuple[str, str, str]] | None = None,
) -> str:
    """Return HTML body for a question bank page.

    *questions* is a list of ``assessment_questions`` rows; their
    ``question_data`` is parsed with the same parser used for quiz_questions
    so the cloze / scrubbing / double-encoding logic applies uniformly.

    *used_by_quizzes* is a list of ``(quiz_title, href, note)`` for quizzes
    that pull from this bank — ``note`` is "random N of bank" or
    "direct reference", letting instructors trace where bank questions
    actually appear.
    """
    used_by_quizzes = used_by_quizzes or []
    items: list[str] = []
    for q_raw in questions:
        try:
            qd = parse_question_data(q_raw.get("question_data"))
        except MalformedQuestion as exc:
            log.warning(
                "bank %r question %s malformed: %s; skipping",
                title,
                q_raw.get("id"),
                exc,
            )
            continue
        items.append(f'<li class="question-item">\n{question_html(qd, show_answers=True)}\n</li>')
    questions_html = (
        f'<ol class="question-list">\n{"".join(items)}\n</ol>'
        if items
        else "<p><em>No questions in this bank.</em></p>"
    )
    banner = (
        '<div class="admin-banner"><strong>Question bank</strong> &mdash; '
        "instructor view; quizzes can reuse these questions directly or pull "
        "random selections via question groups.</div>\n"
    )
    count_line = f"<p><em>{len(items)} question{'s' if len(items) != 1 else ''}.</em></p>"

    if used_by_quizzes:
        rows = "\n".join(
            f'<li><a href="{escape(href)}">{escape(qtitle)}</a> '
            f"<em>({escape(note)})</em></li>"
            for qtitle, href, note in used_by_quizzes
        )
        used_block = (
            f'<h2>Used by quizzes</h2>\n<ul class="bank-used-by">\n{rows}\n</ul>'
        )
    else:
        used_block = ""

    return f"{banner}{count_line}\n{used_block}\n{questions_html}"
