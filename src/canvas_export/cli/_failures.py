"""Per-course failure logging and run-level audit logs.

Each command's run-loop calls :func:`_record_failures` from the main thread
after a course finishes (single writer; no lock needed). On a clean OK we
also clear any FAILED/<course_id>/ left from a previous run so the FAILED
tree always reflects current state. failures.log is append-only history.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from canvas_export.orchestrator import CourseResult, FailureDetail


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _failed_dir(out_dir: Path) -> Path:
    return out_dir / "FAILED"


def _clear_prior_failure_dir(out_dir: Path, course_id: str) -> None:
    """Remove FAILED/<course_id>/ left by a previous run, if any.

    Called when a course completes cleanly so the FAILED/ tree reflects only
    currently-failing courses. failures.log is append-only history and is
    not touched here.
    """
    course_dir = _failed_dir(out_dir) / str(course_id)
    if course_dir.exists():
        shutil.rmtree(course_dir, ignore_errors=True)


def _record_failures(out_dir: Path, result: CourseResult) -> None:
    """Persist diagnostics for a failed/partial course.

    - Append one JSONL record per FailureDetail to <out_dir>/FAILED/failures.log.
    - Write the full CourseResult (with tracebacks) to
      <out_dir>/FAILED/<course_id>/diagnostic.json so it can be inspected
      independently of the rolling log.

    The contract is keyed on status, not the failures list: any FAILED or
    PARTIAL result must produce at least one log record so the warning
    pointing users at failures.log never lies. If a producer set the status
    without populating ``failures`` (real bug we want to surface, not hide),
    we synthesize a record from ``result.error`` rather than dropping it.
    """
    if result.status not in ("FAILED", "PARTIAL"):
        return

    failures = result.failures or [
        FailureDetail(
            phase="worker",
            error_type="MissingFailureDetail",
            error_message=result.error
            or f"course ended with status {result.status} but no failure detail was recorded",
            traceback="",
        )
    ]

    fail_root = _failed_dir(out_dir)
    fail_root.mkdir(parents=True, exist_ok=True)
    log_path = fail_root / "failures.log"
    timestamp = _now_iso()

    with log_path.open("a", encoding="utf-8") as fh:
        for fd in failures:
            fh.write(
                json.dumps(
                    {
                        "timestamp_utc": timestamp,
                        "course_id": result.course_id,
                        "status": result.status,
                        "elapsed_s": result.elapsed_s,
                        "counts": result.counts,
                        "format_results": result.format_results,
                        "phase": fd.phase,
                        "format": fd.format,
                        "error_type": fd.error_type,
                        "error_message": fd.error_message,
                        "traceback": fd.traceback,
                    }
                )
                + "\n"
            )

    course_dir = fail_root / str(result.course_id)
    course_dir.mkdir(parents=True, exist_ok=True)
    diagnostic = {
        "timestamp_utc": timestamp,
        "course_id": result.course_id,
        "status": result.status,
        "elapsed_s": result.elapsed_s,
        "counts": result.counts,
        "format_results": result.format_results,
        "error": result.error,
        "failures": [asdict(fd) for fd in failures],
    }
    (course_dir / "diagnostic.json").write_text(
        json.dumps(diagnostic, indent=2) + "\n", encoding="utf-8"
    )


def _write_audit_log(audit_log: Path | None, results: list[CourseResult]) -> None:
    if audit_log is None:
        return
    audit_log.parent.mkdir(parents=True, exist_ok=True)
    with audit_log.open("w", encoding="utf-8") as fh:
        for r in results:
            fh.write(
                json.dumps(
                    {
                        "course_id": r.course_id,
                        "status": r.status,
                        "counts": r.counts,
                        "elapsed_s": r.elapsed_s,
                        "error": r.error,
                        "format_results": r.format_results,
                    }
                )
                + "\n"
            )
