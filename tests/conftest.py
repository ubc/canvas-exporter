"""Test fixtures for canvas-exporter.

Fixture rows mirror the dict shape a CourseBundle holds (one dict per CD2
row). Each test that needs a `CourseBundle` can build one from
`fixture_bundle` or sub-select pieces.
"""

from __future__ import annotations

import json

import pytest

from canvas_export.course_bundle import CourseBundle

COURSE = {
    "id": 101,
    "name": "Intro to Whatever",
    "course_code": "WHTV-101",
    "syllabus_body": "<p>Read the materials.</p>",
    "default_view": "modules",
    "license": "private",
    "is_public": False,
    "public_syllabus": False,
    "allow_student_wiki_edits": False,
    "allow_student_forum_attachments": True,
    "open_enrollment": False,
    "self_enrollment": False,
    "restrict_enrollments_to_course_dates": False,
    "course_format": "on_campus",
    "grading_standard_id": None,
    "time_zone": "America/New_York",
    "locale": "en",
    "start_at": "2026-01-15T00:00:00Z",
    "conclude_at": "2026-05-15T23:59:59Z",
    "hide_final_grades": False,
    "workflow_state": "available",
}

PAGES = [
    {
        "id": 1001,
        "title": "Welcome",
        "body": "<p>Hi class!</p>",
        "url": "welcome",
        "workflow_state": "active",
        "editing_roles": "teachers",
        "created_at": "2026-01-15T00:00:00Z",
        "updated_at": "2026-01-15T00:00:00Z",
        "published": True,
        "front_page": True,
    },
    {
        "id": 1002,
        "title": "Week 1 Reading",
        "body": "<p>Read chapter 1.</p>",
        "url": "week-1-reading",
        "workflow_state": "active",
        "editing_roles": "teachers",
        "created_at": "2026-01-15T00:00:00Z",
        "updated_at": "2026-01-15T00:00:00Z",
        "published": True,
        "front_page": False,
    },
]

ASSIGNMENT_GROUPS = [
    {
        "id": 9001,
        "name": "Homework",
        "position": 1,
        "group_weight": 50.0,
        "rules": "drop_lowest:1",
        "workflow_state": "available",
    },
    {
        "id": 9002,
        "name": "Exams",
        "position": 2,
        "group_weight": 50.0,
        "rules": None,
        "workflow_state": "available",
    },
]

GRADING_STANDARDS = [
    {
        "id": 4242,
        "title": "Standard Letter",
        "context_id": 101,
        "context_type": "Course",
        "version": 1,
        # Canvas version=1 stores ``[letter, MAX_percent_decimal]``
        # descending; A starts at 0.93 etc.
        "data": json.dumps(
            [
                ["A", 0.93],
                ["A-", 0.90],
                ["B+", 0.87],
                ["B", 0.83],
                ["B-", 0.80],
                ["C+", 0.77],
                ["C", 0.73],
                ["C-", 0.70],
                ["D+", 0.67],
                ["D", 0.63],
                ["D-", 0.60],
                ["F", 0.0],
            ]
        ),
        "workflow_state": "active",
    }
]

ASSIGNMENTS = [
    {
        "id": 5001,
        "title": "First Essay",
        "description": "<p>Write 500 words about the syllabus.</p>",
        "points_possible": 10.0,
        "due_at": "2026-02-15T23:59:00Z",
        "unlock_at": None,
        "lock_at": None,
        "submission_types": "online_text_entry,online_upload",
        "grading_type": "points",
        "assignment_group_id": 9001,
        "position": 1,
        "workflow_state": "published",
        "peer_reviews": False,
        "anonymous_grading": False,
        "omit_from_final_grade": False,
        "created_at": "2026-01-15T00:00:00Z",
        "updated_at": "2026-01-15T00:00:00Z",
    }
]

QUIZZES = [
    {
        "id": 7001,
        "title": "Pop Quiz",
        "description": "<p>Quick check.</p>",
        "quiz_type": "assignment",
        "time_limit": 30,
        "shuffle_answers": True,
        "allowed_attempts": 2,
        "scoring_policy": "keep_highest",
        "points_possible": 4.0,
        "due_at": "2026-02-20T23:59:00Z",
        "unlock_at": None,
        "lock_at": None,
        "published": True,
        "assignment_id": None,
        "hide_results": None,
        "show_correct_answers": True,
        "one_question_at_a_time": False,
        "cant_go_back": False,
        "access_code": None,
        "workflow_state": "available",
    }
]


