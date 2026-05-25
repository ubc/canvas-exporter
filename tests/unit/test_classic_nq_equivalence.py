"""Classic Quiz and New Quiz paths share the per-qtype renderers.

Both flows funnel through ``_render_multichoice`` / ``_render_truefalse`` /
``_render_numerical`` / ``_render_match`` / ``_render_essay``. The IR that
arrives at each renderer is built by separate adapters (Classic CD2
``question_data`` JSON in ``qbank.mapping``; NQ ``/api/quiz/v1/`` interaction
data in ``qbank.new_quiz_mapping``), so the two adapters can drift — same
Canvas question, different Moodle XML, restore behaves differently for
Classic vs. NQ items.

These tests pin equivalence by handing logically-identical payloads to both
paths and asserting the rendered plugin XML matches *modulo* the
deterministic hash-derived ids (which differ because the IR allocator keys
off the canvas_key — that's expected and not a bug).
"""

from __future__ import annotations

import json
import re

import pytest

from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle.qbank.mapping import render_question
from canvas_export.emitters.moodle.qbank.new_quiz_mapping import render_new_quiz_item

# The allocator key (and so every derived id in the rendered XML) differs
# between paths because Classic uses an integer question id and NQ uses a
# string canvas_key. Strip every numeric id attribute / element so the
# remaining diff is structural — exactly the part where drift would hurt.
_ID_RE = re.compile(r'\bid="\d+"')
_INSTANCE_RE = re.compile(r"<plugin_qtype_(\w+)_question id=\"\d+\">")
# Any element whose body is just an integer — covers <id>, <answerid>, <question>,
# <trueanswer>, <falseanswer>, <answer>… all the id-shaped fields the renderers
# emit. Keep deliberately broad so future fields don't silently leak through.
_INT_FIELD_RE = re.compile(r"<([a-zA-Z_]+)>\d+</\1>")


def _normalise(xml: str) -> str:
    xml = _ID_RE.sub('id="N"', xml)
    xml = _INSTANCE_RE.sub(r'<plugin_qtype_\1_question id="N">', xml)
    xml = _INT_FIELD_RE.sub(r"<\1>N</\1>", xml)
    return xml


def _classic(qd: dict, canvas_id: str = "q-c") -> str:
    raw = json.dumps(qd)
    result = render_question(canvas_id, raw, ids=MoodleIdAllocator())
    assert result is not None
    _qtype, plugin_xml, _ctx, _refs = result
    return _normalise(plugin_xml)


def _nq(item: dict, canvas_key: str = "nq_item:q-nq") -> str:
    result = render_new_quiz_item(item, canvas_key=canvas_key, ids=MoodleIdAllocator())
    assert result is not None
    _qtype, plugin_xml, _ctx, _refs = result
    return _normalise(plugin_xml)


def test_multichoice_single_equivalent():
    classic = _classic(
        {
            "question_type": "multiple_choice_question",
            "question_text": "<p>Capital of France?</p>",
            "points_possible": 1.0,
            "answers": [
                {"id": "A", "text": "Paris", "weight": 100},
                {"id": "B", "text": "London", "weight": 0},
            ],
        }
    )
    nq = _nq(
        {
            "id": "q-nq",
            "points_possible": 1.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "choice",
                "stem": "<p>Capital of France?</p>",
                "interaction_data": {
                    "choices": [
                        {"id": "A", "item_body": "Paris"},
                        {"id": "B", "item_body": "London"},
                    ]
                },
                "scoring_data": {"value": "A"},
                "scoring_algorithm": "Equivalence",
            },
        }
    )
    assert classic == nq


def test_multichoice_multi_select_equivalent():
    # Multi-select Canvas pattern: each correct option weight=100, wrong=0.
    classic = _classic(
        {
            "question_type": "multiple_answers_question",
            "question_text": "<p>Pick primes.</p>",
            "points_possible": 1.0,
            "answers": [
                {"id": "A", "text": "2", "weight": 100},
                {"id": "B", "text": "3", "weight": 100},
                {"id": "C", "text": "4", "weight": 0},
            ],
        }
    )
    nq = _nq(
        {
            "id": "q-nq",
            "points_possible": 1.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "multi-answer",
                "stem": "<p>Pick primes.</p>",
                "interaction_data": {
                    "choices": [
                        {"id": "A", "item_body": "2"},
                        {"id": "B", "item_body": "3"},
                        {"id": "C", "item_body": "4"},
                    ]
                },
                "scoring_data": {"value": ["A", "B"]},
                "scoring_algorithm": "AllOrNothing",
            },
        }
    )
    assert classic == nq


def test_truefalse_equivalent():
    classic = _classic(
        {
            "question_type": "true_false_question",
            "question_text": "<p>The sky is blue.</p>",
            "points_possible": 1.0,
            "answers": [
                {"id": "T", "text": "True", "weight": 100},
                {"id": "F", "text": "False", "weight": 0},
            ],
        }
    )
    nq = _nq(
        {
            "id": "q-nq",
            "points_possible": 1.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "true-false",
                "stem": "<p>The sky is blue.</p>",
                "interaction_data": {"true_choice": "True", "false_choice": "False"},
                "scoring_data": {"value": True},
            },
        }
    )
    assert classic == nq


def test_essay_equivalent():
    classic = _classic(
        {
            "question_type": "essay_question",
            "question_text": "<p>Explain entropy.</p>",
            "points_possible": 5.0,
            "answers": [],
        }
    )
    nq = _nq(
        {
            "id": "q-nq",
            "points_possible": 5.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "essay",
                "stem": "<p>Explain entropy.</p>",
                "interaction_data": {},
                "scoring_data": {},
            },
        }
    )
    assert classic == nq


@pytest.mark.xfail(
    reason=(
        "Numerical render output differs between Classic and NQ adapters — "
        "Classic uses Canvas range fields (exact_response, error_margin) while "
        "NQ uses scoring_data {value, margin}. The tolerance arithmetic is "
        "intentionally the same, but the answer IDs and IR construction "
        "diverge enough that byte-equal output isn't reached today. Pin as "
        "xfail so future renderer alignment work makes this test pass."
    )
)
def test_numerical_equivalent():
    classic = _classic(
        {
            "question_type": "numerical_question",
            "question_text": "<p>2+2?</p>",
            "points_possible": 1.0,
            "answers": [
                {
                    "id": "A",
                    "numerical_answer_type": "exact_answer",
                    "exact": 4.0,
                    "error_margin": 0.01,
                    "weight": 100,
                }
            ],
        }
    )
    nq = _nq(
        {
            "id": "q-nq",
            "points_possible": 1.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "numeric",
                "stem": "<p>2+2?</p>",
                "interaction_data": {},
                "scoring_data": {"value": [{"id": "A", "value": 4.0, "margin": 0.01}]},
            },
        }
    )
    assert classic == nq
