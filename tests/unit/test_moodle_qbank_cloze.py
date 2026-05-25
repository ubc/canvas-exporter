"""Unit tests for the cloze (multianswer) builder.

Pure-function tests on ``build_cloze`` — covers placeholder substitution,
point distribution, fallback paths, and child-question construction. The
end-to-end XML wiring is exercised in ``test_moodle_emitters.py``.
"""

from __future__ import annotations

import re

from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle.qbank.cloze import build_cloze
from canvas_export.model.question_data import Answer, QuestionData


def _qd(qtype, text, answers, points=2.0):
    return QuestionData(
        question_type=qtype,
        question_text=text,
        points_possible=points,
        answers=answers,
    )


def _ids():
    return MoodleIdAllocator()


def test_fill_in_blanks_substitutes_inline_shortanswer():
    qd = _qd(
        "fill_in_multiple_blanks_question",
        "Capital of France is [cap].",
        [
            Answer(id="1", text="Paris", weight=100.0, blank_id="cap"),
            Answer(id="2", text="paris", weight=100.0, blank_id="cap"),
        ],
    )
    result = build_cloze(qd, parent_canvas_qid=42, ids=_ids())
    assert result is not None
    # Parent carries a {#N} placeholder, not the raw cloze block.
    assert result.placeholder_text == "Capital of France is {#1}."
    assert len(result.children) == 1
    child = result.children[0]
    assert child.qtype == "shortanswer"
    # The cloze block lives on the child.
    assert ":SHORTANSWER:" in child.questiontext
    assert "=Paris" in child.questiontext
    assert "=paris" in child.questiontext


def test_dropdowns_use_multichoice_with_correct_and_distractors():
    qd = _qd(
        "multiple_dropdowns_question",
        "Pick the colour of the sky: [sky].",
        [
            Answer(id="1", text="Blue", weight=100.0, blank_id="sky"),
            Answer(id="2", text="Green", weight=0.0, blank_id="sky"),
            Answer(id="3", text="Red", weight=0.0, blank_id="sky"),
        ],
    )
    result = build_cloze(qd, parent_canvas_qid=42, ids=_ids())
    assert result is not None
    assert result.placeholder_text == "Pick the colour of the sky: {#1}."
    assert len(result.children) == 1
    child = result.children[0]
    assert child.qtype == "multichoice"
    assert ":MULTICHOICE:" in child.questiontext
    assert "=Blue" in child.questiontext
    # Distractors appear without the `=` prefix.
    assert "~Green" in child.questiontext or "Green~" in child.questiontext


def test_children_carry_unit_weight():
    # Every child question's <defaultmark> is 1.0, regardless of the parent's
    # points_possible. Moodle's compute_final_grade uses these as subquestion
    # weights; the parent <defaultmark> and quiz slot <maxmark> carry the
    # actual point value (see module docstring).
    qd = _qd(
        "fill_in_multiple_blanks_question",
        "[a] and [b] and [c].",
        [
            Answer(id="1", text="x", weight=100.0, blank_id="a"),
            Answer(id="2", text="y", weight=100.0, blank_id="b"),
            Answer(id="3", text="z", weight=100.0, blank_id="c"),
        ],
        points=3.0,
    )
    result = build_cloze(qd, parent_canvas_qid=42, ids=_ids())
    assert result is not None
    assert [c.default_mark for c in result.children] == [1.0, 1.0, 1.0]


def test_returns_none_when_no_blank_placeholders_in_text():
    qd = _qd(
        "fill_in_multiple_blanks_question",
        "There's no blank token in this prompt.",
        [Answer(id="1", text="x", weight=100.0, blank_id="missing")],
    )
    assert build_cloze(qd, parent_canvas_qid=42, ids=_ids()) is None


def test_returns_none_when_no_answers_carry_blank_id():
    qd = _qd(
        "fill_in_multiple_blanks_question",
        "[a]",
        [Answer(id="1", text="x", weight=100.0)],
    )
    assert build_cloze(qd, parent_canvas_qid=42, ids=_ids()) is None


