"""Wire-up tests for the submissions per-course orchestrator.

We don't try to exercise the Canvas REST round trips — those are integration
territory. The goal here is to confirm that ``export_course_submissions``
calls the right per-content-type exporter based on the ``SubmissionsConfig``
content flags, returns the expected stats shape, and obeys ``--force`` /
existing-folder semantics.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from canvas_export.submissions.config import SubmissionsConfig
from canvas_export.submissions.orchestrator import export_course_submissions


class _FakeClient:
    """No real network — just an object the exporter stubs can hang off."""


@pytest.fixture
def patched_exporters():
    """Patch every exporter that ``export_course_submissions`` dispatches to.

    Each patch records that it ran by appending to ``called`` and returns a
    plausible-shaped result. The orchestrator should call only those
    matching the SubmissionsConfig flags.
    """
    called: list[str] = []

    def _record(name, ret):
        def _fn(*args, **kwargs):
            called.append(name)
            return ret
        return _fn

    with patch(
        "canvas_export.submissions.orchestrator.export_course_groups",
        side_effect=_record("groups", 0),
    ), patch(
        "canvas_export.submissions.orchestrator.export_course_peer_reviews",
        side_effect=_record("peer_reviews", (0, {})),
    ), patch(
        "canvas_export.submissions.orchestrator.export_course_assignments",
        side_effect=_record("assignments", (0, 0, False)),
    ), patch(
        "canvas_export.submissions.orchestrator.export_course_discussions",
        side_effect=_record("discussions", 0),
    ), patch(
        "canvas_export.submissions.orchestrator.export_course_classic_quizzes",
        side_effect=_record("classic_quizzes", (0, 0, 0, 0)),
    ), patch(
        "canvas_export.submissions.orchestrator.export_course_new_quizzes",
        side_effect=_record("new_quizzes", (0, "ok", 0)),
    ), patch(
        "canvas_export.submissions.orchestrator.export_course_gradebook",
        side_effect=_record("gradebook", 0),
    ):
        yield called


def _cfg(out_dir: Path, **overrides) -> SubmissionsConfig:
    base = dict(
        api_url="https://canvas.example.com",
        api_token="t",
        out_dir=out_dir,
        download_workers=1,
        dry_run=True,
        resume=False,
    )
    base.update(overrides)
    return SubmissionsConfig(**base)


def test_runs_all_exporters_by_default(tmp_path, patched_exporters):
    cfg = _cfg(tmp_path)
    stats = export_course_submissions(_FakeClient(), cfg, {"id": 101, "name": "C"})
    assert set(patched_exporters) == {
        "groups", "peer_reviews", "assignments", "discussions",
        "classic_quizzes", "new_quizzes", "gradebook",
    }
    assert stats["course_id"] == 101
    assert "elapsed_sec" in stats
    assert stats["downloads"] == {"downloaded": 0, "skipped": 0, "failed": 0, "dry": 0}


def test_skips_exporters_when_flags_false(tmp_path, patched_exporters):
    cfg = _cfg(
        tmp_path,
        do_groups=False,
        do_peer_reviews=False,
        do_assignments=False,
        do_discussions=False,
        do_classic_quizzes=False,
        do_new_quizzes=False,
        do_gradebook=False,
    )
    export_course_submissions(_FakeClient(), cfg, {"id": 202, "name": "C"})
    assert patched_exporters == []


def test_gradebook_skipped_when_assignments_off(tmp_path, patched_exporters):
    cfg = _cfg(
        tmp_path,
        do_groups=False,
        do_peer_reviews=False,
        do_assignments=False,  # disables gradebook even though do_gradebook=True
        do_discussions=False,
        do_classic_quizzes=False,
        do_new_quizzes=False,
        do_gradebook=True,
    )
    export_course_submissions(_FakeClient(), cfg, {"id": 303, "name": "C"})
    assert "gradebook" not in patched_exporters


def test_existing_folder_skips_unless_force(tmp_path, patched_exporters):
    cfg = _cfg(tmp_path)
    course = {"id": 404, "name": "Test Course"}
    # Pre-create the per-course directory so the "already exists" branch fires.
    from canvas_export.submissions.paths import course_dir
    target = course_dir(tmp_path, course)
    target.mkdir(parents=True, exist_ok=True)

    stats = export_course_submissions(_FakeClient(), cfg, course)
    assert stats.get("skipped") is True
    assert patched_exporters == []  # short-circuited before any exporter

    cfg_force = _cfg(tmp_path, force=True)
    stats2 = export_course_submissions(_FakeClient(), cfg_force, course)
    assert "skipped" not in stats2
    # With --force, the existing folder is wiped and the full pipeline runs.
    assert "assignments" in patched_exporters


def test_writes_readme_and_course_json(tmp_path, patched_exporters):
    cfg = _cfg(tmp_path)
    course = {"id": 505, "name": "C", "course_code": "SUB-505"}
    export_course_submissions(_FakeClient(), cfg, course)

    from canvas_export.submissions.paths import course_dir
    root = course_dir(tmp_path, course)
    assert (root / "_course.json").exists()
    readme = (root / "README.txt").read_text()
    assert "Canvas Course Submissions Export" in readme
