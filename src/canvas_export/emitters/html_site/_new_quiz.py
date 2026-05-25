"""Instructor-facing rendering of New Quizzes content.

New Quizzes are a separate Canvas product from Classic Quizzes — their
question content lives in Canvas's ``/api/quiz/v1/`` API rather than CD2.
The Moodle emitter renders them as ``mod_quiz`` activities (see
``emitters/moodle/qbank/new_quiz_mapping.py``); this module is the HTML
analogue. Pages are admin-only because the student-facing course content
is the LTI launch (rendered as an external-tool link in the index).

The dispatch parallels the Moodle path's interaction types:

- ``choice`` / ``multi-answer``  → choice list with correct answers marked
- ``true-false``                  → 2-option choice list
- ``essay``                       → stem only; "essay response" placeholder
- ``matching``                    → two-column matching table
- ``numeric``                     → numerical answer + tolerance
- ``rich-fill-blank``             → stem with blank markers + accepted values

Unsupported interactions (``hot-spot``, ``ordering``, ``categorization``,
``formula``, ``file-upload``, dropdown-only fill-blank) render the stem
with an italic note. ``Stimulus`` entries concatenate title/instructions/body.
``BankEntry`` random pulls render as a placeholder linking to the bank page.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from html import escape
from typing import Any

log = logging.getLogger(__name__)


_INTERACTION_LABELS: dict[str, str] = {
    "choice": "Multiple Choice",
    "multi-answer": "Multiple Answers",
    "true-false": "True / False",
    "essay": "Essay",
    "matching": "Matching",
    "numeric": "Numerical",
    "rich-fill-blank": "Fill in the Blank",
    "hot-spot": "Hot Spot",
    "ordering": "Ordering",
    "categorization": "Categorization",
    "formula": "Formula",
    "file-upload": "File Upload",
    "stimulus": "Stimulus",
}

_UNSUPPORTED_INTERACTIONS: set[str] = {
    "hot-spot",
    "ordering",
    "categorization",
    "formula",
    "file-upload",
}


def _as_dict(value: Any) -> Mapping[str, Any]:
    """Coerce ``value`` to a Mapping. Real NQ payloads occasionally substitute
    a string (raw HTML) for what the docs describe as a dict — return ``{}``
    in those cases so downstream ``.get()`` chains don't crash.
    """
    return value if isinstance(value, Mapping) else {}


def _is_single_choice(entry: Mapping[str, Any]) -> bool:
    """Mirror Moodle's NQ dispatch heuristic for single vs multi choice."""
    algo = str(entry.get("scoring_algorithm") or "").strip().lower()
    if algo:
        return algo in {"equivalence", "matchonecorrectanswer", "exactmatch"}
    scoring = _as_dict(entry.get("scoring_data"))
    value = scoring.get("value")
    if isinstance(value, list):
        return len(value) <= 1
    return True


def _correct_ids(entry: Mapping[str, Any]) -> set[str]:
    raw = _as_dict(entry.get("scoring_data")).get("value")
    if isinstance(raw, list):
        return {str(v) for v in raw}
    if raw is not None:
        return {str(raw)}
    return set()


def _qtype_pill(interaction: str, points: float | None) -> str:
    label = escape(_INTERACTION_LABELS.get(interaction, interaction))
    pill = f'<span class="question-type">{label}</span>'
    if points:
        pill += (
            f'<span class="question-points">{points:g} pt{"" if points == 1 else "s"}</span>'
        )
    return pill


def _feedback_block(entry: Mapping[str, Any]) -> str:
    fb = _as_dict(entry.get("feedback"))
    rows: list[str] = []
    if fb.get("correct"):
        rows.append(f"<strong>If correct:</strong> {fb.get('correct')}")
    if fb.get("incorrect"):
        rows.append(f"<strong>If incorrect:</strong> {fb.get('incorrect')}")
    if fb.get("neutral"):
        rows.append(f"<strong>General:</strong> {fb.get('neutral')}")
    return (
        f'<div class="question-feedback">{"<br/>".join(rows)}</div>' if rows else ""
    )


