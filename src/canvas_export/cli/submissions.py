"""``canvas-exporter submissions`` — Canvas REST student-data export.

Companion subcommand to ``canvas-exporter pipeline``. Pulls per-course CSVs
(grades, comments, rubric scores, attachments, classic-quiz responses,
discussion topics/entries, peer reviews, group membership), plus binary
attachments and SpeedGrader-annotated PDFs.

Wraps :func:`canvas_export.submissions.export_course_submissions` so the run
loop, audit log, and shutdown handling are shared with the pipeline command.
"""

from __future__ import annotations

import csv as _csv
import logging
import os
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import click

from canvas_export.canvas_api.rest_client import CanvasClient
from canvas_export.logging_setup import configure_logging
from canvas_export.orchestrator import CourseResult, FailureDetail
from canvas_export.submissions.config import SubmissionsConfig
from canvas_export.submissions.downloader import write_json_atomic
from canvas_export.submissions.orchestrator import (
    export_course_submissions,
    resolve_courses,
)

from ._common import parse_course_ids, parse_course_mapping
from ._failures import _write_audit_log
from ._runners import run_courses

log = logging.getLogger(__name__)

_RUN_LOG_DIR = Path("run_logs")
_RUN_LOG_FILE = "course_runs.csv"
_RUN_LOG_FIELDS = [
    "run_timestamp", "mode", "course_id", "course_name", "course_identifier",
    "status", "reason", "elapsed_sec",
    "assignments", "submissions", "discussions",
    "classic_quizzes", "new_quizzes_assignments", "peer_reviews",
    "group_memberships", "gradebook_rows",
    "downloads_downloaded", "downloads_skipped", "downloads_failed", "downloads_dry",
]


def _run_log_row(run_ts: str, mode: str, stats: dict) -> dict:
    dl = stats.get("downloads") or {}
    if stats.get("skipped"):
        status = "skipped"
    elif stats.get("failed"):
        status = "failed"
    else:
        status = "processed"
    return {
        "run_timestamp": run_ts,
        "mode": mode,
        "course_id": stats.get("course_id", ""),
        "course_name": stats.get("course_name", ""),
        "course_identifier": stats.get("course_identifier", ""),
        "status": status,
        "reason": stats.get("reason", ""),
        "elapsed_sec": stats.get("elapsed_sec", ""),
        "assignments": stats.get("assignments", ""),
        "submissions": stats.get("submissions", ""),
        "discussions": stats.get("discussions", ""),
        "classic_quizzes": stats.get("classic_quizzes", ""),
        "new_quizzes_assignments": stats.get("new_quizzes_assignments", ""),
        "peer_reviews": stats.get("peer_reviews", ""),
        "group_memberships": stats.get("group_memberships", ""),
        "gradebook_rows": stats.get("gradebook_rows", ""),
        "downloads_downloaded": dl.get("downloaded", ""),
        "downloads_skipped": dl.get("skipped", ""),
        "downloads_failed": dl.get("failed", ""),
        "downloads_dry": dl.get("dry", ""),
    }


def _append_run_log(run_ts: str, mode: str, results: list[dict]) -> Path:
    _RUN_LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = _RUN_LOG_DIR / _RUN_LOG_FILE
    is_new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = _csv.DictWriter(f, fieldnames=_RUN_LOG_FIELDS)
        if is_new:
            writer.writeheader()
        for r in results:
            writer.writerow(_run_log_row(run_ts, mode, r))
    return path


def _split_ids(values: tuple[str, ...]) -> list[int]:
    out: list[int] = []
    for v in values:
        for piece in str(v).replace(",", " ").split():
            piece = piece.strip()
            if not piece:
                continue
            try:
                out.append(int(piece))
            except ValueError:
                log.warning("ignoring non-integer course id: %s", piece)
    return out


