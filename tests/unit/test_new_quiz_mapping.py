"""NQ interaction_type → Moodle qtype mapping.

Each interaction in the native-support list (choice, true-false, essay,
matching, numeric, rich-fill-blank) gets a small focused test that hands
:func:`render_new_quiz_item` a minimal entry payload and asserts the
resulting Moodle qtype + a couple of fields in the rendered plugin XML.

Unrecognised interactions downgrade to ``description``. ``BankEntry``
items unwrap one level (``item.entry.entry`` is a fully resolved
QuestionItem / StimulusItem on the live Canvas API) and re-render via
the matching Item/Stimulus branch.
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle.files import ImsccFileIndex
from canvas_export.emitters.moodle.qbank.mapping import QuestionRewriteContext
from canvas_export.emitters.moodle.qbank.new_quiz_mapping import (
    nq_item_is_graded,
    render_new_quiz_item,
)
from canvas_export.package.moodle_writer import MoodleBackupWriter


def _ids() -> MoodleIdAllocator:
    return MoodleIdAllocator()


def test_choice_single_answer_maps_to_multichoice_single():
    item = {
        "id": "i1",
        "points_possible": 2.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "choice",
            "stem": "<p>Capital of France?</p>",
            "interaction_data": {
                "choices": [
                    {"id": "C1", "position": 1, "item_body": "<p>Paris</p>"},
                    {"id": "C2", "position": 2, "item_body": "<p>Berlin</p>"},
                    {"id": "C3", "position": 3, "item_body": "<p>Madrid</p>"},
                ]
            },
            "scoring_data": {"value": "C1"},
            "scoring_algorithm": "Equivalence",
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i1", ids=_ids())
    assert result is not None
    qtype, plugin_xml, ctx, _refs = result
    assert qtype == "multichoice"
    assert "<single>1</single>" in plugin_xml
    # The correct choice (C1, Paris) carries fraction 1.0; others 0.0.
    assert plugin_xml.count("<fraction>1.0000000</fraction>") == 1
    assert "Paris" in plugin_xml
    assert ctx["default_mark"] == 2.0


def test_choice_multi_answer_maps_to_multichoice_multi():
    item = {
        "id": "i2",
        "points_possible": 3.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "choice",
            "stem": "<p>Primary colors?</p>",
            "interaction_data": {
                "choices": [
                    {"id": "C1", "item_body": "<p>Red</p>"},
                    {"id": "C2", "item_body": "<p>Green</p>"},
                    {"id": "C3", "item_body": "<p>Blue</p>"},
                    {"id": "C4", "item_body": "<p>Yellow</p>"},
                ]
            },
            "scoring_data": {"value": ["C1", "C3", "C4"]},
            "scoring_algorithm": "PartialScore",
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i2", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "multichoice"
    assert "<single>0</single>" in plugin_xml
    # Three correct → fractions split: 1/3 each, distractor = 0.
    assert plugin_xml.count("<fraction>0.3333333</fraction>") == 3


def test_multi_answer_maps_to_multichoice_multi():
    """``multi-answer`` is structurally identical to a multi-select choice
    item — same choices array, same ``scoring_data.value`` list of correct
    ids — and is always rendered as a multi-select multichoice."""
    item = {
        "id": "i2b",
        "points_possible": 2.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "multi-answer",
            "stem": "<p>Even numbers?</p>",
            "interaction_data": {
                "choices": [
                    {"id": "C1", "item_body": "<p>1</p>"},
                    {"id": "C2", "item_body": "<p>2</p>"},
                    {"id": "C3", "item_body": "<p>3</p>"},
                    {"id": "C4", "item_body": "<p>4</p>"},
                ]
            },
            "scoring_data": {"value": ["C2", "C4"]},
            "scoring_algorithm": "AllOrNothing",
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i2b", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "multichoice"
    assert "<single>0</single>" in plugin_xml
    # Two correct → fractions split: 1/2 each.
    assert plugin_xml.count("<fraction>0.5000000</fraction>") == 2
    assert "2" in plugin_xml and "4" in plugin_xml


def test_true_false_maps_to_truefalse():
    item = {
        "id": "i3",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "true-false",
            "stem": "<p>Water boils at 100C.</p>",
            "interaction_data": {"true_choice": "True", "false_choice": "False"},
            "scoring_data": {"value": True},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i3", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "truefalse"
    # Truefalse template includes both options; the correct one carries weight 1.0.
    assert plugin_xml.count("<fraction>1.0000000</fraction>") == 1


def test_essay_maps_to_essay():
    item = {
        "id": "i4",
        "points_possible": 5.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "essay",
            "stem": "<p>Explain photosynthesis.</p>",
            "interaction_data": {},
            "scoring_data": {},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i4", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "essay"
    assert "<plugin_qtype_essay_question>" in plugin_xml


def test_matching_maps_to_match():
    # Canvas NQ matching shape (see docs/canvas_rest_api/new_quiz_items.md):
    # interaction_data.answers is a list of plain answer strings; scoring_data.value
    # maps question_id directly to the answer text.
    item = {
        "id": "i5",
        "points_possible": 4.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "matching",
            "stem": "<p>Match capitals to countries.</p>",
            "interaction_data": {
                "questions": [
                    {"id": "Q1", "item_body": "<p>France</p>"},
                    {"id": "Q2", "item_body": "<p>Germany</p>"},
                ],
                "answers": ["Paris", "Berlin"],
            },
            "scoring_data": {"value": {"Q1": "Paris", "Q2": "Berlin"}},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i5", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "match"
    assert "Paris" in plugin_xml and "France" in plugin_xml


def test_matching_with_distractors_emits_extra_subquestions():
    """interaction.answers strings not referenced by scoring.value are distractors:
    right-hand-only options that make the dropdown non-trivial. They render
    as match_subquestions with empty <questiontext>."""
    item = {
        "id": "i5d",
        "points_possible": 4.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "matching",
            "stem": "<p>Match capitals to countries.</p>",
            "interaction_data": {
                "questions": [
                    {"id": "Q1", "item_body": "<p>France</p>"},
                    {"id": "Q2", "item_body": "<p>Germany</p>"},
                ],
                "answers": ["Paris", "Berlin", "Madrid", "Rome"],
            },
            "scoring_data": {"value": {"Q1": "Paris", "Q2": "Berlin"}},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i5d", ids=_ids())
    assert result is not None
    _qtype, plugin_xml, _ctx, _refs = result
    # 2 paired + 2 distractor subquestions = 4 <match> rows.
    assert plugin_xml.count("<match ") == 4
    # Distractors carry the answertext but the questiontext is empty.
    assert "<questiontext></questiontext>" in plugin_xml
    assert "Madrid" in plugin_xml and "Rome" in plugin_xml


def test_categorization_maps_to_match():
    """NQ categorization (drag items into category buckets) renders as
    Moodle ``match``: each distractor becomes a subquestion whose right-side
    answer is its category label. The dropdown dedupes by label, so the
    student sees one entry per category."""
    item = {
        "id": "i_cat",
        "points_possible": 2.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "categorization",
            "stem": "<p>Sort each item.</p>",
            "interaction_data": {
                "categories": {
                    "cat-snack": {"id": "cat-snack", "item_body": "Snack"},
                    "cat-med": {"id": "cat-med", "item_body": "Medication"},
                },
                "category_order": ["cat-med", "cat-snack"],
                "distractors": {
                    "d-apple": {"id": "d-apple", "item_body": "Apple"},
                    "d-advil": {"id": "d-advil", "item_body": "Advil"},
                    "d-popcorn": {"id": "d-popcorn", "item_body": "Popcorn"},
                },
            },
            "scoring_data": {
                "score_method": "all_or_nothing",
                "value": [
                    {
                        "id": "cat-snack",
                        "scoring_algorithm": "AllOrNothing",
                        "scoring_data": {"value": ["d-apple", "d-popcorn"]},
                    },
                    {
                        "id": "cat-med",
                        "scoring_algorithm": "AllOrNothing",
                        "scoring_data": {"value": ["d-advil"]},
                    },
                ],
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_cat", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "match"
    # 3 distractors → 3 subquestions, each with a non-empty questiontext.
    assert plugin_xml.count("<match ") == 3
    # Both category labels appear as answertexts.
    assert "Snack" in plugin_xml
    assert "Medication" in plugin_xml
    # Each distractor appears in its subquestion.
    assert "Apple" in plugin_xml
    assert "Advil" in plugin_xml
    assert "Popcorn" in plugin_xml


def test_categorization_with_unscored_distractor_uses_none_target():
    """A distractor not referenced by scoring_data is an intentional "wrong
    answer" decoy per the Canvas API doc. It still appears in the match
    plugin, but its correct right-side answer is the synthetic
    "(none of these)" — which Moodle's deduped dropdown will show as a
    single extra option."""
    item = {
        "id": "i_cat_skip",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "categorization",
            "stem": "<p>Sort each item.</p>",
            "interaction_data": {
                "categories": {"cat-a": {"id": "cat-a", "item_body": "A"}},
                "distractors": {
                    "d-x": {"id": "d-x", "item_body": "X"},
                    "d-decoy": {"id": "d-decoy", "item_body": "Decoy"},
                },
            },
            "scoring_data": {
                "value": [
                    {"id": "cat-a", "scoring_data": {"value": ["d-x"]}},
                ],
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_cat_skip", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "match"
    # Both items appear; the decoy's correct answer is "(none of these)".
    assert "X" in plugin_xml
    assert "Decoy" in plugin_xml
    assert "(none of these)" in plugin_xml
    # Two subquestions total.
    assert plugin_xml.count("<match ") == 2


def test_categorization_without_scoring_downgrades_to_description():
    item = {
        "id": "i_cat_nodata",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "categorization",
            "stem": "<p>Sort.</p>",
            "interaction_data": {
                "categories": {"c1": {"id": "c1", "item_body": "Cat"}},
                "distractors": {"d1": {"id": "d1", "item_body": "Item"}},
            },
            "scoring_data": {"value": []},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_cat_nodata", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, _ctx, _refs = result
    assert qtype == "description"


def test_formula_maps_to_calculated_with_dataset_items():
    """NQ formula items carry pre-materialised generated_solutions; map to
    Moodle qtype_calculated with one dataset_definition per variable and
    one dataset_item per variant."""
    item = {
        "id": "i_form",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "formula",
            "stem": "<p>Compute 2 + [y].</p>",
            "interaction_data": {},
            "scoring_data": {
                "value": {
                    "formula": "2 + y",
                    "numeric": {
                        "type": "marginOfError",
                        "margin": "0.01",
                        "margin_type": "absolute",
                    },
                    "variables": [
                        {"name": "y", "min": "-100", "max": "100", "precision": 0},
                    ],
                    "answer_count": "3",
                    "generated_solutions": [
                        {"inputs": [{"name": "y", "value": "-95"}], "output": "-93"},
                        {"inputs": [{"name": "y", "value": "-25"}], "output": "-23"},
                        {"inputs": [{"name": "y", "value": "86"}], "output": "88"},
                    ],
                },
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_form", ids=_ids())
    assert result is not None
    qtype, plugin_xml, ctx, _refs = result
    assert qtype == "calculated"
    assert "<plugin_qtype_calculated_question>" in plugin_xml
    # Question text: [y] → {y}.
    assert "{y}" in ctx["questiontext"]
    # Formula in answer: 2 + y → 2 + {y}.
    assert "2 + {y}" in plugin_xml
    # One dataset_definition for variable y (substring count picks up the
    # plural wrapper too; check the singular open tag explicitly).
    assert plugin_xml.count("<dataset_definition ") == 1
    assert "<name>y</name>" in plugin_xml
    # Three dataset_items (one per generated_solution).
    assert plugin_xml.count("<dataset_item ") == 3
    # Item values come through.
    assert "<value>-95</value>" in plugin_xml
    assert "<value>86</value>" in plugin_xml


def test_formula_with_percent_margin_uses_relative_tolerance():
    """``margin_type=percent`` maps to Moodle tolerancetype=1 (relative)
    with the margin scaled by 100 (Moodle relative tol is a fraction)."""
    item = {
        "id": "i_form_pct",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "formula",
            "stem": "<p>Compute.</p>",
            "interaction_data": {},
            "scoring_data": {
                "value": {
                    "formula": "x",
                    "numeric": {
                        "type": "marginOfError",
                        "margin": "5",
                        "margin_type": "percent",
                    },
                    "variables": [{"name": "x", "min": "0", "max": "10"}],
                    "generated_solutions": [
                        {"inputs": [{"name": "x", "value": "3"}], "output": "3"},
                    ],
                },
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_form_pct", ids=_ids())
    assert result is not None
    _qtype, plugin_xml, _ctx, _refs = result
    # 5% → 0.05 relative tolerance.
    assert "<tolerance>0.05</tolerance>" in plugin_xml
    assert "<tolerancetype>1</tolerancetype>" in plugin_xml


def test_formula_without_generated_solutions_downgrades():
    item = {
        "id": "i_form_no",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "formula",
            "stem": "<p>x</p>",
            "scoring_data": {
                "value": {
                    "formula": "x",
                    "variables": [{"name": "x"}],
                    "generated_solutions": [],
                },
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_form_no", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, _ctx, _refs = result
    assert qtype == "description"


def test_ordering_maps_to_qtype_ordering_with_position_fractions():
    """NQ ordering renders as Moodle ``qtype_ordering`` (core in 4.5+).
    Each item is one ``<answer>`` whose ``fraction`` encodes the correct
    1-based position; the renderer shuffles for display at attempt time.
    ``gradingtype=-1`` (GRADING_ALL_OR_NOTHING) matches NQ's DeepEquals."""
    item = {
        "id": "i_ord",
        "points_possible": 3.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "ordering",
            "stem": "<p>Order these names.</p>",
            "interaction_data": {
                "choices": {
                    "C1": {"id": "C1", "item_body": "<p>Ava</p>"},
                    "C2": {"id": "C2", "item_body": "<p>Blake</p>"},
                    "C3": {"id": "C3", "item_body": "<p>Skylar</p>"},
                },
            },
            "properties": {"top_label": "youngest", "bottom_label": "oldest"},
            "scoring_data": {"value": ["C3", "C1", "C2"]},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_ord", ids=_ids())
    assert result is not None
    qtype, plugin_xml, ctx, _refs = result
    assert qtype == "ordering"
    assert "<plugin_qtype_ordering_question>" in plugin_xml
    # Three items → three answers.
    assert plugin_xml.count("<answer ") == 3
    # Items appear as the answertexts; positions 1/2/3 encode the order
    # ``[C3, C1, C2]`` from scoring_data.
    assert "<answertext>Skylar</answertext>" in plugin_xml
    assert "<answertext>Ava</answertext>" in plugin_xml
    assert "<answertext>Blake</answertext>" in plugin_xml
    # Fractions encode position; expect 1, 2, 3 (one each).
    assert plugin_xml.count("<fraction>1</fraction>") == 1
    assert plugin_xml.count("<fraction>2</fraction>") == 1
    assert plugin_xml.count("<fraction>3</fraction>") == 1
    # GRADING_ALL_OR_NOTHING pinned in the options block.
    assert "<gradingtype>-1</gradingtype>" in plugin_xml
    # Stem is augmented with the labels (qtype_ordering has no label slot).
    assert "youngest" in ctx["questiontext"]
    assert "oldest" in ctx["questiontext"]


def test_ordering_without_scoring_downgrades_to_description():
    item = {
        "id": "i_ord_no",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "ordering",
            "stem": "<p>Order.</p>",
            "interaction_data": {"choices": {"C1": {"id": "C1", "item_body": "<p>x</p>"}}},
            "scoring_data": {"value": []},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_ord_no", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, _ctx, _refs = result
    assert qtype == "description"


def test_file_upload_maps_to_essay_with_attachments():
    """NQ ``file-upload`` is semantically identical to Classic Canvas
    ``file_upload_question``: open-ended prompt that requires a file
    attachment. Renders as Moodle ``essay`` with the inline editor
    suppressed and ``attachments_required=1``."""
    item = {
        "id": "i_file",
        "points_possible": 0.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "file-upload",
            "item_body": "<p>Attach your AI statement.</p>",
            "interaction_data": {"files_count": "1", "restrict_count": False},
            "properties": {"allowed_types": None, "restrict_types": False},
            "scoring_data": {"value": ""},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_file", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "essay"
    assert "<plugin_qtype_essay_question>" in plugin_xml
    # Inline editor off, file attachments required.
    assert "<responseformat>noinline</responseformat>" in plugin_xml
    assert "<responserequired>0</responserequired>" in plugin_xml
    assert "<attachments>-1</attachments>" in plugin_xml
    assert "<attachmentsrequired>1</attachmentsrequired>" in plugin_xml


def test_vary_points_by_answer_is_single_with_per_option_weights():
    """VaryPointsByAnswer is a single-select where each choice has its
    own point value. The top-points choice gets fraction=1.0, partial
    choices get proportional fractions, zero-points choices get 0."""
    item = {
        "id": "i_vpa",
        "points_possible": 2.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "choice",
            "stem": "<p>Best fit?</p>",
            "interaction_data": {
                "choices": [
                    {"id": "C1", "item_body": "<p>best</p>"},
                    {"id": "C2", "item_body": "<p>partial</p>"},
                    {"id": "C3", "item_body": "<p>wrong</p>"},
                ]
            },
            "properties": {"vary_points_by_answer": True},
            "scoring_algorithm": "VaryPointsByAnswer",
            "scoring_data": {
                "value": "C1",
                "values": [
                    {"value": "C1", "points": 2},
                    {"value": "C2", "points": 1},
                    {"value": "C3", "points": 0},
                ],
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_vpa", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "multichoice"
    # Single-select (radio), not multi.
    assert "<single>1</single>" in plugin_xml
    # Top-points fraction = 1.0, partial = 0.5, zero = 0.0.
    assert "<fraction>1.0000000</fraction>" in plugin_xml
    assert "<fraction>0.5000000</fraction>" in plugin_xml
    assert "<fraction>0.0000000</fraction>" in plugin_xml


def test_all_or_nothing_multi_select_pins_wrong_to_negative_one():
    """NQ AllOrNothing means any wrong selection should zero the score.
    Moodle multichoice can't strictly enforce that, but pinning each
    wrong option's fraction to -1.0 ensures any single wrong selection
    caps the response at 0 (the score floor)."""
    item = {
        "id": "i_aon",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "multi-answer",
            "stem": "<p>Pick all correct.</p>",
            "interaction_data": {
                "choices": [
                    {"id": "C1", "item_body": "<p>a</p>"},
                    {"id": "C2", "item_body": "<p>b</p>"},
                    {"id": "C3", "item_body": "<p>wrong1</p>"},
                    {"id": "C4", "item_body": "<p>wrong2</p>"},
                ]
            },
            "scoring_algorithm": "AllOrNothing",
            "scoring_data": {"value": ["C1", "C2"]},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_aon", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "multichoice"
    assert "<single>0</single>" in plugin_xml
    # Each correct = 0.5 (sum 1.0); each wrong = -1.0 (any wrong tanks the score).
    assert plugin_xml.count("<fraction>0.5000000</fraction>") == 2
    assert plugin_xml.count("<fraction>-1.0000000</fraction>") == 2


def test_partial_score_multi_select_uses_symmetric_penalty():
    """PartialScore (the default for multi-answer) gives wrong fractions
    of -1/M so selecting every wrong choice cancels one full correct
    credit, but a single wrong only chips at the score."""
    item = {
        "id": "i_ps",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "multi-answer",
            "stem": "<p>Pick correct.</p>",
            "interaction_data": {
                "choices": [
                    {"id": "C1", "item_body": "<p>a</p>"},
                    {"id": "C2", "item_body": "<p>b</p>"},
                    {"id": "C3", "item_body": "<p>wrong1</p>"},
                    {"id": "C4", "item_body": "<p>wrong2</p>"},
                ]
            },
            "scoring_algorithm": "PartialScore",
            "scoring_data": {"value": ["C1", "C2"]},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_ps", ids=_ids())
    assert result is not None
    _qtype, plugin_xml, _ctx, _refs = result
    # Each correct = 0.5; each wrong = -0.5 (= -1/M where M=2).
    assert plugin_xml.count("<fraction>0.5000000</fraction>") == 2
    assert plugin_xml.count("<fraction>-0.5000000</fraction>") == 2


def test_choice_with_one_correct_but_partial_algo_is_multi_select():
    """Multi-select with exactly one correct answer was previously
    mis-detected as single-choice because len(scoring.value)==1. Now we
    trust scoring_algorithm: PartialDeep/PartialScore/AllOrNothing are
    multi even when only one option happens to be correct."""
    item = {
        "id": "i_multi_one",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "choice",
            "stem": "<p>Which is correct (check all that apply)?</p>",
            "interaction_data": {
                "choices": [
                    {"id": "C1", "item_body": "<p>Right</p>"},
                    {"id": "C2", "item_body": "<p>Wrong A</p>"},
                    {"id": "C3", "item_body": "<p>Wrong B</p>"},
                ]
            },
            "scoring_data": {"value": ["C1"]},
            "scoring_algorithm": "PartialDeep",
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_multi_one", ids=_ids())
    assert result is not None
    _qtype, plugin_xml, _ctx, _refs = result
    assert "<single>0</single>" in plugin_xml


def _numeric_item(value_rows: list[dict[str, object]]) -> dict[str, object]:
    return {
        "id": "i6",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "numeric",
            "stem": "<p>?</p>",
            "interaction_data": {},
            "scoring_data": {"value": value_rows},
        },
    }


def test_numeric_exact_response():
    """type=exactResponse → tolerance 0, answer text matches value."""
    item = _numeric_item([{"id": "n1", "type": "exactResponse", "value": "4"}])
    result = render_new_quiz_item(item, canvas_key="nq_item:i6", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "numerical"
    assert "<plugin_qtype_numerical_question>" in plugin_xml
    assert ">4<" in plugin_xml or "4.0" in plugin_xml
    # tolerance row exists and is zero (or very near zero)
    assert "<tolerance>0" in plugin_xml


def test_numeric_margin_of_error_absolute():
    """margin_type=absolute is passed through unchanged."""
    item = _numeric_item(
        [
            {
                "id": "n1",
                "type": "marginOfError",
                "value": "200",
                "margin": "3",
                "margin_type": "absolute",
            },
        ]
    )
    result = render_new_quiz_item(item, canvas_key="nq_item:i6abs", ids=_ids())
    assert result is not None
    _qt, plugin_xml, _ctx, _refs = result
    # Tolerance preserved as 3
    assert "<tolerance>3" in plugin_xml


def test_numeric_margin_of_error_percent_converted_to_absolute():
    """margin_type=percent is scaled against the answer (Moodle numerical
    only supports absolute tolerance). 3% of 200 == 6."""
    item = _numeric_item(
        [
            {
                "id": "n1",
                "type": "marginOfError",
                "value": "200",
                "margin": "3",
                "margin_type": "percent",
            },
        ]
    )
    result = render_new_quiz_item(item, canvas_key="nq_item:i6pct", ids=_ids())
    assert result is not None
    _qt, plugin_xml, _ctx, _refs = result
    # 3% of 200 = 6
    assert "<tolerance>6" in plugin_xml


def test_numeric_within_a_range():
    """type=withinARange uses start/end fields directly; rendered as midpoint
    ± half-width."""
    item = _numeric_item(
        [
            {"id": "n1", "type": "withinARange", "start": "190", "end": "210"},
        ]
    )
    result = render_new_quiz_item(item, canvas_key="nq_item:i6rng", ids=_ids())
    assert result is not None
    _qt, plugin_xml, _ctx, _refs = result
    # midpoint = 200, half-width = 10
    assert ">200" in plugin_xml
    assert "<tolerance>10" in plugin_xml


def test_numeric_precise_response_decimals():
    """precision_type=decimals → tolerance = 0.5 × 10^-precision.
    precision=4 → tolerance = 5e-05."""
    item = _numeric_item(
        [
            {
                "id": "n1",
                "type": "preciseResponse",
                "value": "200.0001",
                "precision": "4",
                "precision_type": "decimals",
            },
        ]
    )
    result = render_new_quiz_item(item, canvas_key="nq_item:i6dec", ids=_ids())
    assert result is not None
    _qt, plugin_xml, _ctx, _refs = result
    assert "5e-05" in plugin_xml or "0.00005" in plugin_xml


def test_numeric_precise_response_significant_digits():
    """precision_type=significantDigits → tolerance scales with magnitude.
    value=200, precision=3 → tolerance = 0.5 (±0.5 around 200 keeps 3 sig figs)."""
    item = _numeric_item(
        [
            {
                "id": "n1",
                "type": "preciseResponse",
                "value": "200",
                "precision": "3",
                "precision_type": "significantDigits",
            },
        ]
    )
    result = render_new_quiz_item(item, canvas_key="nq_item:i6sig", ids=_ids())
    assert result is not None
    _qt, plugin_xml, _ctx, _refs = result
    assert "<tolerance>0.5" in plugin_xml


def test_rich_fill_blank_multi_blank_maps_to_multianswer_cloze():
    """Multi-blank rich-fill-blank should build a Moodle multianswer (cloze)
    with one shortanswer child per blank — not a single combined shortanswer."""
    item = {
        "id": "i7m",
        "points_possible": 2.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "rich-fill-blank",
            "stem": (
                "<p>The "
                "<span class='inline_choice' id='b1'></span>"
                " "
                "<span class='inline_choice' id='b2'></span>"
                ".</p>"
            ),
            "interaction_data": {
                "blanks": [
                    {"id": "b1", "answer_type": "openEntry"},
                    {"id": "b2", "answer_type": "openEntry"},
                ]
            },
            "scoring_data": {
                "value": [
                    {"id": "b1", "scoring_data": {"value": ["red", "green"]}},
                    {"id": "b2", "scoring_data": {"value": ["apple"]}},
                ]
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i7m", ids=_ids())
    assert result is not None
    qtype, plugin_xml, ctx, _refs = result
    assert qtype == "multianswer"
    children = ctx["children"]
    assert len(children) == 2
    # Parent stem contains {#1} and {#2} placeholders.
    assert "{#1}" in ctx["questiontext"]
    assert "{#2}" in ctx["questiontext"]
    # Each child's questiontext is a SHORTANSWER cloze block.
    assert all("SHORTANSWER" in c.questiontext for c in children)
    assert "red" in children[0].questiontext
    assert "apple" in children[1].questiontext


def test_rich_fill_blank_dropdown_blank_maps_to_multianswer_multichoice():
    """A single dropdown-type blank should render as multianswer (cloze)
    with a MULTICHOICE child carrying the correct choice as =correct and
    the other choices as distractors."""
    item = {
        "id": "i_rfb_dd",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "rich-fill-blank",
            "stem": ("<p>Roses are <span class='inline_choice' id='b1'></span>.</p>"),
            "interaction_data": {
                "blanks": [
                    {
                        "id": "b1",
                        "answer_type": "dropdown",
                        "choices": [
                            {"id": "ch-red", "position": 1, "item_body": "red"},
                            {"id": "ch-blue", "position": 2, "item_body": "blue"},
                            {"id": "ch-green", "position": 3, "item_body": "green"},
                        ],
                    },
                ],
            },
            "scoring_data": {
                "value": [
                    {"id": "b1", "scoring_data": {"value": "ch-red"}},
                ],
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_rfb_dd", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, ctx, _refs = result
    assert qtype == "multianswer"
    assert "{#1}" in ctx["questiontext"]
    children = ctx["children"]
    assert len(children) == 1
    child = children[0]
    assert child.qtype == "multichoice"
    # Child cloze block has MULTICHOICE with =red as correct, blue/green as distractors.
    assert "MULTICHOICE" in child.questiontext
    assert "=red" in child.questiontext
    assert "blue" in child.questiontext
    assert "green" in child.questiontext


def test_rich_fill_blank_wordbank_blank_maps_to_multianswer_multichoice():
    """A wordbank blank uses the shared word_bank_choices pool. The
    correct word for this blank is the right answer; the rest of the
    pool acts as distractors."""
    item = {
        "id": "i_rfb_wb",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "rich-fill-blank",
            "stem": ("<p>I <span class='inline_choice' id='b1'></span> coffee.</p>"),
            "interaction_data": {
                "blanks": [{"id": "b1", "answer_type": "wordbank"}],
                "word_bank_choices": [
                    {"id": "w-love", "item_body": "love"},
                    {"id": "w-hate", "item_body": "hate"},
                    {"id": "w-like", "item_body": "like"},
                ],
                "reuse_word_bank_choices": True,
            },
            "scoring_data": {
                "value": [
                    {
                        "id": "b1",
                        "scoring_data": {"value": "love", "choice_id": "w-love"},
                    },
                ],
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_rfb_wb", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, ctx, _refs = result
    assert qtype == "multianswer"
    children = ctx["children"]
    assert len(children) == 1
    child = children[0]
    assert child.qtype == "multichoice"
    assert "=love" in child.questiontext
    assert "hate" in child.questiontext
    assert "like" in child.questiontext


def test_rich_fill_blank_mixed_blank_types_render_per_type():
    """Mixed-type blanks: open-entry → SHORTANSWER child, dropdown →
    MULTICHOICE child. Multianswer multiplexes them in stem order."""
    item = {
        "id": "i_rfb_mix",
        "points_possible": 2.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "rich-fill-blank",
            "stem": (
                "<p>The "
                "<span class='inline_choice' id='b1'></span>"
                " are "
                "<span class='inline_choice' id='b2'></span>"
                ".</p>"
            ),
            "interaction_data": {
                "blanks": [
                    {"id": "b1", "answer_type": "openEntry"},
                    {
                        "id": "b2",
                        "answer_type": "dropdown",
                        "choices": [
                            {"id": "r", "position": 1, "item_body": "red"},
                            {"id": "b", "position": 2, "item_body": "blue"},
                        ],
                    },
                ],
            },
            "scoring_data": {
                "value": [
                    {"id": "b1", "scoring_data": {"value": ["roses"]}},
                    {"id": "b2", "scoring_data": {"value": "r"}},
                ],
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i_rfb_mix", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, ctx, _refs = result
    assert qtype == "multianswer"
    children = ctx["children"]
    assert len(children) == 2
    assert children[0].qtype == "shortanswer"
    assert "roses" in children[0].questiontext
    assert children[1].qtype == "multichoice"
    assert "=red" in children[1].questiontext
    assert "blue" in children[1].questiontext


def test_rich_fill_blank_span_id_with_blank_prefix_matches_scoring():
    """Production Canvas emits stem spans as ``id="blank_<uuid>"`` while the
    matching ``interaction_data.blanks`` and ``scoring_data.value`` rows are
    keyed by the bare ``<uuid>`` (no prefix). The cloze builder must strip
    the prefix so the lookup hits — otherwise multi-blank items collapse to
    a single shortanswer accepting any one blank's value as full credit
    (and dropdowns render the UUID choice id as the accepted answer)."""
    uid_a = "5fa590de-cb7d-4571-bd42-2cbbc4386f3c"
    uid_b = "6f39d9d6-a742-4b8c-9120-70ee47d936f7"
    item = {
        "id": "i7p",
        "points_possible": 2.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "rich-fill-blank",
            "stem": (
                f"<p><span id='blank_{uid_a}'></span> is the component of thermal death"
                f"<span id='blank_{uid_b}'></span> curve.</p>"
            ),
            "interaction_data": {
                "blanks": [
                    {"id": uid_a, "answer_type": "openEntry"},
                    {"id": uid_b, "answer_type": "openEntry"},
                ]
            },
            "scoring_data": {
                "value": [
                    {"id": uid_a, "scoring_data": {"value": ["F-value", "F value"]}},
                    {"id": uid_b, "scoring_data": {"value": "time"}},
                ]
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i7p", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, ctx, _refs = result
    assert qtype == "multianswer"
    assert len(ctx["children"]) == 2
    assert "{#1}" in ctx["questiontext"] and "{#2}" in ctx["questiontext"]


def test_rich_fill_blank_dropdown_with_blank_prefix_renders_multichoice():
    """Real-world reproduction of the production dropdown rfb bug: stem span
    uses ``blank_<uuid>`` while the choices/scoring key is the bare uuid.
    Without prefix-stripping, this fell back to a shortanswer accepting the
    UUID choice id as the only valid answer."""
    uid = "058411be-b165-4d86-9c2f-cab045deb551"
    choice_correct = "e323938b-ddd1-4882-a40d-7b0f21e35f6e"
    item = {
        "id": "i7pdd",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "rich-fill-blank",
            "stem": f"<p>Pick <span id='blank_{uid}'></span>.</p>",
            "interaction_data": {
                "blanks": [
                    {
                        "id": uid,
                        "answer_type": "dropdown",
                        "choices": [
                            {"id": choice_correct, "item_body": "<p>Bacteria</p>"},
                            {"id": "c2", "item_body": "<p>Mould</p>"},
                            {"id": "c3", "item_body": "<p>Yeast</p>"},
                        ],
                    }
                ]
            },
            "scoring_data": {
                "value": [
                    {
                        "id": uid,
                        "scoring_data": {"value": choice_correct, "blank_text": "Bacteria"},
                    }
                ]
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i7pdd", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, ctx, _refs = result
    assert qtype == "multianswer"
    assert len(ctx["children"]) == 1
    child = ctx["children"][0]
    assert child.qtype == "multichoice"
    # The correct text "Bacteria" should appear; the raw UUID must not be the answer.
    assert "Bacteria" in child.questiontext
    assert choice_correct not in child.questiontext


def test_rich_fill_blank_with_openentry_maps_to_shortanswer():
    item = {
        "id": "i7",
        "points_possible": 2.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "rich-fill-blank",
            "stem": "<p>The capital of France is <span class='inline_choice' id='b1'></span>.</p>",
            "interaction_data": {"blanks": [{"id": "b1", "answer_type": "openEntry"}]},
            "scoring_data": {
                "value": [{"id": "b1", "scoring_data": {"value": "Paris", "blank_text": "Paris"}}]
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i7", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "shortanswer"
    assert "Paris" in plugin_xml


def test_unknown_interaction_downgrades_to_description():
    item = {
        "id": "i8",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "hot-spot",
            "stem": "<p>Click the heart.</p>",
            "interaction_data": {},
            "scoring_data": {},
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i8", ids=_ids())
    assert result is not None
    qtype, plugin_xml, _ctx, _refs = result
    assert qtype == "description"
    assert "<plugin_qtype_description_question>" in plugin_xml


def test_bank_entry_unwraps_inner_item():
    # Real Canvas shape: BankEntry quiz item carries the resolved
    # BankEntryItem under ``entry``, whose ``entry`` is the actual
    # QuestionItem. We must unwrap and render the inner question, not
    # a placeholder.
    item = {
        "id": "i9",
        "points_possible": 2.0,
        "entry_type": "BankEntry",
        "entry": {
            "id": "be-1",
            "bank_id": "10549",
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "choice",
                "item_body": "<p>Pick one.</p>",
                "interaction_data": {
                    "choices": [
                        {"id": "C1", "position": 1, "item_body": "<p>Alpha</p>"},
                        {"id": "C2", "position": 2, "item_body": "<p>Beta</p>"},
                    ]
                },
                "scoring_data": {"value": "C1"},
                "scoring_algorithm": "Equivalence",
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i9", ids=_ids())
    assert result is not None
    qtype, plugin_xml, ctx, _refs = result
    assert qtype == "multichoice"
    assert "Alpha" in plugin_xml
    assert "Beta" in plugin_xml
    assert "Randomized question from bank" not in ctx["questiontext"]
    # Outer slot weight propagates — that's what the quiz's max grade
    # uses for this slot, not the inner item's own points.
    assert ctx["default_mark"] == 2.0


def test_bank_entry_unwraps_inner_stimulus():
    item = {
        "id": "i9b",
        "points_possible": 0.0,
        "entry_type": "BankEntry",
        "entry": {
            "id": "be-2",
            "bank_id": "10549",
            "entry_type": "Stimulus",
            "entry": {
                "title": "Case Study A",
                "instructions": "<p>Read carefully.</p>",
                "body": "<p>Patient presents with...</p>",
            },
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i9b", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, ctx, _refs = result
    assert qtype == "description"
    assert ctx["default_mark"] == 0.0
    assert "Case Study A" in ctx["questiontext"]
    assert "Patient presents" in ctx["questiontext"]


def test_bank_entry_without_inner_entry_falls_back():
    # Documented "sample N from bank" shape: properties.sample_num set,
    # ``entry`` describes the bank itself (BankItem) with no embedded
    # question. We don't render this natively in v1 — assert the
    # placeholder description fires and uses the bank title from the
    # entry payload (no "unknown bank" since the title is right there).
    item = {
        "id": "i9c",
        "points_possible": 1.0,
        "entry_type": "BankEntry",
        "properties": {"sample_num": 5},
        "entry": {
            "id": "10549",
            "title": "Anatomy Basics",
            "archived": False,
            "entry_count": 20,
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i9c", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, ctx, _refs = result
    assert qtype == "description"
    assert "Anatomy Basics" in ctx["questiontext"]
    assert "unknown bank" not in ctx["questiontext"]


def test_bank_entry_random_pull_emits_qtype_random_with_bank_metadata():
    """Random BankEntry pulls (no inline inner entry, but a known bank id)
    render as qtype=random. The bank title flows into ctx['name'] for the
    question record name; the bank_id flows into ctx.extras so the
    activity emitter can build the question_set_reference."""
    item = {
        "id": "i9d",
        "points_possible": 1.0,
        "entry_type": "BankEntry",
        "entry": {"bank_id": "bank-42"},
    }
    result = render_new_quiz_item(
        item,
        canvas_key="nq_item:i9d",
        ids=_ids(),
        item_bank_titles={"bank-42": "Pharmacology"},
    )
    assert result is not None
    qtype, plugin_xml, ctx, _refs = result
    assert qtype == "random"
    # Moodle's own backups emit nothing for qtype=random — backup_qtype_random_plugin
    # doesn't exist, so backup_structure_step skips it (file_exists() gate at
    # backup/util/plan/backup_structure_step.class.php:163). We match that.
    assert plugin_xml.strip() == ""
    assert ctx["name"] == "Random (Pharmacology)"
    assert ctx["extras"]["random_bank_id"] == "bank-42"


def test_bank_entry_random_pull_without_bank_id_falls_back_to_description():
    item = {
        "id": "i9_orphan",
        "points_possible": 1.0,
        "entry_type": "BankEntry",
        "entry": {"id": "be-no-bank"},
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i9_orphan", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, ctx, _refs = result
    assert qtype == "description"
    assert "unknown bank" in ctx["questiontext"]


def test_stimulus_entry_renders_as_description():
    item = {
        "id": "i10",
        "points_possible": 0.0,
        "entry_type": "Stimulus",
        "entry": {"stem": "<p>Read this passage carefully.</p>"},
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i10", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, ctx, _refs = result
    assert qtype == "description"
    assert "passage" in ctx["questiontext"]
    # Stimuli are informational, not graded — they must not lift the quiz's
    # displayed max grade.
    assert ctx["default_mark"] == 0.0


def test_stimulus_combines_title_instructions_body():
    # Real-world Canvas StimulusItem shape (per
    # docs/canvas_rest_api/new_quiz_items.md): three independent rich-text
    # fields. All three must survive into the rendered description.
    item = {
        "id": "i11",
        "points_possible": 0.0,
        "entry_type": "Stimulus",
        "entry": {
            "title": "Case 1",
            "instructions": "<p>Questions 1-4 are based on this case.</p>",
            "body": "<p>Linda, a 62 year old female, presents to your primary care clinic.</p>",
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i11", ids=_ids())
    assert result is not None
    qtype, _plugin_xml, ctx, _refs = result
    assert qtype == "description"
    text = ctx["questiontext"]
    assert "Case 1" in text
    assert "Questions 1-4 are based on this case." in text
    assert "Linda, a 62 year old female" in text


def test_stimulus_with_plain_text_instructions_gets_wrapped():
    # Canvas may return plain strings (no HTML tags) — wrap them in <p> so
    # Moodle's HTML renderer doesn't collapse them into one run.
    item = {
        "id": "i12",
        "points_possible": 0.0,
        "entry_type": "Stimulus",
        "entry": {
            "instructions": "Read the case below.",
            "body": "Plain prose with no markup.",
        },
    }
    result = render_new_quiz_item(item, canvas_key="nq_item:i12", ids=_ids())
    assert result is not None
    _qtype, _plugin_xml, ctx, _refs = result
    assert "<p>Read the case below.</p>" in ctx["questiontext"]
    assert "<p>Plain prose with no markup.</p>" in ctx["questiontext"]


def test_nq_item_with_instfs_img_rewrites_via_data_old_link(
    tmp_path: Path, fixture_bundle: CourseBundle
):
    # End-to-end-ish: an NQ item whose stem carries the real Canvas shape
    # (inst-fs `src` + `data-old-link` with a known Canvas file id) flows
    # through render_new_quiz_item with a real QuestionRewriteContext and
    # ends up with @@PLUGINFILE@@ + a FileRef for the matched attachment.
    png_body = b"\x89PNG\r\n\x1a\nfake\n"
    png_sha1 = hashlib.sha1(png_body).hexdigest()

    imscc = tmp_path / "course.imscc"
    with zipfile.ZipFile(imscc, "w") as zf:
        # fixture_bundle's attachment id 12345 is "Syllabus.pdf" in folder
        # "Week 1"; point the data-old-link at it and stage the matching
        # web_resources entry. (Content-type is irrelevant for the rewrite —
        # only the rel-path lookup matters.)
        zf.writestr("web_resources/Week 1/Syllabus.pdf", png_body)

    item = {
        "id": "i_img",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "essay",
            "stem": (
                "<p>See image:</p>"
                '<img src="https://inst-fs-yul-prod.inscloudgate.net/files/'
                'uuid/Screenshot.png?token=opaque" '
                'data-old-link="/courses/101/files/12345/preview?verifier=v">'
            ),
            "interaction_data": {},
            "scoring_data": {},
        },
    }

    target = tmp_path / "out.mbz"
    with (
        ImsccFileIndex(imscc) as idx,
        MoodleBackupWriter(target) as writer,
    ):
        ctx_rewrite = QuestionRewriteContext(
            writer=writer,
            bundle=fixture_bundle,
            index=idx,
            ids=MoodleIdAllocator(),
            contextid=777,
            log_label="tests",
        )
        result = render_new_quiz_item(
            item,
            canvas_key="nq_item:i_img",
            ids=_ids(),
            rewrite_ctx=ctx_rewrite,
        )

    assert result is not None
    _qtype, _plugin_xml, render_ctx, refs = result
    assert "@@PLUGINFILE@@/Week%201/Syllabus.pdf" in render_ctx["questiontext"]
    assert "inst-fs-yul-prod" not in render_ctx["questiontext"]
    assert "data-old-link" not in render_ctx["questiontext"]
    assert len(refs) == 1
    assert refs[0].contenthash == png_sha1
    assert refs[0].component == "question"
    assert refs[0].filearea == "questiontext"


# ---------------------------------------------------------------------------
# nq_item_is_graded — classifier used by the activity emitter to decide
# whether a slot contributes to the quiz's sum_grades. A `description`-rendered
# slot can never be answered, so counting it would make the quiz unwinnable.
# ---------------------------------------------------------------------------


def test_nq_item_is_graded_true_for_native_interactions():
    for interaction in (
        "choice",
        "multi-answer",
        "true-false",
        "essay",
        "matching",
        "numeric",
        "file-upload",
    ):
        item = {
            "entry_type": "Item",
            "entry": {"interaction_type_slug": interaction},
        }
        assert nq_item_is_graded(item) is True, interaction


def test_nq_item_is_graded_false_for_stimulus():
    item = {"entry_type": "Stimulus", "entry": {"body": "<p>passage</p>"}}
    assert nq_item_is_graded(item) is False


def test_nq_item_is_graded_false_for_unknown_interaction():
    for interaction in ("hot-spot",):
        item = {
            "entry_type": "Item",
            "entry": {"interaction_type_slug": interaction},
        }
        assert nq_item_is_graded(item) is False, interaction


def test_nq_item_is_graded_true_for_formula_with_solutions():
    item = {
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "formula",
            "scoring_data": {
                "value": {
                    "formula": "x",
                    "variables": [{"name": "x"}],
                    "generated_solutions": [
                        {"inputs": [{"name": "x", "value": "1"}], "output": "1"},
                    ],
                },
            },
        },
    }
    assert nq_item_is_graded(item) is True


def test_nq_item_is_graded_false_for_formula_without_solutions():
    item = {
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "formula",
            "scoring_data": {"value": {"formula": "x", "variables": [], "generated_solutions": []}},
        },
    }
    assert nq_item_is_graded(item) is False


def test_nq_item_is_graded_true_for_ordering_with_scoring():
    item = {
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "ordering",
            "interaction_data": {
                "choices": {"C1": {"id": "C1", "item_body": "<p>x</p>"}},
            },
            "scoring_data": {"value": ["C1"]},
        },
    }
    assert nq_item_is_graded(item) is True


def test_nq_item_is_graded_false_for_ordering_without_scoring():
    item = {
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "ordering",
            "interaction_data": {"choices": {}},
            "scoring_data": {"value": []},
        },
    }
    assert nq_item_is_graded(item) is False


def test_nq_item_is_graded_true_for_categorization_with_scoring():
    item = {
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "categorization",
            "interaction_data": {
                "categories": {"c1": {"id": "c1", "item_body": "Snack"}},
                "distractors": {"d1": {"id": "d1", "item_body": "Apple"}},
            },
            "scoring_data": {
                "value": [
                    {"id": "c1", "scoring_data": {"value": ["d1"]}},
                ],
            },
        },
    }
    assert nq_item_is_graded(item) is True


def test_nq_item_is_graded_false_for_categorization_without_scoring():
    item = {
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "categorization",
            "interaction_data": {
                "categories": {"c1": {"id": "c1", "item_body": "Snack"}},
                "distractors": {"d1": {"id": "d1", "item_body": "Apple"}},
            },
            "scoring_data": {"value": []},
        },
    }
    assert nq_item_is_graded(item) is False


def test_nq_item_is_graded_true_for_bank_entry_random_pull_with_bank_id():
    # Random-pull BankEntry with a known bank → qtype=random with a
    # question_set_reference at attempt time. Counts toward sum_grades.
    item = {
        "entry_type": "BankEntry",
        "entry": {"bank_id": "10549", "id": "be-rnd"},
    }
    assert nq_item_is_graded(item) is True


def test_nq_item_is_graded_false_for_bank_entry_random_pull_without_bank_id():
    # No bank_id → falls back to description placeholder, not answerable.
    item = {
        "entry_type": "BankEntry",
        "entry": {"id": "be-orphan"},
    }
    assert nq_item_is_graded(item) is False


def test_nq_item_is_graded_true_for_bank_entry_unwrapping_to_choice():
    item = {
        "entry_type": "BankEntry",
        "entry": {
            "id": "be-x",
            "bank_id": "10549",
            "entry_type": "Item",
            "entry": {"interaction_type_slug": "choice"},
        },
    }
    assert nq_item_is_graded(item) is True


def test_nq_item_is_graded_false_for_bank_entry_unwrapping_to_stimulus():
    item = {
        "entry_type": "BankEntry",
        "entry": {
            "id": "be-s",
            "bank_id": "10549",
            "entry_type": "Stimulus",
            "entry": {"body": "<p>passage</p>"},
        },
    }
    assert nq_item_is_graded(item) is False


def test_nq_item_is_graded_true_for_rich_fill_blank_with_open_entry():
    item = {
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "rich-fill-blank",
            "stem": "<p>The capital of France is <span id='b1'></span>.</p>",
            "scoring_data": {"value": [{"id": "b1", "scoring_data": {"value": ["Paris"]}}]},
        },
    }
    assert nq_item_is_graded(item) is True


def test_nq_item_is_graded_false_for_rich_fill_blank_without_scoring():
    # Dropdown-only fill-blank — no open-entry values → renders as description.
    item = {
        "entry_type": "Item",
        "entry": {
            "interaction_type_slug": "rich-fill-blank",
            "stem": "<p>Pick <span id='b1'></span>.</p>",
            "scoring_data": {"value": []},
        },
    }
    assert nq_item_is_graded(item) is False
