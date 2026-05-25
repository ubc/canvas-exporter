"""Drive Canvas's native Content Exports endpoint.

Flow:
    1. POST /courses/:id/content_exports?export_type=common_cartridge
    2. Poll the returned ContentExport until workflow_state is terminal.
    3. Stream the resulting cartridge to disk.

`canvasapi` handles steps 1–2; step 3 is a plain HTTP GET against the
attachment URL Canvas returns.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

import requests

from canvas_export.config import CanvasApiConfig

log = logging.getLogger(__name__)

TERMINAL_OK = {"exported"}
TERMINAL_FAIL = {"failed"}
LTI_WAIT_STATE = "waiting_for_external_tool"
DOWNLOAD_CHUNK_BYTES = 1024 * 1024

# Canvas internal asset_type names for the `all_<type>` keys in `select`.
# These map to ContentExport#export_object? checks against
# `selected_content["all_#{asset_type}"]` — see canvas-lms
# app/models/content_export.rb. Used by the New-Quizzes-exclusion fallback to
# pull in everything that isn't an assignment.
_ALL_NON_ASSIGNMENT_KEYS: tuple[str, ...] = (
    "all_attachments",  # files
    "all_folders",
    "all_wiki_pages",  # pages
    "all_context_modules",  # modules
    "all_content_tags",  # module items
    "all_quizzes",  # classic quizzes
    "all_discussion_topics",
    "all_announcements",
    "all_calendar_events",
    "all_rubrics",
    "all_assignment_groups",
)

# Transient network failures we retry. SSLError is a ConnectionError subclass;
# ChunkedEncodingError covers mid-stream disconnects during the download.
_RETRYABLE_NETWORK_EXC: tuple[type[BaseException], ...] = (
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
    requests.exceptions.ChunkedEncodingError,
)

T = TypeVar("T")


class ContentExportError(RuntimeError):
    """Raised when Canvas reports a failed export or polling times out."""


class LTIWaitAbandoned(ContentExportError):
    """Raised when an export is abandoned in waiting_for_external_tool.

    Distinguished from generic ContentExportError so callers can opt into a
    fallback (e.g. retry with `select` excluding New Quizzes) without also
    catching unrelated failures like `failed` workflow state.
    """


class CourseNotFoundOnCanvas(LookupError):
    """Raised when the course id does not exist on the Canvas instance."""


@dataclass(frozen=True)
class ExportOutcome:
    """Result of a successful content export.

    `excluded_new_quizzes` is non-zero when the export only succeeded after
    falling back to a `select` that omits Quiz LTI assignments. The cartridge
    is otherwise complete. Callers should treat this as a partial result and
    record it in run output so users know New Quizzes are missing.
    """

    bytes_written: int
    excluded_new_quizzes: int = 0


def _with_network_retry[T](
    op_name: str,
    fn: Callable[[], T],
    cfg: CanvasApiConfig,
) -> T:
    """Call `fn`; on a transient network/SSL/timeout error, retry with
    exponential backoff capped at `cfg.network_retry_backoff_cap_s` per sleep,
    up to `cfg.network_retry_max_attempts` total attempts.
    """
    attempt = 1
    backoff = cfg.network_retry_backoff_initial_s
    while True:
        try:
            return fn()
        except _RETRYABLE_NETWORK_EXC as exc:
            if attempt >= cfg.network_retry_max_attempts:
                log.warning(
                    "%s: network error after %d attempt(s); giving up: %s",
                    op_name,
                    attempt,
                    exc,
                )
                raise
            sleep_s = min(backoff, cfg.network_retry_backoff_cap_s)
            log.info(
                "%s: network error on attempt %d/%d (%s); retrying in %.1fs",
                op_name,
                attempt,
                cfg.network_retry_max_attempts,
                exc,
                sleep_s,
            )
            time.sleep(sleep_s)
            attempt += 1
            backoff *= 2


def export_course(
    canvas: Any,
    course_id: str,
    target: Path,
    cfg: CanvasApiConfig,
) -> ExportOutcome:
    """Export a course via the Canvas Content Exports API; write to `target`.

    Returns an :class:`ExportOutcome` describing the bytes written and any
    fallback applied. Raises `CourseNotFoundOnCanvas` if the course is not
    visible to the token, `ContentExportError` for export-side failures or
    timeouts.

    When `cfg.retry_excluding_new_quizzes_on_lti_wait` is set, an export
    abandoned in `waiting_for_external_tool` is retried once with a `select`
    hash that omits Quiz LTI assignments. New Quizzes won't be in the
    cartridge, but everything else will.
    """
    from canvasapi.exceptions import ResourceDoesNotExist

    try:
        course = _with_network_retry(
            f"course {course_id}: get_course",
            lambda: canvas.get_course(int(course_id)),
            cfg,
        )
    except ResourceDoesNotExist as exc:
        raise CourseNotFoundOnCanvas(course_id) from exc

    try:
        bytes_written = _run_one_export(course, course_id, target, cfg, select=None)
        return ExportOutcome(bytes_written=bytes_written)
    except LTIWaitAbandoned as exc:
        if not cfg.retry_excluding_new_quizzes_on_lti_wait:
            raise
        log.warning(
            "course %s: %s; retrying with New Quizzes excluded",
            course_id,
            exc,
        )

    select, excluded = _select_excluding_new_quizzes(course, course_id, cfg)
    if excluded == 0:
        # Course had no New Quiz LTI assignments; the LTI wait can't be caused
        # by them. Re-raise the original failure rather than silently changing
        # the export shape.
        raise LTIWaitAbandoned(
            f"course {course_id}: stuck in waiting_for_external_tool but no "
            f"Quiz LTI assignments found to exclude; aborting"
        )

    log.info(
        "course %s: retry select excludes %d New Quiz assignment(s)",
        course_id,
        excluded,
    )
    bytes_written = _run_one_export(course, course_id, target, cfg, select=select)
    return ExportOutcome(bytes_written=bytes_written, excluded_new_quizzes=excluded)


def _run_one_export(
    course: Any,
    course_id: str,
    target: Path,
    cfg: CanvasApiConfig,
    *,
    select: dict[str, Any] | None,
) -> int:
    """Drive one full POST/poll/download cycle and return bytes written."""
    kwargs: dict[str, Any] = {
        "export_type": cfg.export_type,
        "skip_notifications": True,
    }
    if select is not None:
        kwargs["select"] = select

    export = _with_network_retry(
        f"course {course_id}: export_content",
        lambda: course.export_content(**kwargs),
        cfg,
    )
    log.info(
        "course %s: started %s export id=%s%s",
        course_id,
        cfg.export_type,
        export.id,
        " (select applied)" if select is not None else "",
    )

    final = _poll_until_done(course, course_id, export.id, cfg)
    attachment = getattr(final, "attachment", None)
    url = attachment.get("url") if isinstance(attachment, dict) else None
    if not url:
        raise ContentExportError(f"course {course_id}: export {final.id} has no attachment url")

    return _download(url, target, cfg)


def _select_excluding_new_quizzes(
    course: Any,
    course_id: str,
    cfg: CanvasApiConfig,
) -> tuple[dict[str, Any], int]:
    """Return a `select` hash that excludes Quiz LTI assignments.

    Lists course assignments, partitions on `is_quiz_lti_assignment`, and
    builds a select that:

    - enumerates non-LTI assignment IDs under `assignments`, so Canvas's
      `prepare_new_quizzes_export` sees no New Quiz IDs and skips the LTI
      wait entirely;
    - sets `all_<asset_type>` for every other content category, so the
      cartridge still contains pages, files, modules, classic quizzes, etc.

    Returns `(select_hash, excluded_count)`. `excluded_count` is the number
    of Quiz LTI assignments dropped — caller uses zero to mean "no NQ found,
    don't bother retrying."
    """
    non_nq_ids: list[int] = []
    excluded = 0
    assignments = _with_network_retry(
        f"course {course_id}: get_assignments",
        lambda: list(course.get_assignments()),
        cfg,
    )
    for a in assignments:
        if getattr(a, "is_quiz_lti_assignment", False):
            excluded += 1
        else:
            non_nq_ids.append(int(a.id))

    if excluded == 0:
        return {}, 0

    select: dict[str, Any] = {"assignments": non_nq_ids}
    for key in _ALL_NON_ASSIGNMENT_KEYS:
        select[key] = 1
    return select, excluded


def _poll_until_done(course: Any, course_id: str, export_id: int, cfg: CanvasApiConfig) -> Any:
    started = time.monotonic()
    deadline = started + cfg.poll_timeout_s
    heartbeat_every_s = 30.0
    last_state: str | None = None
    state_started_at = started
    last_heartbeat = started
    # Mild exponential backoff on the per-poll sleep: ramps 1.5× from
    # poll_interval_s up to poll_interval_cap_s, and resets to the base on
    # every state transition so we still catch the next transition quickly.
    poll_interval_cap = max(cfg.poll_interval_s, cfg.poll_interval_cap_s)
    poll_interval = cfg.poll_interval_s
    while True:
        export = _with_network_retry(
            f"course {course_id}: get_content_export({export_id})",
            lambda: course.get_content_export(export_id),
            cfg,
        )
        state = getattr(export, "workflow_state", None)
        now = time.monotonic()
        elapsed = now - started

        if state in TERMINAL_OK:
            log.info("course %s: export %s ready (%.1fs)", course_id, export_id, elapsed)
            return export
        if state in TERMINAL_FAIL:
            raise ContentExportError(
                f"course {course_id}: export {export_id} failed (state={state})"
            )

        if state != last_state:
            log.info(
                "course %s: export %s state=%s (%.1fs elapsed)",
                course_id,
                export_id,
                state,
                elapsed,
            )
            last_state = state
            state_started_at = now
            last_heartbeat = now
            poll_interval = cfg.poll_interval_s
        elif now - last_heartbeat >= heartbeat_every_s:
            log.info(
                "course %s: export %s still %s (%.1fs elapsed)",
                course_id,
                export_id,
                state,
                elapsed,
            )
            last_heartbeat = now

        # Per-state cap for waiting_for_external_tool: a stuck LTI tool can
        # otherwise pin a worker for the full poll budget. Abandon early so
        # the rest of the batch can make progress.
        if state == LTI_WAIT_STATE:
            time_in_state = now - state_started_at
            if time_in_state >= cfg.lti_wait_timeout_s:
                raise LTIWaitAbandoned(
                    f"course {course_id}: export {export_id} stuck in "
                    f"waiting_for_external_tool for {time_in_state:.1f}s "
                    f"(limit {cfg.lti_wait_timeout_s}s); abandoning"
                )

        if now >= deadline:
            raise ContentExportError(
                f"course {course_id}: export {export_id} did not finish within {cfg.poll_timeout_s}s (last state={state})"
            )
        time.sleep(poll_interval)
        poll_interval = min(poll_interval * 1.5, poll_interval_cap)


def _download(url: str, target: Path, cfg: CanvasApiConfig) -> int:
    return _with_network_retry(
        f"download {target.name}",
        lambda: _download_once(url, target, cfg.token),
        cfg,
    )


def _download_once(url: str, target: Path, token: str) -> int:
    tmp = target.with_suffix(target.suffix + ".tmp")
    headers = {"Authorization": f"Bearer {token}"}
    bytes_written = 0
    try:
        with requests.get(url, headers=headers, stream=True, timeout=60) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in resp.iter_content(chunk_size=DOWNLOAD_CHUNK_BYTES):
                    if chunk:
                        fh.write(chunk)
                        bytes_written += len(chunk)
        os.replace(tmp, target)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return bytes_written
