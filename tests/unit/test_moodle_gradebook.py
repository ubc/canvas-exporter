"""Pure-function tests for the gradebook/scales mapping logic.

The XML-shape assertions live in test_moodle_emitters.py — these tests
exercise compute_assign_grade_field and build_gradebook_context in
isolation so failures point at the mapping rather than template plumbing.
"""

from __future__ import annotations

import dataclasses

import pytest

from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import build_plan
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.moodle.gradebook import (
    build_gradebook_context,
    compute_assign_grade_field,
)


def _ctx(bundle):
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas(str(bundle.course["id"]), ids)
    plan = build_plan(bundle, refs, ids)
    return build_gradebook_context(bundle, plan, refs, ids)


def test_compute_grade_for_points_rounds_to_int():
    assert (
        compute_assign_grade_field(
            grading_type="points",
            points_possible=7.5,
            pass_fail_scale_id=None,
        )
        == 8
    )
    assert (
        compute_assign_grade_field(
            grading_type="points",
            points_possible=10,
            pass_fail_scale_id=None,
        )
        == 10
    )


def test_compute_grade_defaults_to_points_when_grading_type_missing():
    # Empty / None grading_type → points behavior.
    assert (
        compute_assign_grade_field(
            grading_type="",
            points_possible=4,
            pass_fail_scale_id=None,
        )
        == 4
    )
    assert (
        compute_assign_grade_field(
            grading_type=None,
            points_possible=3.2,
            pass_fail_scale_id=None,
        )
        == 3
    )


def test_compute_grade_for_pass_fail_returns_negative_scale_id():
    assert (
        compute_assign_grade_field(
            grading_type="pass_fail",
            points_possible=0,
            pass_fail_scale_id=42,
        )
        == -42
    )


def test_compute_grade_for_pass_fail_without_scale_id_raises():
    with pytest.raises(ValueError):
        compute_assign_grade_field(
            grading_type="pass_fail",
            points_possible=0,
            pass_fail_scale_id=None,
        )


def test_compute_grade_for_not_graded_returns_zero():
    assert (
        compute_assign_grade_field(
            grading_type="not_graded",
            points_possible=10,
            pass_fail_scale_id=None,
        )
        == 0
    )


def test_compute_grade_for_other_numeric_types_falls_back_to_points():
    # percent / letter_grade / gpa_scale all coerce to numeric for now.
    for gt in ("percent", "letter_grade", "gpa_scale"):
        assert (
            compute_assign_grade_field(
                grading_type=gt,
                points_possible=15.4,
                pass_fail_scale_id=None,
            )
            == 15
        )


def test_build_gradebook_context_no_pass_fail_no_scale(fixture_bundle):
    ctx = _ctx(fixture_bundle)
    assert ctx.pass_fail_scale is None
    # Fixture has one assignment + one quiz (Pop Quiz); both produce grade items.
    assigns = [it for it in ctx.items if it.modname == "assign"]
    quizzes = [it for it in ctx.items if it.modname == "quiz"]
    assert len(assigns) == 1
    assert len(quizzes) == 1
    item = assigns[0]
    assert item.gradetype == 1
    assert item.grademax == 10.0
    assert item.scaleid is None
    assert item.assign_grade == 10
    assert item.sortorder == 2  # course-level item is sortorder 1


def test_build_gradebook_context_pass_fail_allocates_scale(fixture_bundle):
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[{**fixture_bundle.assignments[0], "grading_type": "pass_fail"}],
    )
    ctx = _ctx(bundle)
    assert ctx.pass_fail_scale is not None
    item = next(it for it in ctx.items if it.modname == "assign")
    assert item.gradetype == 2
    assert item.grademax == 1.0
    assert item.scaleid == ctx.pass_fail_scale.id
    assert item.assign_grade == -ctx.pass_fail_scale.id


def test_build_gradebook_context_not_graded_yields_text_gradetype(fixture_bundle):
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[{**fixture_bundle.assignments[0], "grading_type": "not_graded"}],
    )
    ctx = _ctx(bundle)
    assert ctx.pass_fail_scale is None  # no pass_fail in this course
    item = next(it for it in ctx.items if it.modname == "assign")
    assert item.gradetype == 3
    assert item.grademax == 0.0
    assert item.scaleid is None
    assert item.assign_grade == 0


def test_build_gradebook_context_is_deterministic(fixture_bundle):
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[{**fixture_bundle.assignments[0], "grading_type": "pass_fail"}],
    )
    ctx_a = _ctx(bundle)
    ctx_b = _ctx(bundle)
    assert ctx_a.pass_fail_scale is not None and ctx_b.pass_fail_scale is not None
    assert ctx_a.pass_fail_scale.id == ctx_b.pass_fail_scale.id
    item_a = next(it for it in ctx_a.items if it.modname == "assign")
    item_b = next(it for it in ctx_b.items if it.modname == "assign")
    assert item_a.grade_item_id == item_b.grade_item_id


def test_build_gradebook_context_emits_one_category_per_assignment_group(fixture_bundle):
    """G1: each Canvas assignment_groups row becomes a Moodle grade_category
    nested under a root course category."""
    ctx = _ctx(fixture_bundle)
    # Root + 2 groups in the fixture.
    assert len(ctx.categories) == 3
    root = ctx.categories[0]
    assert root.parent_id is None
    children = [c for c in ctx.categories if c.parent_id is not None]
    assert {c.parent_id for c in children} == {root.id}
    names = {c.name for c in children}
    assert names == {"Homework", "Exams"}


