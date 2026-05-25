"""Quiz HTML rendering: questions, meta box, instructor settings."""

from __future__ import annotations

import logging
from html import escape

from canvas_export.emitters.html_site._envelope import meta_box
from canvas_export.emitters.html_site._format import fmt_date
from canvas_export.model.question_data import (
    Answer,
    MalformedQuestion,
    QuestionData,
    parse_question_data,
)
from canvas_export.model.quiz import Quiz
from canvas_export.model.rows import QuizRow

log = logging.getLogger(__name__)

_QTYPE_LABELS: dict[str, str] = {
    "multiple_choice_question": "Multiple Choice",
    "true_false_question": "True / False",
    "multiple_answers_question": "Multiple Answers",
    "short_answer_question": "Short Answer",
    "essay_question": "Essay",
    "file_upload_question": "File Upload",
    "numerical_question": "Numerical",
    "calculated_question": "Calculated",
    "fill_in_multiple_blanks_question": "Fill in the Blank",
    "multiple_dropdowns_question": "Dropdown",
    "matching_question": "Matching",
    "text_only_question": "Text",
}

# Canvas scoring policy → human label. Mirrors emitters/moodle/activities/quizzes.py
# keys so the HTML wording lines up with what the MBZ export carries.
_SCORING_POLICY_LABELS: dict[str, str] = {
    "keep_highest": "Keep highest",
    "keep_average": "Keep average",
    "keep_first": "Keep first",
    "keep_latest": "Keep latest",
}


def quiz_meta_rows(raw: QuizRow) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    pts = raw.get("points_possible")
    if pts is not None:
        rows.append(("Points", f"{float(pts):.1f}"))
    time_limit = raw.get("time_limit")
    if time_limit:
        rows.append(("Time limit", f"{time_limit} min"))
    attempts = raw.get("allowed_attempts")
    if attempts is not None:
        rows.append(("Allowed attempts", "Unlimited" if int(attempts) == -1 else str(attempts)))
    policy = raw.get("scoring_policy")
    if policy and int(raw.get("allowed_attempts") or 1) != 1:
        rows.append(("Scoring policy", _SCORING_POLICY_LABELS.get(policy, policy)))
    rows.append(("Due", fmt_date(raw.get("due_at"))))
    rows.append(("Available from", fmt_date(raw.get("unlock_at"))))
    rows.append(("Available until", fmt_date(raw.get("lock_at"))))
    return rows


def quiz_instructor_settings_rows(raw: QuizRow) -> list[tuple[str, str]]:
    """Quiz settings that matter to instructors but aren't student-facing."""
    rows: list[tuple[str, str]] = []
    if raw.get("shuffle_answers"):
        rows.append(("Shuffle answers", "Yes"))
    show_correct = raw.get("show_correct_answers")
    if show_correct is not None:
        rows.append(("Show correct answers", "Yes" if show_correct else "No"))
    if raw.get("hide_results"):
        rows.append(("Hide results", str(raw.get("hide_results"))))
    if raw.get("one_question_at_a_time"):
        rows.append(("One question at a time", "Yes"))
    if raw.get("cant_go_back"):
        rows.append(("Lock previous questions", "Yes"))
    if raw.get("access_code"):
        rows.append(("Access code", str(raw.get("access_code"))))
    return rows


