"""Tests for the shared shadow-assignment detector."""

from __future__ import annotations

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.shadow import (
    build_shadow_assignment_map,
    is_shadow_assignment,
)


def _bundle(**kwargs) -> CourseBundle:
    return CourseBundle(course={"id": 1}, **kwargs)


def test_quiz_with_assignment_id_lands_in_map():
    bundle = _bundle(quizzes=[{"id": 10, "assignment_id": 4242, "title": "Midterm"}])
    m = build_shadow_assignment_map(bundle)
    assert m == {"4242": ("quiz", "10")}


def test_discussion_with_assignment_id_lands_in_map():
    bundle = _bundle(discussions=[{"id": 20, "assignment_id": 5050, "title": "Week 1 Discussion"}])
    m = build_shadow_assignment_map(bundle)
    assert m == {"5050": ("discussion", "20")}


def test_quizzes_without_assignment_id_are_not_shadows():
    bundle = _bundle(quizzes=[{"id": 11, "assignment_id": None, "title": "Practice"}])
    assert build_shadow_assignment_map(bundle) == {}


def test_id_types_are_normalised_to_strings():
    # CD2 returns ints; bundle JSON round-trips can produce strings. Detection
    # must treat both interchangeably.
    bundle = _bundle(
        quizzes=[{"id": 10, "assignment_id": 4242}],
        discussions=[{"id": "20", "assignment_id": "5050"}],
    )
    m = build_shadow_assignment_map(bundle)
    assert m == {"4242": ("quiz", "10"), "5050": ("discussion", "20")}


def test_is_shadow_via_fk_match():
    shadow_map = {"4242": ("quiz", "10")}
    assert is_shadow_assignment({"id": 4242}, shadow_map) is True
    assert is_shadow_assignment({"id": "4242"}, shadow_map) is True
    assert is_shadow_assignment({"id": 9999}, shadow_map) is False


def test_is_shadow_via_submission_types_fallback():
    # Orphaned shadow: no FK in shadow_map (the quiz row was deleted) but the
    # assignment still carries the shadow's submission_types signature.
    assert (
        is_shadow_assignment(
            {"id": 4242, "submission_types": "online_quiz"},
            shadow_map={},
        )
        is True
    )
    assert (
        is_shadow_assignment(
            {"id": 5050, "submission_types": ["discussion_topic"]},
            shadow_map={},
        )
        is True
    )


def test_is_shadow_returns_false_for_regular_assignment():
    assert (
        is_shadow_assignment(
            {"id": 7, "submission_types": "online_text_entry"},
            shadow_map={},
        )
        is False
    )


def test_fk_signal_wins_over_missing_submission_types():
    # FK alone (no submission_types) is enough to classify as shadow — covers
    # Canvas data where submission_types has been cleared.
    shadow_map = {"4242": ("quiz", "10")}
    assert is_shadow_assignment({"id": 4242, "submission_types": None}, shadow_map) is True