def test_blank_id_with_regex_metachars_substitutes_correctly():
    # Canvas blank_ids are usually alphanumeric but the field is a free string
    # — guard against accidental regex injection in the [token] scan.
    qd = _qd(
        "fill_in_multiple_blanks_question",
        "Special blank: [a.b+c].",
        [Answer(id="1", text="ok", weight=100.0, blank_id="a.b+c")],
    )
    result = build_cloze(qd, parent_canvas_qid=42, ids=_ids())
    assert result is not None
    assert result.placeholder_text == "Special blank: {#1}."
    assert ":SHORTANSWER:=ok" in result.children[0].questiontext


def test_accepted_answer_with_cloze_meta_chars_is_escaped():
    qd = _qd(
        "fill_in_multiple_blanks_question",
        "Type: [x].",
        [Answer(id="1", text="a~b=c", weight=100.0, blank_id="x")],
    )
    result = build_cloze(qd, parent_canvas_qid=42, ids=_ids())
    assert result is not None
    # The literal ~ and = inside the answer must be backslash-escaped on the
    # child's cloze block so they aren't parsed as cloze separators.
    assert r"a\~b\=c" in result.children[0].questiontext


# Moodle's CLOZE parser regex (ANSWER_START_REGEX in question/type/multianswer/
# questiontype.php) is ``\{([0-9]*):(TYPE):`` — only non-negative integer
# weights are accepted. Decimals (``0.1``) and negatives (``-0.4``) leave the
# block as literal text, which collapses the entire multianswer rendering.
_BLOCK_WEIGHT_RE = re.compile(r"\{([^:]*):(?:SHORTANSWER|MULTICHOICE):")


def test_fractional_points_produce_integer_weights():
    # Real-world failing case from screenshots: a 10-dropdown question worth
    # 0.5 points produced ``{0.1:MULTICHOICE:...}`` × 9 plus ``{-0.4:...}`` —
    # all unparseable by Moodle's regex. Weights live on each child's cloze
    # block; the parent's placeholder text has no weights at all.
    answers = []
    for i, bid in enumerate("abcdefghij"):
        answers.append(Answer(id=str(i * 2 + 1), text="x", weight=100.0, blank_id=bid))
        answers.append(Answer(id=str(i * 2 + 2), text="y", weight=0.0, blank_id=bid))
    qd = _qd(
        "multiple_dropdowns_question",
        " ".join(f"[{b}]" for b in "abcdefghij"),
        answers,
        points=0.5,
    )
    result = build_cloze(qd, parent_canvas_qid=42, ids=_ids())
    assert result is not None
    assert len(result.children) == 10
    for child in result.children:
        weights = _BLOCK_WEIGHT_RE.findall(child.questiontext)
        assert weights == ["1"]
        # Explicit checks for the two failure modes the regex would silently drop.
        assert re.search(r"\{-", child.questiontext) is None
        assert re.search(r"\{\d+\.\d", child.questiontext) is None


def test_non_divisible_total_uses_unit_weights():
    # Old code rounded 1.0/3 → 0.3 each + 0.4 last; fractional weights also
    # fail Moodle's integer-only regex even when no negative appears.
    qd = _qd(
        "fill_in_multiple_blanks_question",
        "[a] and [b] and [c].",
        [
            Answer(id="1", text="x", weight=100.0, blank_id="a"),
            Answer(id="2", text="y", weight=100.0, blank_id="b"),
            Answer(id="3", text="z", weight=100.0, blank_id="c"),
        ],
        points=1.0,
    )
    result = build_cloze(qd, parent_canvas_qid=42, ids=_ids())
    assert result is not None
    assert [_BLOCK_WEIGHT_RE.findall(c.questiontext) for c in result.children] == [
        ["1"],
        ["1"],
        ["1"],
    ]


def test_child_default_mark_is_one_regardless_of_total():
    # Children's <defaultmark> is load-bearing — Moodle's compute_final_grade
    # reads it as the weight in fractionsum/fractionmax. Must equal the cloze
    # block's "1" so the normalized fraction is in [0,1].
    qd = _qd(
        "fill_in_multiple_blanks_question",
        "[a] [b]",
        [
            Answer(id="1", text="x", weight=100.0, blank_id="a"),
            Answer(id="2", text="y", weight=100.0, blank_id="b"),
        ],
        points=2.0,
    )
    result = build_cloze(qd, parent_canvas_qid=42, ids=_ids())
    assert result is not None
    assert [c.default_mark for c in result.children] == [1.0, 1.0]
