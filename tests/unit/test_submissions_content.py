"""What ends up on disk for links, recordings and classic quizzes.

These run the real assignment, quiz and gradebook exporters against a stand-in for
Canvas, through ``export_course_submissions``.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from canvas_export.canvas_api.rest_client import CanvasError
from canvas_export.cli.submissions import _course_result_from_stats
from canvas_export.submissions.config import SubmissionsConfig
from canvas_export.submissions.orchestrator import export_course_submissions
from canvas_export.submissions.paths import course_dir

COURSE = {"id": 1, "name": "C"}
USER = {"id": 7, "name": "Ada", "sortable_name": "L, Ada"}
WHEN = "2026-01-02T03:04:05Z"


class _Response:
    status_code = 200

    def __init__(self, content_type: str):
        self.headers = {"Content-Type": content_type}

    def iter_content(self, chunk_size):
        yield b"bytes"


class _Canvas:
    def __init__(self):
        self.submissions: list[dict] = []
        self.quizzes: list[dict] = []
        self.attempts: list[dict] = []
        self.questions: list[dict] | CanvasError = []
        self.content_type = "video/mp4"

    def bulk_course_submissions(self, course_id):
        yield from self.submissions

    def list_course_assignments(self, course_id):
        seen = {s["assignment"]["id"]: s["assignment"] for s in self.submissions}
        yield from seen.values()

    def list_course_sections(self, course_id):
        return []

    def list_course_enrollments(self, course_id):
        return [{"user_id": 7, "user": USER}]

    def list_quizzes(self, course_id):
        yield from self.quizzes

    def list_quiz_submissions(self, course_id, quiz_id):
        yield from self.attempts

    def list_quiz_submission_questions(self, qs_id):
        if isinstance(self.questions, CanvasError):
            raise self.questions
        return self.questions

    def request(self, method, url, **kwargs):
        return _Response(self.content_type)


@pytest.fixture
def canvas():
    return _Canvas()


def _export(canvas, out_dir: Path, **overrides) -> tuple[dict, Path]:
    flags = dict(
        do_groups=False, do_peer_reviews=False, do_discussions=False,
        do_new_quizzes=False, do_quiz_reports=False, do_annotated_pdfs=False,
    )
    cfg = SubmissionsConfig(
        api_url="https://canvas.example.com", api_token="t", out_dir=out_dir,
        download_workers=1, **(flags | overrides),
    )
    return export_course_submissions(canvas, cfg, COURSE), course_dir(out_dir, COURSE)


def _rows(root: Path, name: str) -> list[dict]:
    with (root / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _submission(kind: str, *, user: dict = USER, **fields) -> dict:
    return {
        "id": 50, "user_id": user["id"], "user": user, "attempt": 1, "submitted_at": WHEN,
        "submission_type": kind, "workflow_state": "submitted",
        "assignment": {"id": 3, "name": "A", "submission_types": [kind]},
    } | fields


RECORDING = {
    "media_id": "m-1", "media_type": "video", "content-type": "video/mp4",
    "display_name": None, "url": "https://canvas.example.com/media",
}


# --- links -------------------------------------------------------------------


def test_a_submitted_link_is_saved(canvas, tmp_path):
    canvas.submissions = [_submission("online_url", url="https://example.com/essay")]

    _, root = _export(canvas, tmp_path)

    [link] = root.glob("assignments/*/*_link.txt")
    assert link.read_text() == "https://example.com/essay\n"


def test_a_link_handed_in_through_a_tool_is_the_tools_not_canvass(canvas, tmp_path):
    canvas.submissions = [_submission(
        "basic_lti_launch", url="https://canvas.example.com/retrieve?url=x",
        external_tool_url="https://tool.example.com/work/9",
    )]

    _, root = _export(canvas, tmp_path)

    [link] = root.glob("assignments/*/*_link.txt")
    assert link.read_text() == "https://tool.example.com/work/9\n"


def test_a_new_quizs_launch_link_is_not_taken_for_a_submission(canvas, tmp_path):
    sub = _submission("basic_lti_launch", url="https://canvas.example.com/launch")
    sub["assignment"]["is_quiz_lti_assignment"] = True
    canvas.submissions = [sub]

    _, root = _export(canvas, tmp_path)

    assert list(root.rglob("*_link.txt")) == []


# --- recordings --------------------------------------------------------------


def test_a_recording_is_downloaded_and_listed(canvas, tmp_path):
    canvas.submissions = [_submission("media_recording", media_comment=RECORDING)]

    stats, root = _export(canvas, tmp_path)

    [row] = _rows(root, "attachments.csv")
    assert row["attachment_id"] == "m-1"
    assert row["local_path"].endswith(".mp4")
    assert (root / row["local_path"]).read_bytes() == b"bytes"
    assert stats["downloads"]["downloaded"] == 1


def test_a_web_page_in_place_of_a_recording_is_a_failure(canvas, tmp_path):
    canvas.submissions = [_submission("media_recording", media_comment=RECORDING)]
    canvas.content_type = "text/html; charset=utf-8"

    stats, root = _export(canvas, tmp_path)

    assert list(root.rglob("*.mp4")) == []
    assert _course_result_from_stats(stats, 0).status == "PARTIAL"


@pytest.mark.parametrize("fields, pattern", [
    ({"submission_type": "online_url", "url": "https://example.com/g"}, "*_link.txt"),
    ({"submission_type": "media_recording", "media_comment": RECORDING}, "*.mp4"),
])
def test_a_groups_link_or_recording_is_saved_once(canvas, tmp_path, fields, pattern):
    group = {"id": 9, "name": "G"}
    other = {"id": 8, "name": "Bo", "sortable_name": "B, Bo"}
    canvas.submissions = [
        _submission("x", user=user, group=group) | fields for user in (USER, other)
    ]

    _, root = _export(canvas, tmp_path)

    assert len(list(root.rglob(pattern))) == 1
    if "media_comment" in fields:
        assert {r["user_id"] for r in _rows(root, "attachments.csv")} == {"7", "8"}


# --- classic quizzes ---------------------------------------------------------


@pytest.fixture
def quiz(canvas):
    """A quiz taken twice: 10, which Canvas keeps, and then 4."""
    sub = _submission("online_quiz", score=10.0, grade="10", workflow_state="graded")
    canvas.submissions = [sub]
    canvas.quizzes = [{"id": 30, "title": "Q", "assignment_id": 3}]
    canvas.attempts = [
        {"id": 60, "user_id": 7, "attempt": 2, "score": 4.0, "kept_score": 10.0},
    ]
    canvas.questions = [{"id": 1, "correct": True, "points_possible": 1, "answer": "x"}]
    return canvas


def test_a_graded_quiz_has_one_row_with_the_grade_canvas_counts(quiz, tmp_path):
    _, root = _export(quiz, tmp_path)

    [row] = _rows(root, "grades.csv")
    assert (row["assignment_type"], row["assignment_id"], row["score"]) == (
        "classic_quiz", "3", "10.0",
    )
    [ada] = [r for r in _rows(root, "gradebook.csv") if r["ID"] == "7"]
    assert ada["A (3)"] == "10"


def test_a_quiz_exported_without_assignments_has_its_kept_score(quiz, tmp_path):
    _, root = _export(quiz, tmp_path, do_assignments=False)

    [row] = _rows(root, "grades.csv")
    assert (row["assignment_type"], row["score"]) == ("classic_quiz", "10.0")


def test_an_ungraded_quiz_is_kept_though_its_id_is_an_assignments(quiz, tmp_path):
    quiz.quizzes = [{"id": 3, "title": "Practice", "assignment_id": None}]

    _, root = _export(quiz, tmp_path)

    assert [r["assignment_name"] for r in _rows(root, "grades.csv")] == ["A", "Practice"]


def test_answers_that_cannot_be_fetched_leave_the_course_partial(quiz, tmp_path):
    quiz.questions = CanvasError(500, "https://canvas.example.com/q", "down")

    stats, root = _export(quiz, tmp_path)

    assert stats["quiz_fetches_failed"] == 1
    assert _course_result_from_stats(stats, 0).status == "PARTIAL"
    assert "attempt 60 at quiz 30" in (root / "failed.log").read_text()
    assert "quiz_attempt" not in (root / "manifest.jsonl").read_text()


def test_attempts_that_cannot_be_listed_leave_the_course_partial(quiz, tmp_path, monkeypatch):
    def down(course_id, quiz_id):
        raise CanvasError(500, "https://canvas.example.com/s", "down")

    monkeypatch.setattr(quiz, "list_quiz_submissions", down)

    stats, _ = _export(quiz, tmp_path)

    assert _course_result_from_stats(stats, 0).status == "PARTIAL"


def test_a_course_with_nothing_missing_is_ok(quiz, tmp_path):
    stats, root = _export(quiz, tmp_path)

    assert _course_result_from_stats(stats, 0).status == "OK"
    assert len(_rows(root, "classic_quiz_responses.csv")) == 1