def _qd(question_type: str, **overrides):
    base = {
        "question_type": question_type,
        "question_text": f"Sample {question_type} prompt",
        "points_possible": 1.0,
        "answers": [],
    }
    base.update(overrides)
    return json.dumps(base)


QUIZ_QUESTIONS = [
    {
        "id": 8001,
        "quiz_id": 7001,
        "quiz_group_id": None,
        "position": 1,
        "question_data": _qd(
            "multiple_choice_question",
            question_text="<p>What's 2+2?</p>",
            answers=[
                {"id": 100, "text": "3", "weight": 0},
                {"id": 200, "text": "4", "weight": 100},
                {"id": 300, "text": "5", "weight": 0},
            ],
        ),
    },
    {
        "id": 8002,
        "quiz_id": 7001,
        "quiz_group_id": None,
        "position": 2,
        "question_data": _qd(
            "true_false_question",
            question_text="<p>The sky is blue.</p>",
            answers=[
                {"id": 1000, "text": "True", "weight": 100},
                {"id": 2000, "text": "False", "weight": 0},
            ],
        ),
    },
    {
        "id": 8003,
        "quiz_id": 7001,
        "quiz_group_id": None,
        "position": 3,
        "question_data": _qd(
            "multiple_answers_question",
            question_text="<p>Pick the prime numbers.</p>",
            answers=[
                {"id": 1, "text": "2", "weight": 100},
                {"id": 2, "text": "3", "weight": 100},
                {"id": 3, "text": "4", "weight": 0},
                {"id": 4, "text": "5", "weight": 100},
            ],
        ),
    },
    {
        "id": 8004,
        "quiz_id": 7001,
        "quiz_group_id": None,
        "position": 4,
        "question_data": _qd(
            "essay_question",
            question_text="<p>Discuss in 200 words.</p>",
        ),
    },
]


DISCUSSIONS = [
    {
        "id": 6001,
        "title": "Week 1 Discussion",
        "message": "<p>Introduce yourselves.</p>",
        "discussion_type": "threaded",
        "posted_at": "2026-01-16T08:00:00Z",
        "delayed_post_at": None,
        "lock_at": None,
        "podcast_enabled": False,
        "require_initial_post": True,
        "is_announcement": False,
        "pinned": False,
        "position": 1,
        "assignment_id": None,
        "workflow_state": "active",
        "created_at": "2026-01-15T00:00:00Z",
        "updated_at": "2026-01-15T00:00:00Z",
    },
    {
        "id": 6002,
        "title": "Welcome announcement",
        "message": "<p>Class starts Monday.</p>",
        "discussion_type": "threaded",
        "posted_at": "2026-01-15T08:00:00Z",
        "delayed_post_at": None,
        "lock_at": None,
        "podcast_enabled": False,
        "require_initial_post": False,
        "is_announcement": True,
        "pinned": False,
        "position": 1,
        "assignment_id": None,
        "workflow_state": "active",
        "created_at": "2026-01-15T00:00:00Z",
        "updated_at": "2026-01-15T00:00:00Z",
    },
]

MODULES = [
    {
        "id": 4001,
        "name": "Week 1",
        "position": 1,
        "unlock_at": None,
        "require_sequential_progress": False,
        "prerequisite_module_ids": "[]",
        "workflow_state": "active",
        "completion_requirements": "[]",
    }
]