def _render_choice(entry: Mapping[str, Any]) -> str:
    interaction_data = _as_dict(entry.get("interaction_data"))
    choices = interaction_data.get("choices") or []
    if not isinstance(choices, list):
        choices = []
    correct = _correct_ids(entry)
    answer_feedback = _as_dict(entry.get("answer_feedback"))
    li_items: list[str] = []
    for i, ch in enumerate(choices):
        if not isinstance(ch, Mapping):
            continue
        cid = str(ch.get("id") or i)
        body = str(ch.get("item_body") or ch.get("body") or ch.get("text") or "")
        cls = ' class="answer-correct"' if cid in correct else ""
        inner = body
        if answer_feedback.get(cid):
            inner += (
                f'<div class="answer-feedback">{escape(str(answer_feedback[cid]))}</div>'
            )
        li_items.append(f"<li{cls}>{inner}</li>")
    if not li_items:
        return "<p><em>No choices defined.</em></p>"
    return f'<ol type="A" class="answer-list">\n{"".join(li_items)}\n</ol>'


def _render_true_false(entry: Mapping[str, Any]) -> str:
    correct = _as_dict(entry.get("scoring_data")).get("value")
    correct_is_true = str(correct).lower() in {"true", "1", "yes"}
    rows = [
        ("True", correct_is_true),
        ("False", not correct_is_true),
    ]
    li = "\n".join(
        f'<li{" class=\"answer-correct\"" if is_correct else ""}>{label}</li>'
        for label, is_correct in rows
    )
    return f'<ol class="answer-list">\n{li}\n</ol>'


def _render_matching(entry: Mapping[str, Any]) -> str:
    interaction_data = _as_dict(entry.get("interaction_data"))
    questions = interaction_data.get("questions") or []
    if not isinstance(questions, list):
        questions = []
    answers_list = interaction_data.get("answers") or []
    if not isinstance(answers_list, list):
        answers_list = []
    answers_by_id: dict[str, Mapping[str, Any]] = {
        str(a.get("id")): a for a in answers_list if isinstance(a, Mapping)
    }
    scoring_value = _as_dict(entry.get("scoring_data")).get("value") or {}
    if not isinstance(scoring_value, Mapping):
        scoring_value = {}
    referenced: set[str] = set()
    rows: list[str] = []
    for q in questions:
        if not isinstance(q, Mapping):
            continue
        qid = str(q.get("id") or "")
        q_text = str(q.get("item_body") or q.get("body") or q.get("text") or "")
        ans_id = str(scoring_value.get(qid) or "") if scoring_value else ""
        if ans_id:
            referenced.add(ans_id)
        a_row = answers_by_id.get(ans_id, {})
        a_text = str(a_row.get("item_body") or a_row.get("body") or a_row.get("text") or "")
        rows.append(
            f"<tr><td>{q_text}</td><td>&#8594;</td><td>{a_text}</td></tr>"
        )
    distractor_rows: list[str] = []
    for a_id, a_row in answers_by_id.items():
        if a_id in referenced:
            continue
        a_text = str(a_row.get("item_body") or a_row.get("body") or a_row.get("text") or "")
        if a_text.strip():
            distractor_rows.append(
                f'<tr><td><em>(distractor)</em></td><td>&mdash;</td><td>{a_text}</td></tr>'
            )
    body = "\n".join(rows + distractor_rows)
    return f'<table class="matching-table">\n{body}\n</table>'


def _render_numeric(entry: Mapping[str, Any]) -> str:
    scoring_value = _as_dict(entry.get("scoring_data")).get("value")
    if not isinstance(scoring_value, list):
        scoring_value = [_as_dict(entry.get("scoring_data"))]
    parts: list[str] = []
    for row in scoring_value:
        if not isinstance(row, Mapping):
            continue
        value = row.get("value")
        margin = row.get("margin")
        start = row.get("start")
        end = row.get("end")
        if value is not None:
            if margin:
                parts.append(f"<p><em>Answer: {value} ± {margin}</em></p>")
            else:
                parts.append(f"<p><em>Answer: {value}</em></p>")
        elif start is not None and end is not None:
            parts.append(f"<p><em>Range: {start}–{end}</em></p>")
    return "\n".join(parts) or "<p><em>Numerical answer expected.</em></p>"


def _render_rich_fill_blank(entry: Mapping[str, Any]) -> str:
    """Show accepted values per blank for an NQ rich-fill-blank item.

    The actual NQ shape (mirrors ``new_quiz_mapping._build_rich_fill_blank_cloze``):

        scoring_data: {
          value: [
            {id: "<blank_id>", scoring_data: {value: ["accepted1", ...]}},
            ...
          ]
        }

    Blanks without open-entry accepted values (dropdown-only) are skipped.
    Returns empty string when no scorable blanks are present.
    """
    scoring_data = entry.get("scoring_data") or {}
    if not isinstance(scoring_data, Mapping):
        return ""
    scoring_value = scoring_data.get("value")
    if not isinstance(scoring_value, list):
        return ""
    rows: list[str] = []
    for row in scoring_value:
        if not isinstance(row, Mapping):
            continue
        bid = str(row.get("id") or row.get("blank_id") or "")
        inner = row.get("scoring_data")
        inner_dict = inner if isinstance(inner, Mapping) else row
        val = inner_dict.get("value")
        accepted: list[str] = []
        if isinstance(val, list):
            accepted = [str(v) for v in val if v not in (None, "")]
        elif val not in (None, ""):
            accepted = [str(val)]
        if not accepted:
            continue
        rows.append(f"<li>[{escape(bid)}]: {escape(', '.join(accepted))}</li>")
    if not rows:
        return ""
    return (
        '<div class="short-answer-list"><strong>Accepted values:</strong></div>\n'
        f"<ul>\n{chr(10).join(rows)}\n</ul>"
    )


