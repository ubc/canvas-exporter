"""Quiz HTML rendering for the WXR ``content:encoded`` body.

WXR posts render as static HTML inside WordPress with no per-attempt
review-gate (unlike Moodle, which can hide correct answers until after the
quiz closes). To avoid leaking the answer key to students, ``quiz_html`` is
called twice per quiz: once with ``show_answers=False`` for the public
student post, once with ``show_answers=True`` for the companion private
answer-key post.
"""

from __future__ import annotations

import logging
from html import escape

from canvas_export.emitters.wxr._meta import quiz_meta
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


def _answer_body(a: Answer, *, show_answers: bool) -> str:
    body = a.html if a.html else escape(a.text)
    if show_answers and a.comments:
        body += f" <em>({escape(a.comments)})</em>"
    return body


def _choice_list(answers: list[Answer], *, show_answers: bool) -> str:
    """Render MCQ/TF/multi-answer choices.

    Answer-key view bolds correct choices with a check mark. Student view
    renders all options plain so the right answer isn't telegraphed.
    """
    parts = []
    for a in answers:
        body = _answer_body(a, show_answers=show_answers)
        if show_answers and a.weight > 0:
            parts.append(f"<li><strong>✓ {body}</strong></li>")
        else:
            parts.append(f"<li>{body}</li>")
    return f'<ol type="A">\n{"".join(parts)}\n</ol>'


def _matching_answer_view(answers: list[Answer]) -> str:
    rows = "".join(
        f"<tr><td>{escape(a.text)}</td><td>&#8594;</td><td>{escape(a.right or '')}</td></tr>"
        for a in answers
    )
    return f"<table>{rows}</table>"


def _matching_student_view(answers: list[Answer]) -> str:
    """Show prompts in order + the right-side pool, sorted, separately.

    Sorting de-correlates the pool from the prompts so original ordering can't
    leak the pairing.
    """
    prompts = "\n".join(f"<li>{escape(a.text)}</li>" for a in answers if a.text)
    choices = sorted({a.right for a in answers if a.right})
    choices_html = "\n".join(f"<li>{escape(c)}</li>" for c in choices)
    return (
        f'<ol class="matching-prompts">\n{prompts}\n</ol>\n'
        f"<p><strong>Choose from:</strong></p>\n"
        f'<ul class="matching-choices">\n{choices_html}\n</ul>'
    )


def _blank_answers(answers: list[Answer], *, show_answers: bool, show_distractors: bool) -> str:
    """Group answers by blank_id.

    Answer-key view lists accepted values (and optionally distractors). Student
    view shows a labelled placeholder (`[blank_id]: ___`) so students see the
    structure without the correct strings.
    """
    blanks: dict[str, list[Answer]] = {}
    for a in answers:
        if a.blank_id:
            blanks.setdefault(a.blank_id, []).append(a)
    if not blanks:
        return ""
    rows = []
    if show_answers:
        for bid, ans in blanks.items():
            correct = [a.text for a in ans if a.weight > 0 and a.text]
            distract = [a.text for a in ans if a.weight == 0 and a.text]
            row = (
                f"<li>[{escape(bid)}] <strong>Correct:</strong> "
                f"{', '.join(escape(t) for t in correct) if correct else '<em>(none marked)</em>'}"
            )
            if show_distractors and distract:
                row += f" <em>(distractors: {', '.join(escape(t) for t in distract)})</em>"
            row += "</li>"
            rows.append(row)
    else:
        for bid in blanks:
            rows.append(f"<li>[{escape(bid)}]: ___</li>")
    return f"<ul>\n{chr(10).join(rows)}\n</ul>"