def question_html(qd: QuestionData, *, show_answers: bool = False) -> str:
    label = escape(_QTYPE_LABELS.get(qd.question_type, qd.question_type))
    header = f'<span class="question-type">{label}</span>'
    if show_answers and qd.points_possible:
        header += (
            f'<span class="question-points">{qd.points_possible:g} '
            f"pt{'' if qd.points_possible == 1 else 's'}</span>"
        )
    parts = [header, qd.question_text]

    qtype = qd.question_type
    if qtype in ("multiple_choice_question", "true_false_question", "multiple_answers_question"):
        li_items: list[str] = []
        for a in qd.answers:
            text = a.html if a.html else escape(a.text)
            cls = ' class="answer-correct"' if show_answers and a.weight > 0 else ""
            inner = text
            if show_answers and a.comments:
                inner += f'<div class="answer-feedback">{escape(a.comments)}</div>'
            li_items.append(f"<li{cls}>{inner}</li>")
        parts.append(f'<ol type="A" class="answer-list">\n{"".join(li_items)}\n</ol>')

    elif qtype == "short_answer_question":
        if show_answers and qd.answers:
            accepted = ", ".join(escape(a.text) for a in qd.answers if a.text)
            if accepted:
                parts.append(
                    f'<div class="short-answer-list"><strong>Accepted:</strong> {accepted}</div>'
                )

    elif qtype == "matching_question":
        if show_answers:
            rows = "\n".join(
                f"<tr><td>{escape(a.text)}</td><td>&#8594;</td>"
                f"<td>{escape(a.right or '')}</td></tr>"
                for a in qd.answers
            )
            parts.append(f'<table class="matching-table">\n{rows}\n</table>')
        else:
            # Student view: prompts on the left, the pool of right-hand options
            # listed separately so the correct pairing isn't given away. Sorting
            # the pool also defeats any ordering signal that lined up with the
            # prompts in the source data.
            prompts = "\n".join(f"<li>{escape(a.text)}</li>" for a in qd.answers if a.text)
            choices = sorted({a.right for a in qd.answers if a.right})
            choices_html = "\n".join(f"<li>{escape(c)}</li>" for c in choices)
            parts.append(
                f'<ol class="matching-prompts">\n{prompts}\n</ol>\n'
                f'<p class="matching-choices-label"><strong>Choose from:</strong></p>\n'
                f'<ul class="matching-choices">\n{choices_html}\n</ul>'
            )

    elif qtype == "multiple_dropdowns_question":
        # The pool of answers IS what the student sees in the dropdown — list
        # them all (without marking the correct ones in student view).
        blanks: dict[str, list[Answer]] = {}
        for a in qd.answers:
            if a.blank_id:
                blanks.setdefault(a.blank_id, []).append(a)
        if blanks:
            items = "\n".join(
                f"<li>[{escape(bid)}]: {', '.join(escape(a.text) for a in ans if a.text)}</li>"
                for bid, ans in blanks.items()
            )
            parts.append(f"<ul>\n{items}\n</ul>")

    elif qtype == "fill_in_multiple_blanks_question":
        # Type-the-answer blanks: showing the accepted values would leak the
        # answer key. Student view names each blank only; answer key shows the
        # accepted values per blank.
        blanks: dict[str, list[Answer]] = {}
        for a in qd.answers:
            if a.blank_id:
                blanks.setdefault(a.blank_id, []).append(a)
        if blanks:
            if show_answers:
                items = "\n".join(
                    f"<li>[{escape(bid)}]: {', '.join(escape(a.text) for a in ans if a.text)}</li>"
                    for bid, ans in blanks.items()
                )
            else:
                items = "\n".join(f"<li>[{escape(bid)}]: ___</li>" for bid in blanks)
            parts.append(f"<ul>\n{items}\n</ul>")

    elif qtype in ("numerical_question", "calculated_question"):
        if show_answers:
            for a in qd.answers:
                if a.numerical_answer_type == "range" and a.start is not None and a.end is not None:
                    parts.append(f"<p><em>Range: {a.start}–{a.end}</em></p>")
                elif a.exact is not None:
                    margin = a.margin or 0.0
                    if margin:
                        parts.append(f"<p><em>Answer: {a.exact} ± {margin}</em></p>")
                    else:
                        parts.append(f"<p><em>Answer: {a.exact}</em></p>")
        else:
            parts.append("<p><em>Numerical answer expected.</em></p>")

    if show_answers:
        feedback_rows: list[str] = []
        if qd.correct_comments:
            feedback_rows.append(f"<strong>If correct:</strong> {escape(qd.correct_comments)}")
        if qd.incorrect_comments:
            feedback_rows.append(f"<strong>If incorrect:</strong> {escape(qd.incorrect_comments)}")
        if qd.neutral_comments:
            feedback_rows.append(
                f"<strong>General feedback:</strong> {escape(qd.neutral_comments)}"
            )
        if feedback_rows:
            parts.append(f'<div class="question-feedback">{"<br/>".join(feedback_rows)}</div>')

    return "\n".join(parts)


def render_quiz(quiz: Quiz, raw: QuizRow, questions: list[dict], *, show_answers: bool) -> str:
    q_items = []
    for q_raw in questions:
        try:
            qd = parse_question_data(q_raw.get("question_data"))
        except MalformedQuestion as e:
            log.warning("quiz %s question %s malformed: %s; skipping", quiz.id, q_raw.get("id"), e)
            continue
        q_items.append(
            f'<li class="question-item">\n{question_html(qd, show_answers=show_answers)}\n</li>'
        )

    questions_html = (
        f'<ol class="question-list">\n{"".join(q_items)}\n</ol>'
        if q_items
        else "<p><em>No questions.</em></p>"
    )

    rows = quiz_meta_rows(raw)
    if show_answers:
        rows.extend(quiz_instructor_settings_rows(raw))
    meta_html = meta_box(rows) or '<div class="quiz-meta"><p>Points: ?</p></div>'

    banner = (
        '<div class="admin-banner"><strong>Answer key</strong> &mdash; '
        "instructor view; correct answers and feedback are highlighted below.</div>\n"
        if show_answers
        else ""
    )
    return f"{banner}{quiz.description}\n{meta_html}\n{questions_html}"
