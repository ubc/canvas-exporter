"""Unit-style tests for fetch_course_pipelined.

Stubbed connection verifies the pipeline-mode call structure and the
CourseNotFound short-circuit. No live Postgres needed.
"""

from __future__ import annotations

import pytest

from canvas_export.course_bundle import CourseBundle, CourseNotFound
from canvas_export.postgres.client import fetch_course_pipelined
from canvas_export.queries import ASSESSMENT_QUESTIONS_SQL, QUIZ_QUESTIONS_SQL


class _StubCursor:
    """Mimics psycopg cursor enough for _rows() to read it back."""

    def __init__(self, rows: list[dict]):
        self._rows = rows
        self.description: list | None = None
        self._executed: tuple | None = None

    def execute(self, sql, params=None):
        self._executed = (sql, params)
        # description is set per-execute on real cursors; here we synthesize from rows.
        if self._rows:
            self.description = [(k,) for k in self._rows[0]]
        else:
            self.description = []

    def fetchall(self):
        if not self._rows:
            return []
        keys = list(self._rows[0].keys())
        return [tuple(r[k] for k in keys) for r in self._rows]

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _StubConnection:
    """Mimics a psycopg Connection: yields cursors and supports `pipeline()`."""

    def __init__(self, results_by_query_substring: dict[str, list[dict]]):
        self._results = results_by_query_substring
        self.cursors_made: list[_StubCursor] = []
        self.pipeline_entered = 0

    def _rows_for(self, sql: str) -> list[dict]:
        for needle, rows in self._results.items():
            if needle in sql:
                return rows
        return []

    def cursor(self):
        cur = _StubCursor([])

        original_execute = cur.execute

        def execute(sql, params=None):
            cur._rows = self._rows_for(sql)
            original_execute(sql, params)

        cur.execute = execute
        self.cursors_made.append(cur)
        return cur

    def pipeline(self):
        outer = self

        class _PipelineCtx:
            def __enter__(self_inner):
                outer.pipeline_entered += 1
                return self_inner

            def __exit__(self_inner, *exc):
                return False

        return _PipelineCtx()


def test_pipelined_fetch_short_circuits_on_missing_course():
    conn = _StubConnection({})  # no rows for any query
    with pytest.raises(CourseNotFound):
        fetch_course_pipelined(conn, "canvas", "999")
    # Pipeline must NOT have been entered when COURSE_SQL returned empty —
    # we don't want to issue 13 wasted queries for missing courses.
    assert conn.pipeline_entered == 0


def test_pipelined_fetch_runs_all_other_queries_inside_pipeline():
    # Stub's _rows_for is first-match-wins, so list more-specific table names
    # before the generic ones whose substrings could match the same SQL.
    # E.g. assignment_overrides JOINs assignments (matches both — pick first);
    # enrollment_terms JOINs courses (matches both — pick first).
    conn = _StubConnection(
        {
            "assignment_overrides": [],
            "assignment_groups": [],
            "context_external_tools": [],
            "course_sections": [],
            "enrollment_terms": [{"id": 5, "name": "Fall"}],
            "grading_standards": [],
            "learning_outcome_groups": [],
            "learning_outcomes": [],
            "wikis": [{"id": 7, "front_page_url": "home"}],
            "wiki_pages": [{"id": 1, "title": "Page A"}, {"id": 2, "title": "Page B"}],
            "context_modules": [],
            "content_tags": [],
            "discussion_topics": [],
            "quizzes": [],
            "quiz_questions": [],
            "quiz_groups": [],
            "attachments": [],
            "folders": [],
            "rubrics": [],
            "rubric_associations": [],
            # assessment_questions JOINs assessment_question_banks — list the
            # more-specific substring (assessment_questions) first so the
            # first-match-wins matcher returns bank-question rows for the
            # JOIN query and bank rows for the standalone banks query.
            "assessment_questions": [{"id": 511, "assessment_question_bank_id": 51}],
            "assessment_question_banks": [{"id": 51, "title": "Algebra Bank"}],
            "assignments": [{"id": 10, "name": "HW1"}],
            "courses": [{"id": 101, "name": "Test"}],
        }
    )
    bundle = fetch_course_pipelined(conn, "canvas", "101")
    assert isinstance(bundle, CourseBundle)
    assert bundle.course == {"id": 101, "name": "Test"}
    assert len(bundle.pages) == 2
    assert bundle.assignments == [{"id": 10, "name": "HW1"}]
    # enrollment_term unwrapped from list-of-rows to scalar dict.
    assert bundle.enrollment_term == {"id": 5, "name": "Fall"}
    # wiki uses the same scalar-row mechanism.
    assert bundle.wiki == {"id": 7, "front_page_url": "home"}
    # Banks + bank questions land on their bundle fields.
    assert bundle.assessment_question_banks == [{"id": 51, "title": "Algebra Bank"}]
    assert bundle.assessment_questions == [{"id": 511, "assessment_question_bank_id": 51}]
    assert conn.pipeline_entered == 1
    # 1 cursor for COURSE_SQL + 25 inside the pipeline (incl. wiki + banks +
    # bank questions + AssessmentQuestion-context attachments).
    assert len(conn.cursors_made) == 26


def test_pipelined_fetch_rejects_unsafe_schema():
    conn = _StubConnection({"courses": [{"id": 1}]})
    with pytest.raises(ValueError):
        fetch_course_pipelined(conn, "canvas; DROP TABLE x", "1")


def test_quiz_questions_sql_keeps_null_workflow_state():
    # CD2's quiz_questions.workflow_state is NULL for the majority of rows;
    # plain `!= 'deleted'` would silently drop them all because NULL != 'deleted'
    # is NULL (not TRUE). We rely on `IS DISTINCT FROM` here. Regression for the
    # bug where every quiz appeared as "No questions." in the HTML export.
    assert "IS DISTINCT FROM 'deleted'" in QUIZ_QUESTIONS_SQL
    # aq.workflow_state has the same NULL-prone pattern; banks always have a
    # workflow_state so they can stay on plain `!=`.
    assert "aq.workflow_state IS DISTINCT FROM 'deleted'" in ASSESSMENT_QUESTIONS_SQL


def test_assessment_question_banks_sql_filters_to_course_context():
    # Account-scoped banks are documented as out of scope: their ownership
    # wouldn't translate when restoring a single course.
    from canvas_export.queries import ASSESSMENT_QUESTION_BANKS_SQL

    assert "context_type = 'Course'" in ASSESSMENT_QUESTION_BANKS_SQL
    assert "%(course_id)s" in ASSESSMENT_QUESTION_BANKS_SQL