MODULE_ITEMS = [
    {
        "id": 3001,
        "context_module_id": 4001,
        "content_type": "Page",
        "content_id": 1001,
        "title": "Welcome",
        "position": 1,
        "indent": 0,
        "url": None,
        "new_tab": False,
        "workflow_state": "active",
        "completion_requirement": None,
    },
    {
        "id": 3002,
        "context_module_id": 4001,
        "content_type": "Assignment",
        "content_id": 5001,
        "title": "First Essay",
        "position": 2,
        "indent": 0,
        "url": None,
        "new_tab": False,
        "workflow_state": "active",
        "completion_requirement": json.dumps({"type": "must_submit", "min_score": None}),
    },
    {
        "id": 3003,
        "context_module_id": 4001,
        "content_type": "Quiz",
        "content_id": 7001,
        "title": "Pop Quiz",
        "position": 3,
        "indent": 0,
        "url": None,
        "new_tab": False,
        "workflow_state": "active",
        "completion_requirement": None,
    },
    {
        "id": 3004,
        "context_module_id": 4001,
        "content_type": "DiscussionTopic",
        "content_id": 6001,
        "title": "Week 1 Discussion",
        "position": 4,
        "indent": 0,
        "url": None,
        "new_tab": False,
        "workflow_state": "active",
        "completion_requirement": None,
    },
    {
        "id": 3005,
        "context_module_id": 4001,
        "content_type": "SubHeader",
        "content_id": None,
        "title": "Optional readings below",
        "position": 5,
        "indent": 0,
        "url": None,
        "new_tab": False,
        "workflow_state": "active",
        "completion_requirement": None,
    },
]

FOLDERS = [
    {
        "id": 2001,
        "name": "course files",
        "parent_folder_id": None,
        "full_name": "course files",
        "position": 1,
        "locked": False,
        "hidden": False,
        "workflow_state": "active",
    },
    {
        "id": 2002,
        "name": "Week 1",
        "parent_folder_id": 2001,
        "full_name": "course files/Week 1",
        "position": 1,
        "locked": False,
        "hidden": False,
        "workflow_state": "active",
    },
]

ATTACHMENTS = [
    {
        "id": 12345,
        "display_name": "Syllabus.pdf",
        "filename": "Syllabus.pdf",
        "content_type": "application/pdf",
        "size": 123456,
        "folder_id": 2002,
        "file_state": "available",
        "locked": False,
        "hidden": False,
        "created_at": "2026-01-15T00:00:00Z",
        "updated_at": "2026-01-15T00:00:00Z",
        "md5": "deadbeef",
        "uuid": "abc-123",
        "instfs_uuid": None,
    }
]

RUBRICS = [
    {
        "id": 42,
        "title": "Essay Rubric",
        "points_possible": 10.0,
        "reusable": True,
        "public": False,
        "read_only": False,
        "free_form_criterion_comments": False,
        "data": json.dumps(
            [
                {
                    "id": "crit_1",
                    "description": "Clarity",
                    "long_description": "How clearly the argument is expressed.",
                    "points": 5.0,
                    "ratings": [
                        {"description": "Excellent", "points": 5.0, "long_description": ""},
                        {"description": "Adequate", "points": 3.0, "long_description": ""},
                        {"description": "Poor", "points": 0.0, "long_description": ""},
                    ],
                },
                {
                    "id": "crit_2",
                    "description": "Evidence",
                    "long_description": "",
                    "points": 5.0,
                    "ratings": [
                        {"description": "Cited", "points": 5.0, "long_description": ""},
                        {"description": "Missing", "points": 0.0, "long_description": ""},
                    ],
                },
            ]
        ),
        "workflow_state": "active",
    }
]

RUBRIC_ASSOCIATIONS = [
    {
        "id": 99,
        "rubric_id": 42,
        "association_id": 5001,
        "association_type": "Assignment",
        "use_for_grading": True,
        "summary_data": None,
        "purpose": "grading",
        "hide_score_total": False,
        "workflow_state": "active",
    }
]


@pytest.fixture
def fixture_bundle() -> CourseBundle:
    return CourseBundle(
        course=COURSE,
        pages=PAGES,
        assignments=ASSIGNMENTS,
        assignment_groups=ASSIGNMENT_GROUPS,
        quizzes=QUIZZES,
        quiz_questions=QUIZ_QUESTIONS,
        quiz_groups=[],
        discussions=DISCUSSIONS,
        modules=MODULES,
        module_items=MODULE_ITEMS,
        attachments=ATTACHMENTS,
        folders=FOLDERS,
        rubrics=RUBRICS,
        rubric_associations=RUBRIC_ASSOCIATIONS,
        grading_standards=GRADING_STANDARDS,
    )
