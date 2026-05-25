"""Parser for the `quiz_questions.question_data` blob from CD2.

CD2 stores `question_data` as a JSON string (sometimes a Glue STRUCT projected
as a dict). This module produces a normalised :class:`QuestionData` whose
shape stays stable across Canvas versions so the QTI emitter doesn't have to
care about the source representation.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Literal, get_args

# Some `question_text` blobs in CD2 contain Canvas's quiz-grading-view markup
# bleeding into the question prompt: a `<div class="answers">` containing a
# `<div class="answers_wrapper">` containing one or more empty
# `<div id="answer_NNN" class="answer ... correct_answer ..." title="...">`
# leaves. The leaves carry the correct-answer hint in their `title` and
# class. Strip the whole block at parse time so HTML/WXR/Moodle emitters
# never see it. The pattern is non-recursive (the inner answer divs are
# leaves), so a non-greedy regex matching the three closing divs (leaf +
# wrapper + outer) is sufficient.
_CANVAS_GRADING_VIEW_RE = re.compile(
    r'<div\s+class="answers">\s*<div\s+class="answers_wrapper">'
    r".*?</div>\s*</div>\s*</div>",
    flags=re.DOTALL | re.IGNORECASE,
)


def _scrub_question_text(text: str) -> str:
    return _CANVAS_GRADING_VIEW_RE.sub("", text)


class MalformedQuestion(Exception):
    """`question_data` was None, unparseable, or missing required keys."""


# The Canvas question types we know how to render. Renderers are still
# responsible for handling unsupported strings (we emit "unknown" when CD2
# returns a missing question_type), so this is the *recognised* set, not an
# exhaustive constraint on QuestionData.question_type.
QuestionType = Literal[
    "multiple_choice_question",
    "true_false_question",
    "multiple_answers_question",
    "short_answer_question",
    "fill_in_multiple_blanks_question",
    "multiple_dropdowns_question",
    "matching_question",
    "numerical_question",
    "calculated_question",
    "essay_question",
    "file_upload_question",
    "text_only_question",
]

SUPPORTED_TYPES: frozenset[str] = frozenset(get_args(QuestionType))


@dataclass
class Answer:
    id: str
    text: str
    html: str | None = None
    weight: float = 0.0
    comments: str | None = None
    blank_id: str | None = None
    match_id: str | None = None
    right: str | None = None
    numerical_answer_type: str | None = None
    exact: float | None = None
    margin: float | None = None
    start: float | None = None
    end: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class QuestionData:
    question_type: str
    question_text: str
    points_possible: float
    answers: list[Answer]
    correct_comments: str | None = None
    incorrect_comments: str | None = None
    neutral_comments: str | None = None
    extras: dict[str, Any] = field(default_factory=dict)


def _coerce_dict(value: Any) -> dict[str, Any]:
    if value is None:
        raise MalformedQuestion("question_data is None")
    if isinstance(value, dict):
        return value
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8", errors="replace")
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (ValueError, TypeError) as exc:
            raise MalformedQuestion(f"question_data not valid JSON: {exc}") from exc
        if not isinstance(parsed, dict):
            raise MalformedQuestion(f"question_data parsed to {type(parsed).__name__}, want dict")
        return parsed
    raise MalformedQuestion(f"question_data unexpected type: {type(value).__name__}")


def _unwrap_doubly_encoded(value: Any) -> Any:
    # Why: some CD2 datasets return question_data with every value JSON-encoded
    # a second time. After one json.loads, scalar strings still have literal `"`
    # chars wrapping them AND nested collections like `answers` arrive as
    # JSON-encoded strings (e.g. '[{"id":100,...}]') instead of lists. Walk the
    # structure and decode each layer. Only call this when double-encoding has
    # been confirmed at the top level (via question_type's shape) so we don't
    # mis-decode well-formed string values that happen to be valid JSON.
    if isinstance(value, dict):
        return {k: _unwrap_doubly_encoded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_unwrap_doubly_encoded(v) for v in value]
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except ValueError, TypeError:
            return value
        # Recurse only into collections; returning the decoded primitive as-is
        # avoids turning "3" into int 3 by re-decoding and losing type info.
        if isinstance(decoded, (dict, list)):
            return _unwrap_doubly_encoded(decoded)
        return decoded
    return value


def _f(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except TypeError, ValueError:
        return default


def _s(value: Any) -> str | None:
    """Coerce a CD2 string-ish field to ``str | None``.

    Why: Canvas occasionally stores HTML-bearing fields (``comments``, ``html``,
    ``*_comments``) as JSON numbers when the body is e.g. ``"5"``. The dataclass
    declares ``str | None`` and downstream rewriters call ``.strip()``. Matches
    the prior ``or None`` semantics: any falsy value (including 0, False) maps
    to None.
    """
    if not value:
        return None
    return value if isinstance(value, str) else str(value)


def _prefer_html(d: dict[str, Any], base: str) -> str | None:
    """Prefer Canvas's ``{base}_html`` variant when present.

    Canvas Classic Quiz feedback ships in pairs: ``correct_comments`` (plain)
    and ``correct_comments_html`` (rich), same for ``incorrect_comments`` /
    ``neutral_comments`` at the question level and ``comments`` at the answer
    level. The HTML version preserves embedded images and formatting that the
    plain version strips. Read the rich one when it has content; fall back
    to the plain field otherwise.
    """
    html_val = _s(d.get(f"{base}_html"))
    if html_val:
        return html_val
    return _s(d.get(base))


def _answer_from(raw: dict[str, Any]) -> Answer:
    known = {
        "id",
        "text",
        "html",
        "weight",
        "comments",
        "comments_html",
        "blank_id",
        "match_id",
        "right",
        "numerical_answer_type",
        "exact",
        "margin",
        "start",
        "end",
    }
    return Answer(
        id=str(raw.get("id") or raw.get("answer_id") or ""),
        text=str(raw.get("text") or raw.get("answer_text") or ""),
        html=_s(raw.get("html")),
        weight=_f(raw.get("weight"), 0.0),
        comments=_prefer_html(raw, "comments"),
        blank_id=str(raw["blank_id"]) if raw.get("blank_id") is not None else None,
        match_id=str(raw.get("match_id")) if raw.get("match_id") is not None else None,
        # Canvas matching questions occasionally store numeric right-hand
        # answers as JSON numbers (e.g. year-matching questions). Coerce to
        # str so downstream code can sort / escape / template uniformly.
        right=str(raw["right"]) if raw.get("right") is not None else None,
        numerical_answer_type=raw.get("numerical_answer_type"),
        exact=_f(raw.get("exact"), 0.0) if raw.get("exact") is not None else None,
        margin=_f(raw.get("margin"), 0.0) if raw.get("margin") is not None else None,
        start=_f(raw.get("start"), 0.0) if raw.get("start") is not None else None,
        end=_f(raw.get("end"), 0.0) if raw.get("end") is not None else None,
        extra={k: v for k, v in raw.items() if k not in known},
    )


def parse_question_data(value: Any) -> QuestionData:
    """Normalize a CD2 `question_data` cell into a :class:`QuestionData`.

    Handles both string-JSON and dict shapes; raises
    :class:`MalformedQuestion` if the input is None or unparseable.
    """
    d = _coerce_dict(value)
    qtype_raw = d.get("question_type")
    if (
        isinstance(qtype_raw, str)
        and len(qtype_raw) >= 2
        and qtype_raw[0] == '"'
        and qtype_raw[-1] == '"'
    ):
        d = _unwrap_doubly_encoded(d)
    qtype = d.get("question_type") or "unknown"
    answers_raw = d.get("answers") or []
    if isinstance(answers_raw, dict):
        answers_raw = list(answers_raw.values())
    if not isinstance(answers_raw, list):
        answers_raw = []
    answers = [_answer_from(a) for a in answers_raw if isinstance(a, dict)]  # ty: ignore[invalid-argument-type]

    handled = {
        "question_type",
        "question_text",
        "points_possible",
        "answers",
        "correct_comments",
        "correct_comments_html",
        "incorrect_comments",
        "incorrect_comments_html",
        "neutral_comments",
        "neutral_comments_html",
    }
    extras = {k: v for k, v in d.items() if k not in handled}

    return QuestionData(
        question_type=qtype,
        question_text=_scrub_question_text(_s(d.get("question_text")) or ""),
        points_possible=_f(d.get("points_possible"), 0.0),
        answers=answers,
        correct_comments=_prefer_html(d, "correct_comments"),
        incorrect_comments=_prefer_html(d, "incorrect_comments"),
        neutral_comments=_prefer_html(d, "neutral_comments"),
        extras=extras,
    )