def _course_result_from_stats(stats: dict, started: float) -> CourseResult:
    """Convert a submissions stats dict to the run-loop's CourseResult shape."""
    course_id = str(stats.get("course_id") or "")
    elapsed = float(stats.get("elapsed_sec") or (time.monotonic() - started))
    status = "SKIP_EXISTS" if stats.get("skipped") else "OK"
    dl = stats.get("downloads") or {}
    if dl.get("failed") or stats.get("quiz_fetches_failed"):
        status = "PARTIAL"
    counts = {
        k: v for k, v in {
            "assignments": stats.get("assignments"),
            "submissions": stats.get("submissions"),
            "discussions": stats.get("discussions"),
            "classic_quizzes": stats.get("classic_quizzes"),
            "new_quizzes": stats.get("new_quizzes_assignments"),
            "peer_reviews": stats.get("peer_reviews"),
            "group_memberships": stats.get("group_memberships"),
            "gradebook_rows": stats.get("gradebook_rows"),
            "downloads_downloaded": dl.get("downloaded"),
            "downloads_skipped": dl.get("skipped"),
            "downloads_failed": dl.get("failed"),
            "quiz_fetches_failed": stats.get("quiz_fetches_failed"),
        }.items() if isinstance(v, int)
    }
    return CourseResult(
        course_id=course_id,
        status=status,
        counts=counts,
        elapsed_s=elapsed,
        error=stats.get("reason") if status == "SKIP_EXISTS" else None,
    )


@click.command(name="submissions")
@click.option(
    "--course-id", "course_id_raw",
    multiple=True,
    help="Canvas course id. Repeatable; comma-separated values allowed.",
)
@click.option(
    "--course-ids-file",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="File of Canvas course IDs (CSV or one-per-line, # comments OK).",
)
@click.option(
    "--course-mapping",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help=(
        "CSV with 'id' and 'course_identifier' columns. The identifier is "
        "used verbatim as the per-course output folder name "
        "(<out-dir>/<course_identifier>/)."
    ),
)
@click.option("--account-id", default=None, type=int,
              help="Account id (with --term-id, lists all courses in a term).")
@click.option("--term-id", default=None, type=int,
              help="Enrollment term id (use with --account-id).")
@click.option("--all-my-courses", is_flag=True, default=False,
              help="Pull every course returned by GET /api/v1/courses.")
@click.option("--assignments/--no-assignments", default=True)
@click.option("--discussions/--no-discussions", default=True)
@click.option("--classic-quizzes/--no-classic-quizzes", default=True)
@click.option("--new-quizzes/--no-new-quizzes", default=True)
@click.option("--peer-reviews/--no-peer-reviews", default=True)
@click.option("--groups/--no-groups", default=True)
@click.option("--gradebook/--no-gradebook", default=True,
              help="Wide-format instructor-style gradebook.csv.")
@click.option("--quiz-reports/--no-quiz-reports", default=True,
              help="Per-quiz Student Analysis CSV from Canvas Reports API.")
@click.option("--nq-lti-analysis/--no-nq-lti-analysis", default=True,
              help="New Quizzes Student Analysis CSV via headless LTI launch.")
@click.option("--annotated-pdfs/--no-annotated-pdfs", default=True,
              help="Download SpeedGrader/DocViewer annotated PDFs alongside originals.")
@click.option("--include-announcements", is_flag=True, default=False)
@click.option("--latest-only", is_flag=True, default=False,
              help="Only the latest submission version per student.")
@click.option("--exclude-ext", default="",
              help="Comma-separated extensions to skip, e.g. .mp4,.mov")
@click.option("--since", default=None,
              help="YYYY-MM-DD — skip submissions before this date.")
@click.option("--out-dir", default=Path("submissions"),
              type=click.Path(file_okay=False, path_type=Path),
              show_default=True,
              help="Output directory (per-course folders land here).")
