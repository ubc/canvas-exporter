"""Failure-logging behaviour for large multi-course runs.

The CLI must (a) keep going past per-course failures, (b) write a JSONL
``FAILED/failures.log`` with full diagnostics, and (c) drop a per-course
``FAILED/<course_id>/diagnostic.json`` for easy debugging.
"""

from __future__ import annotations

import json
from pathlib import Path

from canvas_export import orchestrator
from canvas_export.cli import (
    _clear_prior_failure_dir,
    _failed_dir,
    _record_failures,
)
from canvas_export.orchestrator import (
    CourseResult,
    FailureDetail,
    emit_from_bundle,
    export_course_full,
)


def test_record_failures_writes_jsonl_and_diagnostic(tmp_path: Path) -> None:
    result = CourseResult(
        course_id="42",
        status="PARTIAL",
        counts={"pages": 7},
        elapsed_s=1.5,
        error="mbz: boom",
        format_results={"html": "OK", "mbz": "FAILED"},
        failures=[
            FailureDetail(
                phase="emit",
                format="mbz",
                error_type="RuntimeError",
                error_message="boom",
                traceback="Traceback (most recent call last):\n  RuntimeError: boom\n",
            )
        ],
    )

    _record_failures(tmp_path, result)

    log_path = _failed_dir(tmp_path) / "failures.log"
    assert log_path.exists()
    rows = [json.loads(ln) for ln in log_path.read_text().splitlines()]
    assert len(rows) == 1
    row = rows[0]
    assert row["course_id"] == "42"
    assert row["status"] == "PARTIAL"
    assert row["phase"] == "emit"
    assert row["format"] == "mbz"
    assert row["error_type"] == "RuntimeError"
    assert "RuntimeError: boom" in row["traceback"]
    assert row["counts"] == {"pages": 7}
    assert row["format_results"] == {"html": "OK", "mbz": "FAILED"}

    diag_path = _failed_dir(tmp_path) / "42" / "diagnostic.json"
    assert diag_path.exists()
    diag = json.loads(diag_path.read_text())
    assert diag["course_id"] == "42"
    assert diag["status"] == "PARTIAL"
    assert diag["error"] == "mbz: boom"
    assert len(diag["failures"]) == 1
    assert diag["failures"][0]["format"] == "mbz"


def test_record_failures_appends_one_line_per_failure(tmp_path: Path) -> None:
    """A course with multiple failed formats should produce one JSONL line each."""
    result = CourseResult(
        course_id="99",
        status="FAILED",
        format_results={"html": "FAILED", "mbz": "FAILED"},
        failures=[
            FailureDetail(
                phase="emit",
                format="html",
                error_type="ValueError",
                error_message="bad",
                traceback="tb-html",
            ),
            FailureDetail(
                phase="emit",
                format="mbz",
                error_type="ValueError",
                error_message="bad",
                traceback="tb-mbz",
            ),
        ],
    )

    _record_failures(tmp_path, result)

    log_path = _failed_dir(tmp_path) / "failures.log"
    rows = [json.loads(ln) for ln in log_path.read_text().splitlines()]
    formats = sorted(r["format"] for r in rows)
    assert formats == ["html", "mbz"]


def test_record_failures_appends_across_calls(tmp_path: Path) -> None:
    """failures.log must accumulate over the run, not be rewritten per course."""
    for cid in ("1", "2", "3"):
        _record_failures(
            tmp_path,
            CourseResult(
                course_id=cid,
                status="FAILED",
                failures=[
                    FailureDetail(
                        phase="fetch",
                        error_type="ConnectionError",
                        error_message=f"oops {cid}",
                        traceback=f"tb-{cid}",
                    )
                ],
            ),
        )

    log_path = _failed_dir(tmp_path) / "failures.log"
    rows = [json.loads(ln) for ln in log_path.read_text().splitlines()]
    assert [r["course_id"] for r in rows] == ["1", "2", "3"]


def test_record_failures_skips_clean_results(tmp_path: Path) -> None:
    _record_failures(
        tmp_path,
        CourseResult(course_id="1", status="OK", format_results={"html": "OK"}),
    )
    assert not _failed_dir(tmp_path).exists()


def test_emit_from_bundle_captures_traceback_on_emit_failure(
    tmp_path: Path, fixture_bundle, monkeypatch
) -> None:
    """The orchestrator must populate CourseResult.failures with a real traceback."""

    def _explode(*_args, **_kwargs):
        raise RuntimeError("mbz boom")

    monkeypatch.setattr(orchestrator, "build_moodle_backup", _explode)

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["html", "mbz"],
    )

    assert result.status == "PARTIAL"
    assert len(result.failures) == 1
    fd = result.failures[0]
    assert fd.phase == "emit"
    assert fd.format == "mbz"
    assert fd.error_type == "RuntimeError"
    assert "mbz boom" in fd.error_message
    assert "Traceback" in fd.traceback
    assert "mbz boom" in fd.traceback


