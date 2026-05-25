"""Admin-page rendering tests for the HTML site emitter.

Covers the instructor-only sections added in the admin-pages expansion:
course settings, grading scheme, assignment groups, learning outcomes,
New Quizzes content, rubric association config, and bank "used by quizzes".
"""

from __future__ import annotations

import json

import pytest

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.html_site import build_html_site
from canvas_export.package.writer import ZipWriter

# ---------------------------------------------------------------------------
# Course settings
# ---------------------------------------------------------------------------


def test_course_settings_page_always_emitted(tmp_path):
    """Even with a minimal bundle, course-settings.html is written."""
    bundle = CourseBundle(course={"id": 1, "name": "Tiny", "workflow_state": "available"})
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
    assert "course-settings.html" in files
    page = w._buffer["course-settings.html"]
    assert "Tiny" in page
    assert "Course settings" in page


def test_course_settings_includes_term(tmp_path):
    bundle = CourseBundle(
        course={
            "id": 1,
            "name": "C",
            "course_code": "COURSE-1",
            "start_at": "2026-01-15T00:00:00Z",
            "end_at": "2026-05-15T00:00:00Z",
            "time_zone": "America/Vancouver",
            "default_view": "modules",
            "workflow_state": "available",
        },
        enrollment_term={"name": "Spring 2026", "start_at": "2026-01-01T00:00:00Z"},
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["course-settings.html"]
    assert "COURSE-1" in page
    assert "America/Vancouver" in page
    assert "Spring 2026" in page
    assert "Jan 15, 2026" in page  # fmt_date output


def test_admin_index_links_to_course_settings(tmp_path):
    bundle = CourseBundle(course={"id": 1, "name": "C"})
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        admin = w._buffer["admin.html"]
    assert 'href="course-settings.html"' in admin
    assert "Reference" in admin
    assert "Course settings" in admin


# ---------------------------------------------------------------------------
# Grading scheme
# ---------------------------------------------------------------------------


@pytest.fixture
def grading_bundle() -> CourseBundle:
    return CourseBundle(
        course={"id": 1, "name": "C"},
        grading_standards=[
            {
                "id": 42,
                "title": "Letter Grades",
                "version": 1,
                "data": json.dumps(
                    [
                        ["A", 0.93],
                        ["B", 0.83],
                        ["C", 0.73],
                        ["F", 0.0],
                    ]
                ),
            }
        ],
    )


def test_grading_scheme_page_emitted(tmp_path, grading_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, grading_bundle)
        files = w.files()
    assert "grading-scheme.html" in files
    page = w._buffer["grading-scheme.html"]
    assert "Letter Grades" in page
    # All four letters render.
    assert "A" in page and "F" in page
    # version=1: A's MIN is the next row's MAX (B=83) → 83.0%.
    assert "83.0%" in page


def test_grading_scheme_skipped_when_empty(tmp_path):
    bundle = CourseBundle(course={"id": 1, "name": "C"})
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
    assert "grading-scheme.html" not in files


def test_admin_index_links_to_grading_scheme(tmp_path, grading_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, grading_bundle)
        admin = w._buffer["admin.html"]
    assert 'href="grading-scheme.html"' in admin
    assert "Grading scheme" in admin


# ---------------------------------------------------------------------------
# Assignment groups
# ---------------------------------------------------------------------------


def test_assignment_groups_page_emitted(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "group_weighting_scheme": "percent"},
        assignment_groups=[
            {"id": 1, "name": "Homework", "position": 1, "group_weight": 60.0, "rules": "drop_lowest:1"},
            {"id": 2, "name": "Exams", "position": 2, "group_weight": 40.0, "rules": None},
        ],
        assignments=[],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
    assert "assignment-groups.html" in files
    page = w._buffer["assignment-groups.html"]
    assert "Homework" in page
    assert "Exams" in page
    assert "60.0%" in page
    assert "40.0%" in page
    # drop_lowest=1 should appear in its column for Homework.
    assert ">1<" in page  # in a td
    # Course weighting note.
    assert "percent" in page.lower()


def test_assignment_groups_never_drop_resolves_titles(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "group_weighting_scheme": "percent"},
        assignment_groups=[
            {
                "id": 1,
                "name": "HW",
                "position": 1,
                "group_weight": 100.0,
                "rules": "drop_lowest:1\nnever_drop:5001,5002",
            }
        ],
        assignments=[
            {"id": 5001, "title": "Hot Assignment", "assignment_group_id": 1},
            {"id": 5002, "title": "Cool Assignment", "assignment_group_id": 1},
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["assignment-groups.html"]
    assert "Hot Assignment" in page
    assert "Cool Assignment" in page


def test_assignment_groups_skipped_when_empty(tmp_path):
    bundle = CourseBundle(course={"id": 1, "name": "C"})
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
    assert "assignment-groups.html" not in files


# ---------------------------------------------------------------------------
# Learning outcomes
# ---------------------------------------------------------------------------


def test_outcomes_page_emitted(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        learning_outcomes=[
            {
                "id": 100,
                "title": "Critical Thinking",
                "description": "<p>Analyze arguments rigorously.</p>",
                "mastery_points": 3.0,
                "points_possible": 5.0,
                "calculation_method": "decaying_average",
                "calculation_int": 65,
                "data": json.dumps(
                    [
                        {"description": "Exceeds", "points": 5.0},
                        {"description": "Meets", "points": 3.0},
                        {"description": "Approaches", "points": 1.0},
                    ]
                ),
            }
        ],
        learning_outcome_groups=[
            {"id": 1, "title": "Core Skills", "parent_outcome_group_id": None, "position": 1},
            {"id": 2, "title": "Reasoning", "parent_outcome_group_id": 1, "position": 1},
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
    assert "outcomes.html" in files
    page = w._buffer["outcomes.html"]
    assert "Critical Thinking" in page
    assert "Analyze arguments rigorously" in page
    # Group tree nests "Reasoning" under "Core Skills".
    assert "Core Skills" in page
    assert "Reasoning" in page
    # Ratings table renders the labels.
    assert "Exceeds" in page
    assert "Meets" in page


def test_outcomes_skipped_when_empty(tmp_path):
    bundle = CourseBundle(course={"id": 1, "name": "C"})
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
    assert "outcomes.html" not in files


# ---------------------------------------------------------------------------
# Rubric association config (extension of existing rubric page)
# ---------------------------------------------------------------------------


def test_rubric_associations_table_renders_flags(tmp_path, fixture_bundle):
    """fixture_bundle has one rubric → one assignment association.

    The new associations table should expose use_for_grading and purpose.
    """
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        page = w._buffer["rubrics/essay-rubric.html"]
    assert "Associations" in page
    assert "rubric-associations" in page
    assert "Used for grading" in page
    # use_for_grading=True → "Yes"
    assert ">Yes<" in page
    # purpose=grading
    assert "grading" in page


# ---------------------------------------------------------------------------
# Bank "used by quizzes" (extension of existing bank page)
# ---------------------------------------------------------------------------


def test_bank_used_by_random_pull(tmp_path):
    """A quiz_group pulling N from a bank should backlink on the bank page."""
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        quizzes=[
            {
                "id": 7001,
                "title": "Pop Quiz",
                "description": "",
                "points_possible": 4.0,
                "quiz_type": "assignment",
                "published": True,
                "workflow_state": "available",
            }
        ],
        quiz_questions=[],
        quiz_groups=[
            {
                "id": 1,
                "quiz_id": 7001,
                "assessment_question_bank_id": 555,
                "pick_count": 3,
                "name": "Pool A",
                "position": 1,
            }
        ],
        assessment_question_banks=[{"id": 555, "title": "My Bank"}],
        assessment_questions=[],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["banks/my-bank.html"]
    assert "Used by quizzes" in page
    assert 'href="../quiz-answers/pop-quiz.html"' in page
    assert "random 3 of bank" in page


def test_bank_used_by_direct_reference(tmp_path):
    """A quiz_question pointing at an assessment_question should backlink."""
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        quizzes=[
            {
                "id": 7001,
                "title": "Final",
                "description": "",
                "points_possible": 10.0,
                "quiz_type": "assignment",
                "published": True,
                "workflow_state": "available",
            }
        ],
        quiz_questions=[
            {
                "id": 8001,
                "quiz_id": 7001,
                "assessment_question_id": 999,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "essay_question",
                        "question_text": "<p>discuss</p>",
                        "answers": [],
                    }
                ),
            }
        ],
        quiz_groups=[],
        assessment_question_banks=[{"id": 555, "title": "Question Pool"}],
        assessment_questions=[
            {
                "id": 999,
                "assessment_question_bank_id": 555,
                "question_data": json.dumps(
                    {
                        "question_type": "essay_question",
                        "question_text": "<p>discuss</p>",
                        "answers": [],
                    }
                ),
                "position": 1,
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["banks/question-pool.html"]
    assert "Used by quizzes" in page
    assert 'href="../quiz-answers/final.html"' in page
    assert "direct reference" in page


# ---------------------------------------------------------------------------
# New Quizzes
# ---------------------------------------------------------------------------


def _nq_bundle(items: list[dict], **nq_overrides) -> CourseBundle:
    nq = {
        "id": 100,
        "assignment_id": 5000,
        "title": "Sample NQ",
        "instructions": "<p>Instructions.</p>",
        "points_possible": 10.0,
        "time_limit": 30,
        "allowed_attempts": 2,
    }
    nq.update(nq_overrides)
    return CourseBundle(
        course={"id": 1, "name": "C"},
        assignments=[
            {"id": 5000, "title": "Sample NQ", "submission_types": "external_tool"}
        ],
        new_quizzes=[nq],
        new_quiz_items=[{**it, "quiz_id": 100} for it in items],
    )


def test_nq_page_emitted(tmp_path):
    bundle = _nq_bundle(
        [
            {
                "id": 1,
                "position": 1,
                "points_possible": 2.0,
                "entry_type": "Item",
                "entry": {
                    "interaction_type_slug": "essay",
                    "stem": "<p>Discuss.</p>",
                },
            }
        ]
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
    nq_files = [f for f in files if f.startswith("new-quiz-answers/")]
    assert len(nq_files) == 1
    page = w._buffer[nq_files[0]]
    assert "New Quiz answer key" in page
    assert "Essay response expected" in page
    # Meta-line from the NQ row.
    assert "Time limit" in page
    assert "30 min" in page


def test_nq_choice_marks_correct(tmp_path):
    bundle = _nq_bundle(
        [
            {
                "id": 1,
                "position": 1,
                "points_possible": 1.0,
                "entry_type": "Item",
                "entry": {
                    "interaction_type_slug": "choice",
                    "stem": "<p>2+2?</p>",
                    "scoring_algorithm": "Equivalence",
                    "interaction_data": {
                        "choices": [
                            {"id": "a", "item_body": "<p>3</p>"},
                            {"id": "b", "item_body": "<p>4</p>"},
                            {"id": "c", "item_body": "<p>5</p>"},
                        ]
                    },
                    "scoring_data": {"value": ["b"]},
                },
            }
        ]
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = [f for f in w.files() if f.startswith("new-quiz-answers/")]
        page = w._buffer[files[0]]
    # Correct answer "4" gets the answer-correct CSS class.
    assert 'class="answer-correct"' in page
    # All three choices are rendered.
    assert "<p>3</p>" in page
    assert "<p>4</p>" in page
    assert "<p>5</p>" in page


def test_nq_true_false(tmp_path):
    bundle = _nq_bundle(
        [
            {
                "id": 1,
                "position": 1,
                "points_possible": 1.0,
                "entry_type": "Item",
                "entry": {
                    "interaction_type_slug": "true-false",
                    "stem": "<p>The sky is blue.</p>",
                    "scoring_data": {"value": True},
                },
            }
        ]
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer[next(f for f in w.files() if f.startswith("new-quiz-answers/"))]
    assert "True" in page and "False" in page
    # "True" should be the correct one.
    assert 'class="answer-correct">True' in page


def test_nq_matching(tmp_path):
    bundle = _nq_bundle(
        [
            {
                "id": 1,
                "position": 1,
                "points_possible": 1.0,
                "entry_type": "Item",
                "entry": {
                    "interaction_type_slug": "matching",
                    "stem": "<p>Match.</p>",
                    "interaction_data": {
                        "questions": [
                            {"id": "q1", "item_body": "Capital of France"},
                            {"id": "q2", "item_body": "Capital of Spain"},
                        ],
                        "answers": [
                            {"id": "a1", "item_body": "Paris"},
                            {"id": "a2", "item_body": "Madrid"},
                            {"id": "a3", "item_body": "Berlin"},  # distractor
                        ],
                    },
                    "scoring_data": {"value": {"q1": "a1", "q2": "a2"}},
                },
            }
        ]
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer[next(f for f in w.files() if f.startswith("new-quiz-answers/"))]
    assert "Capital of France" in page
    assert "Paris" in page
    assert "Madrid" in page
    # Distractor labelled and listed.
    assert "Berlin" in page
    assert "distractor" in page


def test_nq_numeric(tmp_path):
    bundle = _nq_bundle(
        [
            {
                "id": 1,
                "position": 1,
                "points_possible": 1.0,
                "entry_type": "Item",
                "entry": {
                    "interaction_type_slug": "numeric",
                    "stem": "<p>What's pi?</p>",
                    "scoring_data": {"value": [{"value": 3.14, "margin": 0.01}]},
                },
            }
        ]
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer[next(f for f in w.files() if f.startswith("new-quiz-answers/"))]
    assert "3.14" in page
    assert "0.01" in page


def test_nq_stimulus(tmp_path):
    bundle = _nq_bundle(
        [
            {
                "id": 1,
                "position": 1,
                "entry_type": "Stimulus",
                "entry": {
                    "title": "Reading Passage",
                    "instructions": "<p>Read carefully.</p>",
                    "body": "<p>Once upon a time…</p>",
                },
            }
        ]
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer[next(f for f in w.files() if f.startswith("new-quiz-answers/"))]
    assert "Reading Passage" in page
    assert "Read carefully" in page
    assert "Once upon a time" in page


def test_nq_rich_fill_blank_lists_accepted_values(tmp_path):
    """Real NQ rich-fill-blank shape: scoring_data.value is a list of per-blank
    rows whose ``scoring_data.value`` is the list of accepted strings.

    Regression for an early version that assumed a different nesting shape and
    crashed when ``scoring_data.working_item_body`` was a string (raw HTML).
    """
    bundle = _nq_bundle(
        [
            {
                "id": 1,
                "position": 1,
                "points_possible": 1.0,
                "entry_type": "Item",
                "entry": {
                    "interaction_type_slug": "rich-fill-blank",
                    # working_item_body in real payloads is HTML (a string).
                    "stem": (
                        '<p>The capital of France is '
                        "<span class='inline_choice' id='b1'></span>.</p>"
                    ),
                    "scoring_data": {
                        "working_item_body": (
                            "<p>The capital of France is "
                            "<span id='b1'></span>.</p>"
                        ),
                        "value": [
                            {
                                "id": "b1",
                                "scoring_algorithm": "TextContainsAnswer",
                                "scoring_data": {"value": ["Paris", "paris"]},
                            }
                        ],
                    },
                },
            }
        ]
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer[next(f for f in w.files() if f.startswith("new-quiz-answers/"))]
    # The stem renders with the blank marker visualised.
    assert "<u>[b1]</u>" in page
    # Accepted values appear in the answer key.
    assert "Paris" in page
    assert "Accepted values" in page


def test_nq_render_resilient_to_malformed_item(tmp_path):
    """A single broken item shouldn't kill the rest of the quiz page."""
    bundle = _nq_bundle(
        [
            # Broken: scoring_data is a string, not a dict — will crash a naive
            # ``scoring_data.get(...)`` chain.
            {
                "id": 1,
                "position": 1,
                "points_possible": 1.0,
                "entry_type": "Item",
                "entry": {
                    "interaction_type_slug": "choice",
                    "stem": "<p>broken</p>",
                    "interaction_data": "this should be a dict",
                    "scoring_data": "this too",
                },
            },
            # OK item: should still render.
            {
                "id": 2,
                "position": 2,
                "points_possible": 1.0,
                "entry_type": "Item",
                "entry": {"interaction_type_slug": "essay", "stem": "<p>ok</p>"},
            },
        ]
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer[next(f for f in w.files() if f.startswith("new-quiz-answers/"))]
    # The broken item rendered as a placeholder, not crashed.
    assert "<p>broken</p>" in page
    # The OK item rendered normally.
    assert "Essay response expected" in page


def test_nq_unsupported_interaction_renders_note(tmp_path):
    bundle = _nq_bundle(
        [
            {
                "id": 1,
                "position": 1,
                "points_possible": 1.0,
                "entry_type": "Item",
                "entry": {
                    "interaction_type_slug": "hot-spot",
                    "stem": "<p>Click the right spot.</p>",
                },
            }
        ]
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer[next(f for f in w.files() if f.startswith("new-quiz-answers/"))]
    assert "Click the right spot" in page
    assert "nq-item-unsupported" in page
    assert "hot-spot" in page


def test_nq_bank_entry_links_to_bank_page(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        new_quizzes=[
            {"id": 100, "assignment_id": None, "title": "Random Quiz", "points_possible": 5.0}
        ],
        new_quiz_items=[
            {
                "id": 1,
                "quiz_id": 100,
                "position": 1,
                "points_possible": 1.0,
                "entry_type": "BankEntry",
                "entry": {"bank_id": 222, "entry_type": "BankEntry"},
            }
        ],
        new_quiz_item_banks=[{"id": 222, "title": "Pool", "context_type": "Course"}],
        new_quiz_item_bank_items=[],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
    assert any(f.startswith("new-quiz-banks/") for f in files)
    page = w._buffer[next(f for f in files if f.startswith("new-quiz-answers/"))]
    assert "Pool" in page
    assert "new-quiz-banks/" in page


def test_admin_index_lists_new_quizzes(tmp_path):
    bundle = _nq_bundle(
        [
            {
                "id": 1,
                "position": 1,
                "points_possible": 1.0,
                "entry_type": "Item",
                "entry": {"interaction_type_slug": "essay", "stem": "<p>x</p>"},
            }
        ]
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        admin = w._buffer["admin.html"]
    assert "New Quizzes (answer keys)" in admin
    assert "new-quiz-answers/" in admin


def test_nq_account_scoped_bank_filtered_out(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        new_quiz_item_banks=[
            {"id": 1, "title": "Course Bank", "context_type": "Course"},
            {"id": 2, "title": "Account Bank", "context_type": "Account"},
        ],
        new_quiz_item_bank_items=[],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
    bank_files = [f for f in files if f.startswith("new-quiz-banks/")]
    assert len(bank_files) == 1
    assert "course-bank" in bank_files[0]
