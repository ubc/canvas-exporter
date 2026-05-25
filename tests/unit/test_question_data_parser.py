from __future__ import annotations

import json

import pytest

from canvas_export.model.question_data import MalformedQuestion, parse_question_data


def test_string_json():
    raw = json.dumps(
        {
            "question_type": "multiple_choice_question",
            "question_text": "<p>Hi</p>",
            "points_possible": 1.5,
            "answers": [
                {"id": 1, "text": "a", "weight": 100},
                {"id": 2, "text": "b", "weight": 0},
            ],
        }
    )
    qd = parse_question_data(raw)
    assert qd.question_type == "multiple_choice_question"
    assert qd.points_possible == 1.5
    assert len(qd.answers) == 2
    assert qd.answers[0].weight == 100


def test_dict_input():
    qd = parse_question_data(
        {
            "question_type": "essay_question",
            "question_text": "Write something",
            "points_possible": 10,
            "answers": [],
        }
    )
    assert qd.question_type == "essay_question"
    assert qd.answers == []


def test_none_raises():
    with pytest.raises(MalformedQuestion):
        parse_question_data(None)


def test_invalid_json_raises():
    with pytest.raises(MalformedQuestion):
        parse_question_data("not json {{}")


def test_missing_answers_field_yields_empty_list():
    raw = json.dumps({"question_type": "essay_question", "question_text": "x"})
    qd = parse_question_data(raw)
    assert qd.answers == []


def test_unknown_type_passes_through():
    qd = parse_question_data({"question_type": "frobulator_question", "answers": []})
    assert qd.question_type == "frobulator_question"


def test_extras_carry_through():
    raw = json.dumps(
        {
            "question_type": "calculated_question",
            "question_text": "x",
            "answers": [],
            "formulas": [{"formula": "a+b"}],
            "variables": [{"name": "a"}],
        }
    )
    qd = parse_question_data(raw)
    assert "formulas" in qd.extras
    assert "variables" in qd.extras


def test_doubly_encoded_question_type_is_unwrapped():
    qd = parse_question_data(
        {
            "question_type": '"multiple_choice_question"',
            "question_text": '"<p>Pick one</p>"',
            "points_possible": 1.0,
            "answers": [],
        }
    )
    assert qd.question_type == "multiple_choice_question"
    assert qd.question_text == "<p>Pick one</p>"


def test_doubly_encoded_answers_are_unwrapped():
    qd = parse_question_data(
        {
            "question_type": '"multiple_choice_question"',
            "question_text": '"Q"',
            "points_possible": 1.0,
            "answers": [
                {"id": 100, "text": '"wrong"', "html": '"<em>wrong</em>"', "weight": 0},
                {"id": 200, "text": '"right"', "weight": 100},
            ],
        }
    )
    assert qd.answers[0].text == "wrong"
    assert qd.answers[0].html == "<em>wrong</em>"
    assert qd.answers[0].weight == 0
    assert qd.answers[1].text == "right"
    assert qd.answers[1].weight == 100


def test_doubly_encoded_answers_arrive_as_json_string():
    # Real CD2 shape: after one outer json.loads, `answers` is still a string
    # containing the JSON-encoded list (not a list yet).
    qd = parse_question_data(
        {
            "question_type": '"multiple_choice_question"',
            "question_text": '"<p>Pick</p>"',
            "points_possible": 1.0,
            "answers": '[{"id": 100, "text": "\\"wrong\\"", "weight": 0}, '
            '{"id": 200, "text": "\\"right\\"", "weight": 100}]',
        }
    )
    assert qd.question_type == "multiple_choice_question"
    assert qd.question_text == "<p>Pick</p>"
    assert len(qd.answers) == 2
    assert qd.answers[0].id == "100"
    assert qd.answers[0].text == "wrong"
    assert qd.answers[0].weight == 0
    assert qd.answers[1].id == "200"
    assert qd.answers[1].text == "right"
    assert qd.answers[1].weight == 100


def test_well_formed_input_unchanged_by_unwrapper():
    qd = parse_question_data(
        {
            "question_type": "multiple_choice_question",
            "question_text": "<p>Pick one</p>",
            "points_possible": 1.0,
            "answers": [
                {"id": 1, "text": "3", "weight": 0},
                {"id": 2, "text": "4", "weight": 100},
            ],
        }
    )
    assert qd.question_type == "multiple_choice_question"
    assert qd.question_text == "<p>Pick one</p>"
    # "3" must stay a string and not be coerced to int 3
    assert qd.answers[0].text == "3"
    assert qd.answers[1].text == "4"


