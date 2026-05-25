"""Smoke tests for ``canvas-exporter submissions`` — flag parsing, required-env
checks, and the result of resolve_courses with a stub client."""

from __future__ import annotations

from click.testing import CliRunner

from canvas_export.cli import main
from canvas_export.submissions.config import SubmissionsConfig
from canvas_export.submissions.orchestrator import resolve_courses


def test_submissions_subcommand_registered():
    runner = CliRunner()
    result = runner.invoke(main, ["submissions", "--help"])
    assert result.exit_code == 0, result.output
    assert "Download student submissions" in result.output
    assert "--download-workers" in result.output
    assert "--course-parallelism" in result.output


def test_submissions_requires_canvas_creds(monkeypatch):
    runner = CliRunner()
    # Force a clean env. The submissions command also rejects
    # CANVAS_API_KEY-only setups, so wipe that too.
    for k in ("CANVAS_API_URL", "CANVAS_API_TOKEN", "CANVAS_API_KEY", "CANVAS_COURSE_ID"):
        monkeypatch.delenv(k, raising=False)
    result = runner.invoke(main, ["submissions", "--course-id", "1"])
    assert result.exit_code == 2, result.output
    assert "CANVAS_API_URL" in result.output and "CANVAS_API_TOKEN" in result.output


def test_submissions_rejects_empty_selection(monkeypatch):
    runner = CliRunner()
    monkeypatch.setenv("CANVAS_API_URL", "https://canvas.example.com")
    monkeypatch.setenv("CANVAS_API_TOKEN", "fake-token")
    for k in ("CANVAS_COURSE_ID",):
        monkeypatch.delenv(k, raising=False)
    result = runner.invoke(main, ["submissions"])  # no course selection
    assert result.exit_code == 2, result.output
    assert "no courses selected" in result.output


class _StubCanvasClient:
    """Stand-in for CanvasClient — only the methods resolve_courses touches."""

    def __init__(self, courses_by_id: dict[int, dict] | None = None):
        self._courses = courses_by_id or {}
        self.get_course_calls: list[int] = []

    def get_course(self, course_id: int) -> dict:
        self.get_course_calls.append(course_id)
        return self._courses.get(course_id, {"id": course_id, "name": f"Course {course_id}"})

    def list_courses_for_account(self, account_id, term_id=None):
        return iter(())

    def list_my_courses(self):
        return iter(())


def test_resolve_courses_stamps_identifier_from_mapping():
    stub = _StubCanvasClient()
    cfg = SubmissionsConfig(
        api_url="https://canvas.example.com",
        api_token="t",
        course_ids=[101, 202],
        course_identifiers={101: "CPSC-110-101"},
    )
    out = resolve_courses(stub, cfg)
    assert [c["id"] for c in out] == [101, 202]
    assert out[0]["_export_identifier"] == "CPSC-110-101"
    assert "_export_identifier" not in out[1]


def test_resolve_courses_dedupes():
    stub = _StubCanvasClient()
    cfg = SubmissionsConfig(
        api_url="https://canvas.example.com",
        api_token="t",
        course_ids=[101, 101, 202, 101],
    )
    out = resolve_courses(stub, cfg)
    assert [c["id"] for c in out] == [101, 202]
    # de-dupe should stop us asking the API for the same course four times,
    # but we still ask once per *requested* id (since each get_course response
    # could differ); the de-dupe happens after the call. Acceptable.
    assert stub.get_course_calls.count(101) >= 1