def _dropdown_student_view(answers: list[Answer]) -> str:
    """For dropdowns the pool IS what students see — list options without
    marking which is correct."""
    blanks: dict[str, list[Answer]] = {}
    for a in answers:
        if a.blank_id:
            blanks.setdefault(a.blank_id, []).append(a)
    if not blanks:
        return ""
    items = "\n".join(
        f"<li>[{escape(bid)}]: {', '.join(escape(a.text) for a in ans if a.text)}</li>"
        for bid, ans in blanks.items()
    )
    return f"<ul>\n{items}\n</ul>"


def _numerical_answers(answers: list[Answer]) -> str:
    rows = []
    for a in answers:
        if a.numerical_answer_type == "range" and a.start is not None and a.end is not None:
            rows.append(f"Range: {a.start}–{a.end}")
        elif a.exact is not None:
            rows.append(f"{a.exact} ± {a.margin}" if a.margin else f"{a.exact}")
    if not rows:
        return ""
    return f"<p><strong>Answer:</strong> {'; '.join(escape(r) for r in rows)}</p>"


def _question_feedback(qd: QuestionData) -> str:
    rows = []
    for label, val in (
        ("If correct", qd.correct_comments),
        ("If incorrect", qd.incorrect_comments),
        ("General", qd.neutral_comments),
    ):
        if val:
            rows.append(f"<li><strong>{label}:</strong> {val}</li>")
    if not rows:
        return ""
    return f'<ul class="question-feedback">\n{chr(10).join(rows)}\n</ul>'


def question_html(index: int, qd: QuestionData, *, show_answers: bool = False) -> str:
    label = escape(_QTYPE_LABELS.get(qd.question_type, qd.question_type))
    parts: list[str] = [f"<p><strong>Q{index}.</strong> <em>[{label}]</em></p>", qd.question_text]

    qtype = qd.question_type
    if qtype in ("multiple_choice_question", "true_false_question", "multiple_answers_question"):
        parts.append(_choice_list(qd.answers, show_answers=show_answers))
    elif qtype == "matching_question":
        if show_answers:
            parts.append(_matching_answer_view(qd.answers))
        else:
            parts.append(_matching_student_view(qd.answers))
    elif qtype == "short_answer_question":
        if show_answers:
            accepted = [a.text for a in qd.answers if a.text]
            if accepted:
                parts.append(
                    f"<p><strong>Accepted answers:</strong> "
                    f"{', '.join(escape(t) for t in accepted)}</p>"
                )
    elif qtype == "fill_in_multiple_blanks_question":
        parts.append(_blank_answers(qd.answers, show_answers=show_answers, show_distractors=False))
    elif qtype == "multiple_dropdowns_question":
        if show_answers:
            parts.append(_blank_answers(qd.answers, show_answers=True, show_distractors=True))
        else:
            parts.append(_dropdown_student_view(qd.answers))
    elif qtype in ("numerical_question", "calculated_question"):
        if show_answers:
            parts.append(_numerical_answers(qd.answers))
        else:
            parts.append("<p><em>Numerical answer expected.</em></p>")
    # essay_question, file_upload_question, text_only_question: no answer key

    if show_answers:
        parts.append(_question_feedback(qd))
    return "".join(p for p in parts if p)


def quiz_html(
    quiz: Quiz, raw: QuizRow, questions: list[dict], *, show_answers: bool = False
) -> str:
    """Render a quiz as a self-contained HTML fragment for WXR content:encoded."""
    meta = quiz_meta(raw)

    q_parts: list[str] = []
    for i, q_raw in enumerate(questions, 1):
        try:
            qd = parse_question_data(q_raw.get("question_data"))
        except MalformedQuestion as exc:
            log.warning(
                "quiz %s question %s malformed: %s; skipping", quiz.id, q_raw.get("id"), exc
            )
            continue
        q_parts.append(question_html(i, qd, show_answers=show_answers))

    body = "<hr/>".join(q_parts) if q_parts else "<p><em>No questions.</em></p>"
    banner = "<p><strong>Answer key — instructor view.</strong></p>\n" if show_answers else ""
    return f"{banner}{quiz.description}\n{meta}\n{body}"
