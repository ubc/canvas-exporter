from __future__ import annotations

import concurrent.futures
import contextlib
import logging
import os
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

from canvas_export.canvas_api.rest_client import CanvasClient, CanvasError

from .._csv_filters import strip_sis_columns
from ..config import SubmissionsConfig
from ..downloader import write_json_atomic
from ..manifest import Manifest
from ..nq_launch import NQLaunchError, NQLaunchSession
from ..paths import new_quiz_dir

log = logging.getLogger(__name__)

_REPORT_WORKERS = 8


def _try_new_quiz_report(
    client: CanvasClient,
    course_id: int,
    assignment_id: int,
    q_dir: Path,
    manifest: Manifest,
) -> str | None:
    key = f"{course_id}:{assignment_id}:student_analysis"
    final_path = q_dir / "student_analysis.csv"
    if manifest.is_done("new_quiz_report", key) and final_path.exists():
        return "skipped"

    path = f"courses/{course_id}/quizzes/{assignment_id}/reports"
    body = {"quiz_report": {"report_type": "student_analysis"}}
    try:
        resp = client.new_quizzes_request(
            "POST", path, json=body, allow_status=(400, 401, 403, 404, 405, 422),
        )
    except CanvasError as e:
        log.info("new_quiz_report POST failed %s/%s: %s", course_id, assignment_id, e)
        return "failed"

    if resp.status_code in (401, 403, 404, 405):
        return "unavailable"
    if resp.status_code in (400, 422):
        log.info("new_quiz_report rejected %s/%s: %s", course_id, assignment_id, resp.text[:200])
        return "failed"

    try:
        report = resp.json() or {}
    except ValueError:
        return "failed"

    progress_url = report.get("progress_url")
    file_url = (report.get("file") or {}).get("url") or report.get("url")
    report_id = report.get("id")

    deadline = time.monotonic() + 180.0
    while not file_url and time.monotonic() < deadline:
        if progress_url:
            try:
                prog = client.get_json(progress_url) or {}
            except CanvasError:
                prog = {}
            if prog.get("workflow_state") == "failed":
                break
        time.sleep(2.0)
        if report_id is None:
            break
        try:
            r = client.new_quizzes_request(
                "GET",
                f"courses/{course_id}/quizzes/{assignment_id}/reports/{report_id}",
                allow_status=(401, 403, 404),
            )
        except CanvasError:
            break
        if r.status_code in (401, 403, 404):
            return "unavailable"
        report = r.json() or {}
        file_url = (report.get("file") or {}).get("url") or report.get("url")

    if not file_url:
        return "failed"

    q_dir.mkdir(parents=True, exist_ok=True)
    raw = q_dir / "student_analysis.raw.csv"
    try:
        r = client.request("GET", file_url, stream=True)
        tmp = raw.with_suffix(raw.suffix + ".part")
        with tmp.open("wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
        os.replace(tmp, raw)
    except CanvasError as e:
        log.warning("new_quiz_report download failed %s/%s: %s", course_id, assignment_id, e)
        return "failed"

    try:
        strip_sis_columns(raw, final_path)
    finally:
        with contextlib.suppress(OSError):
            raw.unlink()

    manifest.mark("new_quiz_report", key, path=str(final_path))
    return "wrote"


def _extract_export_urls(payload: dict) -> tuple[str | None, str | None]:
    result = (
        payload.get("url")
        or payload.get("download_url")
        or payload.get("export_url")
        or payload.get("file_url")
    )
    for nested_key in ("file", "result", "export", "data"):
        nested = payload.get(nested_key)
        if not result and isinstance(nested, dict):
            result = nested.get("url") or nested.get("download_url")
    status = (
        payload.get("progress_url")
        or payload.get("status_url")
        or payload.get("self")
    )
    return result, status


def _download_csv(client: CanvasClient, url: str, bearer: str, dest: Path) -> None:
    parsed = urlparse(url)
    is_presigned = (
        "amazonaws" in parsed.netloc
        or "x-amz" in (parsed.query or "").lower()
        or "signature" in (parsed.query or "").lower()
    )
    tmp = dest.with_suffix(dest.suffix + ".part")
    if is_presigned:
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with tmp.open("wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
    else:
        r = client.quiz_api_request("GET", url, bearer=bearer, stream=True)
        with tmp.open("wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
    os.replace(tmp, dest)


def _is_csv_response(resp: requests.Response) -> bool:
    ctype = resp.headers.get("Content-Type", "").lower()
    if "csv" in ctype:
        return True
    if "json" in ctype:
        return False
    head = (resp.text or "")[:200].lstrip()
    return bool(head) and head[0] not in "{["


def _try_lti_student_analysis(
    client: CanvasClient,
    launch_session: NQLaunchSession,
    course_id: int,
    assignment: dict,
    q_dir: Path,
    manifest: Manifest,
) -> str:
    a_id = assignment.get("id")
    if a_id is None:
        return "unavailable"
    key = f"{course_id}:{a_id}:student_analysis_lti"
    final_path = q_dir / "student_analysis.csv"
    if manifest.is_done("nq_lti_analysis", key) and final_path.exists():
        return "skipped"

    try:
        launch = launch_session.prepare(int(a_id))
    except NQLaunchError as e:
        log.info("nq lti launch failed %s/%s: %s", course_id, a_id, e)
        return "unavailable" if e.stage in ("find_tool", "sessionless_launch") else "failed"

    if not launch.usable:
        log.info(
            "nq lti launch %s/%s incomplete (quiz_api_base=%s nq_quiz_id=%s)",
            course_id, a_id, launch.quiz_api_base, launch.nq_quiz_id,
        )
        return "unavailable"

    export_url = f"{launch.quiz_api_base}/api/quizzes/{launch.nq_quiz_id}/analyses/export"
    params = {"filter": "all_attempts", "analysis_type": "student_analysis"}

    resp: requests.Response | None = None
    chosen: str | None = None
    for attempt in range(2):
        for bearer in launch.bearers_to_try():
            try:
                r = client.quiz_api_request(
                    "GET", export_url, bearer=bearer, params=params,
                    allow_status=(401, 403, 404),
                )
            except CanvasError as e:
                log.info("nq lti export error %s/%s: %s", course_id, a_id, e)
                return "failed"
            if r.status_code in (401, 403):
                continue
            if r.status_code == 404:
                log.info("nq lti export %s/%s: 404 at %s", course_id, a_id, export_url)
                return "unavailable"
            chosen, resp = bearer, r
            break
        if chosen is not None:
            launch.working_bearer = chosen
            break
        if attempt == 0:
            try:
                launch = launch_session.prepare(int(a_id), force=True)
            except NQLaunchError:
                return "unavailable"
        else:
            log.info("nq lti export %s/%s: all bearer candidates rejected", course_id, a_id)
            return "unavailable"

    if resp is None or chosen is None:
        return "unavailable"

    q_dir.mkdir(parents=True, exist_ok=True)
    raw = q_dir / "student_analysis.raw.csv"

    if _is_csv_response(resp):
        tmp = raw.with_suffix(raw.suffix + ".part")
        tmp.write_bytes(resp.content)
        os.replace(tmp, raw)
    else:
        try:
            payload = resp.json() or {}
        except ValueError:
            log.info("nq lti export %s/%s: unrecognised response", course_id, a_id)
            return "failed"
        result_url, status_url = _extract_export_urls(payload)
        deadline = time.monotonic() + 180.0
        while not result_url and time.monotonic() < deadline:
            time.sleep(2.0)
            poll_url = status_url or export_url
            try:
                pr = client.quiz_api_request(
                    "GET", poll_url, bearer=chosen,
                    params=None if status_url else params,
                    allow_status=(401, 403, 404),
                )
            except CanvasError as e:
                log.info("nq lti poll error %s/%s: %s", course_id, a_id, e)
                return "failed"
            if pr.status_code in (401, 403, 404):
                return "unavailable"
            if _is_csv_response(pr):
                tmp = raw.with_suffix(raw.suffix + ".part")
                tmp.write_bytes(pr.content)
                os.replace(tmp, raw)
                result_url = None
                break
            try:
                payload = pr.json() or {}
            except ValueError:
                return "failed"
            state = str(payload.get("workflow_state") or payload.get("status") or "").lower()
            if state in ("failed", "error"):
                log.info("nq lti export %s/%s: job state=%s", course_id, a_id, state)
                return "failed"
            result_url, status_url = _extract_export_urls(payload)

        if result_url:
            try:
                _download_csv(client, result_url, chosen, raw)
            except (CanvasError, requests.RequestException, OSError) as e:
                log.warning("nq lti download failed %s/%s: %s", course_id, a_id, e)
                return "failed"
        elif not raw.exists():
            log.info("nq lti export %s/%s: no result url after polling", course_id, a_id)
            return "failed"

    try:
        strip_sis_columns(raw, final_path)
    finally:
        with contextlib.suppress(OSError):
            raw.unlink()

    manifest.mark("nq_lti_analysis", key, path=str(final_path))
    return "wrote"


def _export_one_analysis(
    client: CanvasClient,
    launch_session: NQLaunchSession | None,
    course_id: int,
    assignment: dict,
    q_dir: Path,
    manifest: Manifest,
) -> str:
    if launch_session is not None:
        result = _try_lti_student_analysis(
            client, launch_session, course_id, assignment, q_dir, manifest,
        )
        if result in ("wrote", "skipped"):
            return result
    fallback = _try_new_quiz_report(client, course_id, assignment["id"], q_dir, manifest)
    return fallback or "failed"


def export_course_new_quizzes(
    client: CanvasClient,
    settings: SubmissionsConfig,
    course: dict,
    course_root: Path,
    manifest: Manifest,
) -> tuple[int, str, int]:
    """Write per-New-Quiz assignment metadata + (best-effort) student analysis CSV.

    Returns (n_assignment_files_written, status, n_reports_written).
    """
    course_id = course["id"]

    try:
        assignments = list(client.get_paginated(
            f"courses/{course_id}/assignments",
            params={"include[]": ["all_dates"], "per_page": 100},
        ))
    except CanvasError as e:
        log.warning("assignments list failed for new quizzes: %s", e)
        return (0, "skipped", 0)

    nq = [a for a in assignments if a.get("is_quiz_lti_assignment")]
    if not nq:
        return (0, "skipped", 0)

    n = 0
    n_reports = 0
    report_tasks: list[tuple[dict, Path]] = []
    for a in nq:
        d = new_quiz_dir(course_root, a)
        d.mkdir(parents=True, exist_ok=True)
        write_json_atomic(d / "assignment.json", a)
        n += 1
        if a.get("id") is not None:
            report_tasks.append((a, d))

    launch_session: NQLaunchSession | None = None
    if settings.do_nq_lti_analysis and report_tasks:
        launch_session = NQLaunchSession(client, course_id)
        first_a_id = int(report_tasks[0][0]["id"])
        try:
            launch_session.prepare(first_a_id)
        except NQLaunchError as e:
            log.info(
                "course %s: New Quizzes LTI launch unavailable (%s) — "
                "falling back to the documented /api/quiz/v1 endpoint",
                course_id, e,
            )
            launch_session = None

    if report_tasks:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(_REPORT_WORKERS, len(report_tasks)),
            thread_name_prefix="nq-rpt",
        ) as ex:
            futs = {
                ex.submit(
                    _export_one_analysis, client, launch_session,
                    course_id, a, d, manifest,
                ): a.get("id")
                for a, d in report_tasks
            }
            saw_unavailable = False
            for fut in concurrent.futures.as_completed(futs):
                try:
                    result = fut.result()
                except Exception as e:
                    log.warning("new_quiz_report unexpected error %s/%s: %s",
                                course_id, futs[fut], e)
                    continue
                if result == "wrote":
                    n_reports += 1
                elif result == "unavailable":
                    saw_unavailable = True
            if saw_unavailable and n_reports == 0:
                log.info(
                    "course %s: New Quizzes student_analysis not available "
                    "for this institution / token",
                    course_id,
                )

    log.info("course %s: wrote NQ metadata for %d assignment(s), %d analysis CSV(s)",
             course_id, n, n_reports)
    return (n, "ok", n_reports)