def test_build_gradebook_context_weighted_groups_use_aggregation_10(fixture_bundle):
    """G10: courses.group_weighting_scheme='percent' → root aggregation 10."""
    bundle = dataclasses.replace(
        fixture_bundle,
        course={**fixture_bundle.course, "group_weighting_scheme": "percent"},
    )
    ctx = _ctx(bundle)
    assert ctx.categories[0].aggregation == 10  # WEIGHTED_MEAN
    # Per-group categories carry the weight in aggregationcoef.
    for cat in ctx.categories[1:]:
        if cat.name == "Homework":
            assert cat.aggregationcoef == 50.0


def test_build_gradebook_context_unweighted_groups_use_aggregation_13(fixture_bundle):
    ctx = _ctx(fixture_bundle)  # default fixture has no group_weighting_scheme
    assert ctx.categories[0].aggregation == 13  # NATURAL


def test_build_gradebook_context_assignment_goes_to_its_group_category(fixture_bundle):
    """G1: per-assignment grade_item.category_id points at the matching group."""
    ctx = _ctx(fixture_bundle)
    assign_item = next(it for it in ctx.items if it.modname == "assign")
    # The fixture's assignment lives in group 9001 ("Homework"); its category
    # must not be the root.
    assert assign_item.category_id != ctx.root_category_id
    homework_cat = next(c for c in ctx.categories if c.name == "Homework")
    assert assign_item.category_id == homework_cat.id


def test_build_gradebook_context_emits_grade_item_for_quizzes(fixture_bundle):
    """G3: quizzes get their own mod-type grade_item (Moodle's quiz install
    auto-creates one, but ours carries the right grademax + category)."""
    ctx = _ctx(fixture_bundle)
    quizzes = [it for it in ctx.items if it.modname == "quiz"]
    assert len(quizzes) == 1
    q = quizzes[0]
    assert q.grademax == 4.0  # from fixture QUIZZES[0].points_possible
    assert q.gradetype == 1


def test_build_gradebook_context_emits_grade_item_for_graded_forum(fixture_bundle):
    """G4: graded discussions (assignment_id set) get a forum grade_item."""
    shadow = {
        "id": 99100,
        "title": "Graded discussion shadow",
        "points_possible": 7.0,
        "grading_type": "points",
        "submission_types": "discussion_topic",
        "assignment_group_id": 9001,
        "workflow_state": "published",
    }
    discussion = dict(fixture_bundle.discussions[0])
    discussion["assignment_id"] = 99100
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[*fixture_bundle.assignments, shadow],
        discussions=[discussion, *fixture_bundle.discussions[1:]],
    )
    ctx = _ctx(bundle)
    forums = [it for it in ctx.items if it.modname == "forum"]
    assert len(forums) == 1
    assert forums[0].grademax == 7.0


def test_build_gradebook_context_emits_grade_letters_from_grading_standard(fixture_bundle):
    """G2: grading_standards in the bundle produce grade_letters with the
    correct version=1 MAX→MIN conversion."""
    ctx = _ctx(fixture_bundle)
    letters = {gl.letter: gl.lowerboundary for gl in ctx.grade_letters}
    # Fixture standard is version=1, ordered by MAX descending.
    # A: lowerboundary = next row's MAX = 0.90 → 90.0
    # F: lowerboundary = 0 (last row).
    assert "A" in letters
    assert letters["A"] == 90.0
    assert letters["F"] == 0.0


def test_build_gradebook_context_letter_grade_assign_gets_display_letter(fixture_bundle):
    """G2: an assignment with grading_type='letter_grade' carries display=3."""
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[{**fixture_bundle.assignments[0], "grading_type": "letter_grade"}],
    )
    ctx = _ctx(bundle)
    item = next(it for it in ctx.items if it.modname == "assign")
    assert item.display == 3  # LETTER


def test_build_gradebook_context_percent_assign_gets_display_percent(fixture_bundle):
    """G2b: grading_type='percent' carries display=2 (PERCENTAGE) so Moodle's
    gradebook renders ``XX%`` regardless of points_possible. The grade_item
    stays gradetype=1/grademax=points_possible — Moodle computes the percent
    from ``(grade - grademin) / (grademax - grademin)``."""
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[
            {
                **fixture_bundle.assignments[0],
                "grading_type": "percent",
                "points_possible": 50,  # non-100 to prove the mapping isn't anchored to 100
            }
        ],
    )
    ctx = _ctx(bundle)
    item = next(it for it in ctx.items if it.modname == "assign")
    assert item.display == 2  # PERCENTAGE
    assert item.gradetype == 1
    assert item.grademax == 50.0


def test_build_gradebook_context_skips_shadow_quiz_assignments(fixture_bundle):
    # Canvas auto-creates an assignment row backing each quiz; with submission_types
    # online_quiz, _plan filters them out so they don't show up as standalone activities.
    # build_gradebook_context must inherit that filter.
    shadow = {
        **fixture_bundle.assignments[0],
        "id": 99999,
        "title": "Shadow Quiz",
        "submission_types": "online_quiz",
        "grading_type": "points",
    }
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[*fixture_bundle.assignments, shadow],
    )
    ctx = _ctx(bundle)
    canvas_ids = {it.canvas_id for it in ctx.items}
    assert "99999" not in canvas_ids
    # Real assignment is still present.
    assert "5001" in canvas_ids
