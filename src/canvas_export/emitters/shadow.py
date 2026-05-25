"""Detect Canvas's gradebook "shadow" Assignment rows.

Canvas auto-creates an Assignment row for every gradeable quiz, graded
discussion, and New Quiz so it can appear in the gradebook with points, due
dates, and overrides. Page bodies often link to the quiz/discussion via the
shadow's ``/assignments/{id}`` URL rather than the real ``/quizzes/{id}``
URL, so every emitter needs to:

- skip emitting the shadow as a real Assignment (it would dead-end with no
  body), and
- redirect inline links targeting the shadow's URL to the real quiz or
  discussion target.

Detection signals:

1. ``quizzes.assignment_id`` / ``discussion_topics.assignment_id`` FKs and
   ``new_quizzes.assignment_id`` from the NQ sidecar — primary signal;
   always populated when a shadow exists.
2. ``assignments.submission_types`` containing ``online_quiz`` or
   ``discussion_topic`` — fallback for orphans whose backing quiz or
   discussion row was deleted but the shadow assignment row lingers. There
   is no parallel ``new_quiz`` submission type — NQ-backed assignments use
   ``external_tool`` plus a Quiz LTI tag, which on its own is not enough to
   imply NQ (any external tool produces the same shape). The NQ-FK signal
   is therefore the *only* way to recognise NQ shadows.

The FK signal wins where it disagrees with submission_types — Canvas's
internal cross-reference is more reliable than the user-facing
submission_types field, which can be cleared by misconfigured workflows.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

from canvas_export.course_bundle import CourseBundle
from canvas_export.model.course import Assignment
from canvas_export.model.rows import AssignmentRow


def build_shadow_assignment_map(bundle: CourseBundle) -> dict[str, tuple[str, str]]:
    """Return ``shadow_assignment_id -> (kind, target_canvas_id)``.

    ``kind`` is ``"quiz"`` or ``"discussion"``. IDs are always strings —
    psycopg returns ints, JSON round-trips preserve them as ints, and bundle
    files coerce mixed cases; normalising to ``str`` everywhere keeps lookup
    callers honest.
    """
    out: dict[str, tuple[str, str]] = {}
    for raw in bundle.quizzes:
        sa = raw.get("assignment_id")
        if sa is not None:
            out[str(sa)] = ("quiz", str(raw["id"]))
    for raw in bundle.discussions:
        sa = raw.get("assignment_id")
        if sa is not None:
            out[str(sa)] = ("discussion", str(raw["id"]))
    for raw in bundle.new_quizzes:
        nq_id = raw.get("id")
        if nq_id is None:
            continue
        # Canvas's /api/quiz/v1/ endpoint identifies a New Quiz by the
        # Canvas assignment id — the URL path is .../quizzes/:assignment_id
        # and the response's `id` field IS that assignment id. A separate
        # `assignment_id` key is sometimes returned but commonly absent
        # (observed null in practice for every NQ). Fall back to
        # `id` so the shadow lookup catches every NQ; the fetcher uses
        # the same fallback at canvas_api/new_quizzes.py:68.
        sa = raw.get("assignment_id") or nq_id
        out[str(sa)] = ("new_quiz", str(nq_id))
    return out


def is_shadow_assignment(
    assignment_row: Mapping[str, Any],
    shadow_map: dict[str, tuple[str, str]],
) -> bool:
    """True if this assignment row is a gradebook shadow for a quiz/discussion.

    Checks the FK-derived ``shadow_map`` first. Falls back to the legacy
    ``submission_types`` substring check so orphaned shadows (whose quiz or
    discussion has been deleted but the assignment stub remains) still get
    filtered out — same behavior the MBZ ``_plan.py`` filter relied on
    before this module existed.

    ``assignment_row`` is typed as ``Mapping`` so callers can pass either a
    plain ``dict`` (tests, bundle rows) or an ``AssignmentRow`` TypedDict.
    """
    aid = str(assignment_row.get("id"))
    if aid in shadow_map:
        return True
    sub_types = {
        t.lower() for t in Assignment(cast(AssignmentRow, assignment_row)).submission_types
    }
    return "online_quiz" in sub_types or "discussion_topic" in sub_types
