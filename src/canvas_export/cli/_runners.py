"""Generic per-course run loop shared by every export command.

Each command wraps its own ``do_one(cid)`` worker and hands it to
:func:`run_courses`, which handles serial/parallel dispatch, cooperative
shutdown, progress logging, and per-course failure persistence.
"""

from __future__ import annotations

import logging
import threading
import time
import traceback
from collections.abc import Callable
from concurrent.futures import CancelledError, ThreadPoolExecutor, as_completed
from pathlib import Path

from canvas_export.orchestrator import CourseResult, FailureDetail
from canvas_export.shutdown import shutdown_event

from ._common import course_id_sort_key
from ._failures import _clear_prior_failure_dir, _record_failures
from ._summary import _emit_progress

log = logging.getLogger(__name__)

DoOne = Callable[[str], CourseResult]

# How often the run-level heartbeat prints when no course has completed.
# Short enough that a stuck run gets noticed quickly; long enough that the
# log isn't drowned. With workers=1 we skip the heartbeat — the user knows
# there's exactly one course in flight.
_HEARTBEAT_INTERVAL_S = 30.0


def run_courses(
    course_ids: list[str],
    output_dir: Path,
    workers: int,
    do_one: DoOne,
) -> list[CourseResult]:
    """Execute ``do_one`` for each course id with shared progress/failure plumbing.

    Serial when ``workers <= 1`` so signal-driven shutdown can short-circuit
    cleanly between courses. The parallel branch cancels queued (not yet
    started) futures once shutdown is requested and lets in-flight courses
    finish so their bundle/output isn't half-written.
    """
    results: list[CourseResult] = []
    total = len(course_ids)

    if workers <= 1:
        for cid in course_ids:
            if shutdown_event.is_set():
                break
            r = do_one(cid)
            results.append(r)
            _emit_progress(r, len(results), total)
            _record_failures(output_dir, r)
            if r.status == "OK":
                _clear_prior_failure_dir(output_dir, r.course_id)
        return results

    # Track per-course start times so the heartbeat can show how long each
    # in-flight worker has been running. Updated under ``in_flight_lock`` so
    # the heartbeat thread always sees a consistent snapshot.
    in_flight: dict[str, float] = {}
    in_flight_lock = threading.Lock()
    stop_heartbeat = threading.Event()

    # Parallel: workers picked up by the executor after shutdown_event flips
    # bail out via CancelledError so we don't spend their slot on doomed work.
    def _guarded(cid: str) -> CourseResult:
        if shutdown_event.is_set():
            raise CancelledError()
        with in_flight_lock:
            in_flight[cid] = time.monotonic()
        try:
            return do_one(cid)
        finally:
            with in_flight_lock:
                in_flight.pop(cid, None)

    def _heartbeat_loop() -> None:
        """Emit a run-level progress line every ``_HEARTBEAT_INTERVAL_S``.

        The per-course completion log (``[N/M] course X -> OK``) already
        covers finished work; this fills the gap for long-running courses
        (slow Canvas Content Exports, big mbz builds) so users can see the
        run is still alive and which courses are taking time.
        """
        while not stop_heartbeat.wait(_HEARTBEAT_INTERVAL_S):
            with in_flight_lock:
                snapshot = sorted(in_flight.items(), key=lambda kv: kv[1])
            done = len(results)
            now = time.monotonic()
            if not snapshot:
                # Nothing in flight (idle between submit waves, or run done).
                continue
            running_desc = ", ".join(f"{cid} ({now - t:.0f}s)" for cid, t in snapshot[:5])
            if len(snapshot) > 5:
                running_desc += f", +{len(snapshot) - 5} more"
            oldest_age = now - snapshot[0][1]
            log.info(
                "progress: %d/%d done · %d in flight (oldest %.0fs): %s",
                done,
                total,
                len(snapshot),
                oldest_age,
                running_desc,
            )

    heartbeat_thread = threading.Thread(target=_heartbeat_loop, name="run-heartbeat", daemon=True)
    heartbeat_thread.start()

    try:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(_guarded, cid): cid for cid in course_ids}
            for fut in as_completed(futures):
                cid = futures[fut]
                if fut.cancelled():
                    continue
                try:
                    r = fut.result()
                except CancelledError:
                    continue
                except Exception as exc:
                    log.exception("course %s worker crashed", cid)
                    r = CourseResult(
                        course_id=cid,
                        status="FAILED",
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
                results.append(r)
                _emit_progress(r, len(results), total)
                _record_failures(output_dir, r)
                if r.status == "OK":
                    _clear_prior_failure_dir(output_dir, r.course_id)
                if shutdown_event.is_set():
                    for pending in futures:
                        pending.cancel()
                    break
    finally:
        stop_heartbeat.set()
        heartbeat_thread.join(timeout=1.0)
    results.sort(key=lambda r: course_id_sort_key(r.course_id))
    return results