def _rewrite_stem_blanks(stem: str) -> str:
    """Replace empty ``<span>`` blank markers with ``[id]`` so blanks render.

    Matches the same span pattern Moodle's NQ mapper looks at. Non-greedy
    over attributes; case-insensitive id attribute.
    """
    import re

    def _sub(match: re.Match[str]) -> str:
        bid = match.group(1)
        return f"<u>[{bid}]</u>"

    return re.sub(
        r"""<span\b[^>]*?\bid\s*=\s*['"]([^'"]+)['"][^>]*>\s*</span>""",
        _sub,
        stem,
        flags=re.IGNORECASE,
    )


def _safe_render_item(
    item: Mapping[str, Any],
    item_bank_titles: Mapping[str, str] | None,
    bank_slug_by_id: Mapping[str, str] | None,
) -> str:
    """Call ``_render_item``; on failure log + emit an inline error placeholder.

    Real NQ payloads vary; an unexpected shape on one item shouldn't kill the
    whole quiz page. Mirrors the per-question MalformedQuestion handling in
    ``_quiz.py`` and ``_bank.py``.
    """
    try:
        return _render_item(item, item_bank_titles, bank_slug_by_id)
    except Exception as exc:  # noqa: BLE001 — best-effort instructor view
        log.warning(
            "nq item %s failed to render: %s; emitting placeholder",
            item.get("id"),
            exc,
        )
        iid = escape(str(item.get("id") or "?"))
        return (
            '<li class="question-item">\n'
            '<span class="question-type">Error</span>\n'
            f'<p class="nq-item-unsupported">Item <code>{iid}</code> could not be rendered '
            f"({escape(type(exc).__name__)}). See <code>--audit-log</code> for details.</p>\n"
            "</li>"
        )


def _render_item(
    item: Mapping[str, Any],
    item_bank_titles: Mapping[str, str] | None,
    bank_slug_by_id: Mapping[str, str] | None,
) -> str:
    """Return one ``<li class="question-item">…</li>`` HTML block."""
    entry_type = item.get("entry_type") or "Item"
    points = item.get("points_possible")
    try:
        points_f = float(points) if points is not None else None
    except (TypeError, ValueError):
        points_f = None
    entry = item.get("entry") or {}

    if entry_type == "Stimulus":
        title = str(entry.get("title") or "") if isinstance(entry, dict) else ""
        instructions = str(entry.get("instructions") or "") if isinstance(entry, dict) else ""
        body = str(entry.get("body") or entry.get("stem") or "") if isinstance(entry, dict) else ""
        parts: list[str] = [_qtype_pill("stimulus", None)]
        if title:
            parts.append(f"<h4>{escape(title)}</h4>")
        if instructions:
            parts.append(
                instructions if "<" in instructions else f"<p>{escape(instructions)}</p>"
            )
        if body:
            parts.append(body if "<" in body else f"<p>{escape(body)}</p>")
        return f'<li class="question-item">\n{chr(10).join(parts)}\n</li>'

    if entry_type == "BankEntry":
        inner = entry if isinstance(entry, dict) else {}
        bank_id = str(inner.get("bank_id") or "")
        bank_title = (
            (item_bank_titles or {}).get(bank_id)
            or (str(inner.get("title")) if inner.get("title") else None)
            or (f"Bank {bank_id}" if bank_id else "unknown bank")
        )
        slug = (bank_slug_by_id or {}).get(bank_id)
        link = (
            f'<a href="../new-quiz-banks/{escape(slug)}.html">{escape(bank_title)}</a>'
            if slug
            else f"<em>{escape(bank_title)}</em>"
        )
        return (
            '<li class="question-item">\n'
            f'{_qtype_pill("BankEntry", points_f)}\n'
            f"<p><strong>Randomized question</strong> &mdash; pulled at attempt "
            f"time from bank {link}.</p>\n"
            "</li>"
        )

    if not isinstance(entry, dict):
        return (
            '<li class="question-item">\n'
            '<span class="question-type">Unknown</span>\n'
            "<p><em>Item has no entry payload.</em></p>\n"
            "</li>"
        )

    interaction = str(entry.get("interaction_type_slug") or "").lower()
    stem = str(entry.get("stem") or entry.get("item_body") or "")
    if interaction == "rich-fill-blank":
        stem = _rewrite_stem_blanks(stem)

    parts = [_qtype_pill(interaction or "unknown", points_f), stem]
    if interaction in {"choice", "multi-answer"}:
        parts.append(_render_choice(entry))
    elif interaction == "true-false":
        parts.append(_render_true_false(entry))
    elif interaction == "essay":
        parts.append("<p><em>Essay response expected.</em></p>")
    elif interaction == "matching":
        parts.append(_render_matching(entry))
    elif interaction == "numeric":
        parts.append(_render_numeric(entry))
    elif interaction == "rich-fill-blank":
        parts.append(_render_rich_fill_blank(entry))
    elif interaction in _UNSUPPORTED_INTERACTIONS:
        parts.append(
            f'<p class="nq-item-unsupported">(Interaction type '
            f"<code>{escape(interaction)}</code> isn't rendered in HTML; "
            "see the Moodle export or Canvas for full content.)</p>"
        )
    else:
        parts.append(
            f'<p class="nq-item-unsupported">(Unrecognised interaction '
            f"<code>{escape(interaction or 'unknown')}</code>; raw item kept in source.)</p>"
        )

    feedback = _feedback_block(entry)
    if feedback:
        parts.append(feedback)
    return f'<li class="question-item">\n{chr(10).join(parts)}\n</li>'