@click.option("--resume/--no-resume", default=True)
@click.option(
    "--force/--no-force", default=False,
    help=(
        "If a course's output folder exists: --force wipes and re-downloads; "
        "otherwise the course is skipped."
    ),
)
@click.option("--course-parallelism", default=4, type=click.IntRange(min=1),
              show_default=True,
              help="How many courses to process concurrently.")
@click.option("--download-workers", default=16, type=click.IntRange(min=1),
              show_default=True,
              help="File-download thread count per course.")
@click.option("--max-retries", default=5, type=click.IntRange(min=0),
              show_default=True,
              help="Per-request HTTP retry count (429 / 5xx / connection errors).")
@click.option("--dry-run", is_flag=True, default=False,
              help="Plan only; log what would happen; produce no files.")
@click.option("-v", "--verbose", is_flag=True, default=False)
@click.option("-q", "--quiet", is_flag=True, default=False)
@click.option("--api-url", envvar="CANVAS_API_URL", default=None,
              help="Canvas instance URL; read from CANVAS_API_URL if unset.")
@click.option("--api-token", envvar="CANVAS_API_TOKEN", default=None,
              help="Canvas access token; read from CANVAS_API_TOKEN if unset.")
@click.option("--audit-log", default=None,
              type=click.Path(dir_okay=False, path_type=Path),
              help="Optional JSONL file: one CourseResult record per course.")