def test_export_course_full_captures_traceback_on_fetch_failure(tmp_path: Path) -> None:
    """A Postgres fetch failure surfaces as phase='fetch' in CourseResult.failures.

    Drives ``export_course_full`` with a pool whose fetch_fn explodes; emit
    never runs because there's no bundle.
    """
    import contextlib as _ctx

    class _ExplodingConn:
        pass

    class _ExplodingPool:
        @_ctx.contextmanager
        def connection(self):
            yield _ExplodingConn()

    def _explode(conn, db, course_id):  # noqa: ANN001
        raise ConnectionError("postgres unreachable")

    # Pre-stage imscc + NQ sidecar so the Canvas step is auto-skipped; only
    # the Postgres fetch is exercised here.
    staging = tmp_path / "_staging"
    staging.mkdir(parents=True, exist_ok=True)
    (staging / "101.imscc").write_bytes(b"x")
    (staging / "101-new-quizzes.json.gz").write_bytes(b"x")

    result = export_course_full(
        "101",
        tmp_path / "101",
        staging,
        export_formats=["html"],
        refresh=frozenset({"bundle"}),
        regen_output=False,
        canvas_factory=None,
        canvas_cfg=None,
        pg_pool=_ExplodingPool(),
        pg_schema="canvas",
        pg_fetch_fn=_explode,
    )

    assert result.status == "FAILED"
    assert len(result.failures) == 1
    fd = result.failures[0]
    assert fd.phase == "fetch"
    assert fd.format is None
    assert fd.error_type == "ConnectionError"
    assert "postgres unreachable" in fd.traceback


def test_run_canvas_step_captures_traceback_on_canvas_failure(tmp_path: Path) -> None:
    """A ContentExportError surfaces as phase='canvas_api' in CourseResult.failures."""
    from canvas_export import orchestrator as _orch
    from canvas_export.canvas_api.content_export import ContentExportError
    from canvas_export.config import CanvasApiConfig

    def _explode(canvas, course_id, target, cfg):  # noqa: ANN001
        raise ContentExportError("canvas timeout")

    # Patch the real export_course call inside _run_canvas_step.
    import pytest as _pytest

    mp = _pytest.MonkeyPatch()
    try:
        mp.setattr(_orch, "export_course", _explode)
        cfg = CanvasApiConfig(
            base_url="https://canvas.test",
            token="fake",
            poll_interval_s=1.0,
            poll_timeout_s=60.0,
            lti_wait_timeout_s=30.0,
            retry_excluding_new_quizzes_on_lti_wait=False,
            export_type="common_cartridge",
            include_new_quizzes_via_api=False,
        )
        tmp_path.mkdir(parents=True, exist_ok=True)
        result = _orch.run_canvas_step(
            object(),
            "101",
            tmp_path,
            cfg,
            fetch_imscc=True,
            fetch_nq=False,
            dry_run=False,
        )
    finally:
        mp.undo()

    assert result.status == "FAILED"
    assert len(result.failures) == 1
    fd = result.failures[0]
    assert fd.phase == "canvas_api"
    assert fd.error_type == "ContentExportError"
    assert "canvas timeout" in fd.traceback


# --- restart / cleanup -----------------------------------------------------


def _failure(phase: str, error_type: str, error_message: str) -> FailureDetail:
    return FailureDetail(
        phase=phase,
        error_type=error_type,
        error_message=error_message,
        traceback="",
    )


def test_clear_prior_failure_dir_removes_stale_diagnostic(tmp_path: Path) -> None:
    """A course that recovers on retry must have its FAILED/<cid>/ dir removed."""
    _record_failures(
        tmp_path,
        CourseResult(
            course_id="55",
            status="FAILED",
            failures=[_failure("fetch", "ConnectionError", "transient")],
        ),
    )
    diag = _failed_dir(tmp_path) / "55" / "diagnostic.json"
    assert diag.exists()

    _clear_prior_failure_dir(tmp_path, "55")
    assert not (_failed_dir(tmp_path) / "55").exists()
    # failures.log is append-only history and must not be touched
    assert (_failed_dir(tmp_path) / "failures.log").exists()


def test_clear_prior_failure_dir_no_op_when_absent(tmp_path: Path) -> None:
    """Clean run with no prior failure must not error when the dir doesn't exist."""
    _clear_prior_failure_dir(tmp_path, "404")  # must not raise


def test_partial_folder_triggers_full_rebuild(tmp_path: Path, fixture_bundle) -> None:
    """Restart contract: a folder missing any expected artefact is re-emitted
    in full. Per-format incremental skip was retired with the move to
    per-course tmp-dir + atomic-rename publishing — the only resume
    granularity now is "folder complete vs. not"."""

    # Simulate a prior PARTIAL run: html succeeded, mbz did not.
    (tmp_path / "101-html.zip").write_bytes(b"prior html output")

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["html", "mbz"],
    )

    assert result.format_results == {"html": "OK", "mbz": "OK"}
    # html was rebuilt (different bytes than the stale prior version).
    assert (tmp_path / "101-html.zip").read_bytes() != b"prior html output"
    assert (tmp_path / "101.mbz").exists()
