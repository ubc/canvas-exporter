"""TypedDict shapes for the most-touched Canvas Data 2 row types.

Six tables get a typed view because their fields are read by multiple emitters
and the per-key access (``raw.get("scoring_policy")``) was the main source of
``dict[str, Any]`` opacity. The rest of ``CourseBundle`` stays as
``list[dict[str, Any]]`` for now — the value of typing them is lower because
they're consumed in one or two places.

Every row is ``total=False``: CD2 columns are sparse, and ``ty`` will already
flag any access that assumes a key is present without a fallback.
"""

from __future__ import annotations

from typing import Any, TypedDict


class CourseRow(TypedDict, total=False):
    id: int | str
    name: str
    course_code: str
    syllabus_body: str
    sis_source_id: str
    start_at: Any
    end_at: Any
    conclude_at: Any
    time_zone: str
    is_public: bool
    default_view: str
    workflow_state: str
    created_at: Any
    updated_at: Any


class PageRow(TypedDict, total=False):
    id: int | str
    title: str
    body: str
    url: str
    published: bool
    workflow_state: str
    front_page: bool
    created_at: Any
    updated_at: Any


class AssignmentRow(TypedDict, total=False):
    id: int | str
    title: str
    name: str
    description: str
    submission_types: Any  # str / list / postgres-array — parser normalises
    assignment_group_id: int | str
    points_possible: float
    due_at: Any
    unlock_at: Any
    lock_at: Any
    grading_type: str
    workflow_state: str
    allowed_extensions: Any
    omit_from_final_grade: bool
    grade_group_students_individually: bool
    anonymous_grading: bool
    moderated_grading: bool
    peer_reviews: bool
    automatic_peer_reviews: bool
    created_at: Any
    updated_at: Any


class QuizRow(TypedDict, total=False):
    id: int | str
    title: str
    description: str
    quiz_type: str
    points_possible: float
    time_limit: int
    allowed_attempts: int
    scoring_policy: str
    hide_results: str
    show_correct_answers: bool
    show_correct_answers_at: Any
    one_question_at_a_time: bool
    cant_go_back: bool
    shuffle_answers: bool
    access_code: str
    ip_filter: str
    due_at: Any
    unlock_at: Any
    lock_at: Any
    published: bool
    workflow_state: str
    created_at: Any
    updated_at: Any


class ModuleRow(TypedDict, total=False):
    id: int | str
    name: str
    position: int
    prerequisite_module_ids: Any
    completion_requirements: Any
    published: bool
    workflow_state: str
    created_at: Any
    updated_at: Any


class ModuleItemRow(TypedDict, total=False):
    id: int | str
    context_module_id: int | str
    context_id: int | str
    content_type: str
    content_id: int | str
    title: str
    position: int
    indent: int
    url: str
    new_tab: bool
    completion_requirement: Any
    published: bool
    workflow_state: str