def submissions_cmd(
    course_id_raw: tuple[str, ...],
    course_ids_file: Path | None,
    course_mapping: Path | None,
    account_id: int | None,
    term_id: int | None,
    all_my_courses: bool,
    assignments: bool,
    discussions: bool,
    classic_quizzes: bool,
    new_quizzes: bool,
    peer_reviews: bool,
    groups: bool,
    gradebook: bool,
    quiz_reports: bool,
    nq_lti_analysis: bool,
    annotated_pdfs: bool,
    include_announcements: bool,
    latest_only: bool,
    exclude_ext: str,
    since: str | None,
    out_dir: Path,
    resume: bool,
    force: bool,
    course_parallelism: int,
    download_workers: int,
    max_retries: int,
    dry_run: bool,
    verbose: bool,
    quiet: bool,
    api_url: str | None,
    api_token: str | None,
    audit_log: Path | None,
) -> None:
    """Download student submissions, grades, comments, rubrics, discussions, and quizzes.

    \b
    Each worker runs one course end-to-end. Per-course output lands in
    ``<out-dir>/<safe_name>_<course_id>/`` (or
    ``<out-dir>/<course_identifier>/`` if --course-mapping supplies an
    identifier for that id). Folder names intentionally differ from
    ``canvas-exporter pipeline`` — these two subcommands write different
    layouts and should not share a root.

    Required: CANVAS_API_URL and CANVAS_API_TOKEN (env or --api-url /
    --api-token). CANVAS_API_KEY is honoured as a legacy alias.
    """
    level = "WARNING" if quiet else ("DEBUG" if verbose else "INFO")
    configure_logging(level)
    dotenv_path = os.environ.pop("_CANVAS_EXPORT_DOTENV_LOADED_FROM", None)
    if dotenv_path:
        log.info("loaded environment from %s", dotenv_path)

    if not api_token:
        api_token = os.environ.get("CANVAS_API_KEY")
    if not api_url or not api_token:
        click.echo(
            "error: CANVAS_API_URL and CANVAS_API_TOKEN must be set "
            "(env, .env, or --api-url / --api-token).",
            err=True,
        )
        sys.exit(2)

    ids: list[int] = _split_ids(course_id_raw)
    if course_ids_file:
        ids.extend(int(c) for c in parse_course_ids(course_ids_file) if c.isdigit())

    course_identifiers: dict[int, str] = {}
    if course_mapping:
        for cid, ident in parse_course_mapping(course_mapping):
            ids.append(cid)
            if ident:
                course_identifiers[cid] = ident

    legacy = os.environ.get("CANVAS_COURSE_ID")
    if legacy:
        ids.extend(_split_ids((legacy,)))

    if not ids and account_id is None and not all_my_courses:
        click.echo(
            "no courses selected — pass --course-id / --course-ids-file / "
            "--course-mapping / --account-id+--term-id / --all-my-courses.",
            err=True,
        )
        sys.exit(2)

    excluded = {e.strip().lower() for e in exclude_ext.split(",") if e.strip()}
    excluded = {e if e.startswith(".") else "." + e for e in excluded}

    settings = SubmissionsConfig(
        api_url=api_url, api_token=api_token,
        course_ids=ids, course_identifiers=course_identifiers,
        account_id=account_id, term_id=term_id, all_my_courses=all_my_courses,
        do_assignments=assignments, do_discussions=discussions,
        do_classic_quizzes=classic_quizzes, do_new_quizzes=new_quizzes,
        do_peer_reviews=peer_reviews, do_groups=groups,
        do_gradebook=gradebook, do_quiz_reports=quiz_reports,
        do_nq_lti_analysis=nq_lti_analysis,
        do_annotated_pdfs=annotated_pdfs,
        include_announcements=include_announcements,
        latest_only=latest_only, excluded_extensions=excluded, since=since,
        out_dir=out_dir, resume=resume, force=force,
        download_workers=download_workers, course_parallelism=course_parallelism,
        max_retries=max_retries,
        dry_run=dry_run, verbose=verbose, quiet=quiet,
    )

    pool_size = min(512, max(64, course_parallelism * (download_workers + 8)))
    client = CanvasClient(
        settings.normalized_api_url(), api_token,
        max_retries=max_retries, pool_size=pool_size,
    )
    courses = resolve_courses(client, settings)
    if not courses:
        click.echo("no accessible courses matched the selection.", err=True)
        sys.exit(2)

    log.info(
        "submissions: %d course(s) → %s "
        "(course-parallelism=%d, download-workers=%d)",
        len(courses), out_dir, course_parallelism, download_workers,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    course_id_strs = [str(c["id"]) for c in courses]
    courses_by_id = {str(c["id"]): c for c in courses}
    stats_by_id: dict[str, dict] = {}

    def _do_one(cid: str) -> CourseResult:
        started = time.monotonic()
        course = courses_by_id[cid]
        try:
            stats = export_course_submissions(client, settings, course)
        except Exception as exc:
            elapsed = time.monotonic() - started
            stats_by_id[cid] = {
                "course_id": course.get("id"),
                "course_name": course.get("name"),
                "course_identifier": course.get("_export_identifier") or "",
                "failed": True,
                "reason": repr(exc),
                "elapsed_sec": round(elapsed, 2),
            }
            return CourseResult(
                course_id=cid,
                status="FAILED",
                elapsed_s=elapsed,
                error=str(exc),
                failures=[
                    FailureDetail(
                        phase="worker",
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                        traceback=traceback.format_exc(),
                    )
                ],
            )
        stats_by_id[cid] = stats
        return _course_result_from_stats(stats, started)

    run_started = time.monotonic()
    results = run_courses(course_id_strs, out_dir, course_parallelism, _do_one)

    # summary.json mirrors canvas-dl's existing format so users with tooling
    # pointing at it keep working.
    elapsed = round(time.monotonic() - run_started, 2)
    summary_results = [stats_by_id.get(cid, {"course_id": cid}) for cid in course_id_strs]
    summary = {"elapsed_sec": elapsed, "courses": summary_results}
    summary_path = out_dir / "summary.json"
    write_json_atomic(summary_path, summary)

    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    mode = "dry_run" if dry_run else "live"
    run_log_path = _append_run_log(run_ts, mode, summary_results)

    _write_audit_log(audit_log, results)

    click.echo(
        f"done in {elapsed}s — summary at {summary_path}, "
        f"run log ({mode}) appended to {run_log_path}"
    )

    failed = sum(1 for r in results if r.status in ("FAILED", "PARTIAL"))
    if failed:
        sys.exit(1)