def render_new_quiz(
    title: str,
    nq: Mapping[str, Any],
    items: Sequence[Mapping[str, Any]],
    *,
    item_bank_titles: Mapping[str, str] | None = None,
    bank_slug_by_id: Mapping[str, str] | None = None,
) -> str:
    """Return the body HTML for one New Quiz instructor page."""
    sorted_items = sorted(items, key=lambda it: (int(it.get("position") or 0), str(it.get("id") or "")))
    li_blocks = [_safe_render_item(it, item_bank_titles, bank_slug_by_id) for it in sorted_items]
    questions_html = (
        f'<ol class="question-list">\n{chr(10).join(li_blocks)}\n</ol>'
        if li_blocks
        else "<p><em>No items in this quiz.</em></p>"
    )
    instructions = nq.get("instructions") or ""
    pts = nq.get("points_possible")
    meta_rows: list[str] = []
    if pts is not None:
        meta_rows.append(f"<strong>Points:</strong> {float(pts):g}")
    tl = nq.get("time_limit")
    if tl:
        meta_rows.append(f"<strong>Time limit:</strong> {tl} min")
    aa = nq.get("allowed_attempts")
    if aa is not None:
        attempts_label = "Unlimited" if int(aa) == -1 else str(aa)
        meta_rows.append(f"<strong>Allowed attempts:</strong> {attempts_label}")
    meta_html = (
        f'<div class="quiz-meta"><p>{" &middot; ".join(meta_rows)}</p></div>'
        if meta_rows
        else ""
    )
    banner = (
        '<div class="admin-banner"><strong>New Quiz answer key</strong> &mdash; '
        "instructor view; New Quizzes are an LTI tool, so this content is "
        "not part of the student-facing static site.</div>\n"
    )
    return f"{banner}{instructions}\n{meta_html}\n{questions_html}"


def render_new_quiz_item_bank(
    title: str,
    items: Sequence[Mapping[str, Any]],
) -> str:
    """Return the body HTML for one New Quiz item-bank page."""
    sorted_items = sorted(items, key=lambda it: (int(it.get("position") or 0), str(it.get("id") or "")))
    li_blocks = [_render_item(it, item_bank_titles=None, bank_slug_by_id=None) for it in sorted_items]
    questions_html = (
        f'<ol class="question-list">\n{chr(10).join(li_blocks)}\n</ol>'
        if li_blocks
        else "<p><em>No items in this bank.</em></p>"
    )
    count = len(li_blocks)
    count_line = f"<p><em>{count} item{'s' if count != 1 else ''}.</em></p>"
    banner = (
        '<div class="admin-banner"><strong>New Quiz item bank</strong> &mdash; '
        "instructor view; quizzes pull random questions from this bank via "
        "<em>BankEntry</em> items.</div>\n"
    )
    return f"{banner}{count_line}\n{questions_html}"