def test_matching_question_right_coerced_to_str():
    # Canvas matching questions sometimes store numeric right-hand answers as
    # JSON numbers (year-matching, count-matching, etc.). Downstream code sorts
    # and html-escapes a.right, neither of which tolerates mixed str/float.
    qd = parse_question_data(
        {
            "question_type": "matching_question",
            "question_text": "<p>Match the years</p>",
            "points_possible": 1.0,
            "answers": [
                {"id": 1, "text": "First moon landing", "right": 1969},
                {"id": 2, "text": "Berlin Wall fell", "right": 1989},
                {"id": 3, "text": "Some text answer", "right": "a string"},
            ],
        }
    )
    assert [a.right for a in qd.answers] == ["1969", "1989", "a string"]
    # Sortable without TypeError.
    assert sorted({a.right for a in qd.answers if a.right}) == ["1969", "1989", "a string"]


def test_numeric_html_bearing_fields_coerced_to_str():
    # Canvas occasionally stores answer feedback / html as a JSON number (e.g.
    # the answer comment is just "5"). Downstream rewriters call .strip() on
    # these, so they must arrive as str | None.
    qd = parse_question_data(
        {
            "question_type": "multiple_choice_question",
            "question_text": 42,
            "points_possible": 1.0,
            "answers": [
                {"id": 1, "text": "a", "html": 7, "comments": 5, "weight": 100},
                {"id": 2, "text": "b", "html": "", "comments": 0, "weight": 0},
            ],
            "correct_comments": 1,
            "incorrect_comments": 0,
            "neutral_comments": None,
        }
    )
    assert qd.question_text == "42"
    assert qd.answers[0].html == "7"
    assert qd.answers[0].comments == "5"
    # Falsy values (empty string, 0) collapse to None — matches prior behaviour.
    assert qd.answers[1].html is None
    assert qd.answers[1].comments is None
    assert qd.correct_comments == "1"
    assert qd.incorrect_comments is None
    assert qd.neutral_comments is None


def test_prefers_html_variants_for_feedback_fields():
    """Canvas Classic Quiz feedback ships as pairs: `correct_comments` (plain)
    and `correct_comments_html` (rich, preserving images / formatting).
    Same for incorrect/neutral at question level and `comments` at answer
    level. When the `_html` variant has content it wins; otherwise the plain
    field is the fallback."""
    from canvas_export.model.question_data import parse_question_data

    qd = parse_question_data(
        {
            "question_type": "multiple_choice_question",
            "question_text": "<p>Q</p>",
            "points_possible": 1.0,
            "answers": [
                {
                    "id": 1,
                    "text": "A",
                    "weight": 100,
                    "comments": "good",
                    "comments_html": "<p>good <img src='x'></p>",
                },
                {
                    "id": 2,
                    "text": "B",
                    "weight": 0,
                    "comments": "bad",
                    # No `_html` here — plain wins.
                },
                {
                    "id": 3,
                    "text": "C",
                    "weight": 0,
                    "comments": "",
                    "comments_html": "<em>nope</em>",  # plain empty, html wins
                },
            ],
            "correct_comments": "yay",
            "correct_comments_html": "<strong>yay</strong>",
            "incorrect_comments": "boo",
            # no incorrect_comments_html — plain wins
            "neutral_comments": "",
            "neutral_comments_html": "<p>meh</p>",  # plain empty, html wins
        }
    )
    assert qd.answers[0].comments == "<p>good <img src='x'></p>"
    assert qd.answers[1].comments == "bad"
    assert qd.answers[2].comments == "<em>nope</em>"
    assert qd.correct_comments == "<strong>yay</strong>"
    assert qd.incorrect_comments == "boo"
    assert qd.neutral_comments == "<p>meh</p>"
    # The `_html` keys must not leak into extras (Moodle emitters iterate
    # extras for unknown fields; surfacing comments_html twice would double
    # up on downstream serialisations).
    assert "correct_comments_html" not in qd.extras
    assert "incorrect_comments_html" not in qd.extras
    assert "neutral_comments_html" not in qd.extras
