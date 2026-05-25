"""Planner behaviour when New Quiz rows are present on the bundle.

These tests exercise the NQ-shadow redirect in
:mod:`canvas_export.emitters.moodle._plan`: a module item that points at
the assignment id Canvas auto-created for a New Quiz must become a
``mod_quiz`` activity (with ``canvas_kind="new_quiz"``), and the
underlying NQ-shadow assignment must NOT also be emitted as a
``mod_assign``.
"""

from __future__ import annotations

import dataclasses

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import build_plan
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.shadow import build_shadow_assignment_map


def _bundle(**kwargs) -> CourseBundle:
    return CourseBundle(course={"id": 101}, **kwargs)


def test_shadow_map_includes_new_quizzes():
    bundle = _bundle(
        new_quizzes=[{"id": 700, "assignment_id": 8001, "title": "Practice Quiz"}]
    )
    m = build_shadow_assignment_map(bundle)
    assert m == {"8001": ("new_quiz", "700")}


def test_shadow_map_uses_id_as_assignment_id_when_assignment_id_missing():
    """Canvas's /api/quiz/v1/ frequently omits the assignment_id field — the
    NQ's `id` IS the assignment id, matching the URL path Canvas uses."""
    bundle = _bundle(
        new_quizzes=[{"id": 2438901, "title": "Practice Quiz", "assignment_id": None}]
    )
    m = build_shadow_assignment_map(bundle)
    assert m == {"2438901": ("new_quiz", "2438901")}


def test_shadow_map_uses_id_when_assignment_id_key_absent_entirely():
    bundle = _bundle(new_quizzes=[{"id": 700, "title": "Practice Quiz"}])
    m = build_shadow_assignment_map(bundle)
    assert m == {"700": ("new_quiz", "700")}


def test_module_item_assignment_redirected_to_new_quiz(fixture_bundle):
    """Module item references the NQ-shadow assignment id — planner emits mod_quiz."""
    nq_assignment = {
        "id": 8001,
        "title": "Practice Quiz",
        "submission_types": "external_tool",
        "workflow_state": "published",
        "context_id": 101,
        "points_possible": 10.0,
    }
    nq = {
        "id": 700,
        "assignment_id": 8001,
        "title": "Practice Quiz — Real NQ Title",
        "points_possible": 10.0,
        "allowed_attempts": 2,
    }
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[*fixture_bundle.assignments, nq_assignment],
        new_quizzes=[nq],
        module_items=[
            *fixture_bundle.module_items,
            {
                "id": 99001,
                "module_id": fixture_bundle.modules[0]["id"],
                "title": "Practice Quiz",
                "position": 99,
                "content_type": "Assignment",
                "content_id": 8001,
            },
        ],
    )

    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle, refs, ids)

    nq_acts = [a for a in plan.activities if a.canvas_kind == "new_quiz"]
    assert len(nq_acts) == 1
    assert nq_acts[0].modname == "quiz"
    assert nq_acts[0].canvas_id == "700"
    # Title comes from the NQ row, not the module_item label.
    assert nq_acts[0].title == "Practice Quiz — Real NQ Title"

    # Crucially: no mod_assign was also emitted for the shadow assignment.
    assign_canvas_ids = {a.canvas_id for a in plan.activities if a.modname == "assign"}
    assert "8001" not in assign_canvas_ids


def test_unreferenced_new_quiz_lands_in_other_content(fixture_bundle):
    """NQ with no module_item still gets emitted in 'Other Content'."""
    bundle = dataclasses.replace(
        fixture_bundle,
        new_quizzes=[
            {
                "id": 701,
                "assignment_id": 8002,
                "title": "Orphan NQ",
                "points_possible": 5.0,
            }
        ],
    )

    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle, refs, ids)

    other = next((s for s in plan.sections if s.name == "Other Content"), None)
    assert other is not None
    other_acts = [a for a in plan.activities if a.sectionid == other.sectionid]
    nq_titles = [a.title for a in other_acts if a.canvas_kind == "new_quiz"]
    assert "Orphan NQ" in nq_titles


def test_new_quiz_without_assignment_row_still_emitted():
    """Defensive: NQ row present but matching assignments row missing."""
    bundle = _bundle(
        new_quizzes=[{"id": 800, "assignment_id": 9999, "title": "Detached NQ"}]
    )
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle, refs, ids)

    nq_acts = [a for a in plan.activities if a.canvas_kind == "new_quiz"]
    assert len(nq_acts) == 1
    assert nq_acts[0].canvas_id == "800"
    assert nq_acts[0].title == "Detached NQ"
