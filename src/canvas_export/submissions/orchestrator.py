"""Per-course orchestration for ``canvas-exporter submissions``.

Mirrors ``canvas_export.orchestrator.export_course_full`` in shape (one entry
point per course, returns a stats dict + the ``CourseResult`` the run loop
expects) but drives the canvas-dl REST-client + per-content-type exporters
instead of the Canvas-API/CD2/emit pipeline.
"""

from __future__ import annotations

import logging
import shutil
import time
from contextlib import contextmanager

from canvas_export.canvas_api.rest_client import CanvasClient, CanvasError

from .config import SubmissionsConfig
from .csvs import CourseCsvs
from .downloader import FileDownloader, write_json_atomic, write_text_atomic
from .exporters.assignments import export_course_assignments
from .exporters.discussions import export_course_discussions
from .exporters.gradebook import export_course_gradebook
from .exporters.groups import export_course_groups
from .exporters.new_quizzes import export_course_new_quizzes
from .exporters.peer_reviews import export_course_peer_reviews
from .exporters.quizzes import export_course_classic_quizzes
from .manifest import Manifest
from .paths import course_dir
from .readme_template import README_TEMPLATE

log = logging.getLogger(__name__)


def resolve_courses(client: CanvasClient, settings: SubmissionsConfig) -> list[dict]:
    """Resolve a course id list / account/term / all-my-courses into course dicts.

    De-dupes by id; stamps ``_export_identifier`` on entries whose id appears
    in ``settings.course_identifiers`` (from ``--course-mapping``).
    """
    courses: list[dict] = []
    seen: set[int] = set()

    def _add(c: dict) -> None:
        cid = c.get("id")
        if cid and cid not in seen:
            seen.add(cid)
            try:
                cid_int = int(cid)
            except (TypeError, ValueError):
                cid_int = None
            if cid_int is not None and cid_int in settings.course_identifiers:
                c["_export_identifier"] = settings.course_identifiers[cid_int]
            courses.append(c)

    for cid in settings.course_ids:
        try:
            _add(client.get_course(cid))
        except CanvasError as e:
            log.error("course %s not accessible: %s", cid, e)

    if settings.account_id is not None:
        for c in client.list_courses_for_account(settings.account_id, settings.term_id):
            _add(c)
    if settings.all_my_courses:
        for c in client.list_my_courses():
            _add(c)
    return courses


def export_course_submissions(
    client: CanvasClient,
    settings: SubmissionsConfig,
    course: dict,
) -> dict:
    """Per-course pipeline. Returns a stats dict identical in shape to canvas-dl's."""
    started = time.monotonic()
    base = settings.out_dir
    root = course_dir(base, course)
    identifier = course.get("_export_identifier") or ""

    if root.exists():
        if settings.force:
            log.info("course %s: --force set, wiping %s", course.get("id"), root)
            shutil.rmtree(root)
        else:
            log.info(
                "course %s: %s already exists — skipping (pass --force to overwrite)",
                course.get("id"), root,
            )
            return {
                "course_id": course["id"],
                "course_name": course.get("name"),
                "course_identifier": identifier,
                "skipped": True,
                "reason": "course folder already exists; pass --force to overwrite",
                "elapsed_sec": round(time.monotonic() - started, 2),
            }

    root.mkdir(parents=True, exist_ok=True)

    write_json_atomic(root / "_course.json", course)
    write_text_atomic(root / "README.txt", README_TEMPLATE)

    manifest = Manifest(root / "manifest.jsonl", enabled=settings.resume)
    failed_log = root / "failed.log"
    downloader = FileDownloader(
        client=client, manifest=manifest, failed_log=failed_log,
        workers=settings.download_workers, dry_run=settings.dry_run,
    )
    csvs = CourseCsvs(root)

    stats: dict = {
        "course_id": course["id"],
        "course_name": course.get("name"),
        "course_identifier": identifier,
    }
    cid = course.get("id")

    @contextmanager
    def _stage(name: str):
        log.info("course %s: starting %s", cid, name)
        s = time.monotonic()
        try:
            yield
        finally:
            log.info("course %s: %s done in %.1fs", cid, name, time.monotonic() - s)

    dl_stats: dict[str, int] = {}
    try:
        if settings.do_groups:
            with _stage("groups"):
                stats["group_memberships"] = export_course_groups(client, course, root, csvs)

        peer_review_index: dict = {}
        if settings.do_peer_reviews:
            with _stage("peer_reviews"):
                n_pr, peer_review_index = export_course_peer_reviews(
                    client, settings, course, root, csvs,
                )
                stats["peer_reviews"] = n_pr

        if settings.do_assignments:
            with _stage("assignments"):
                n_a, n_s, fb = export_course_assignments(
                    client, settings, course, root, downloader, manifest, csvs,
                    peer_review_index=peer_review_index,
                )
                stats["assignments"] = n_a
                stats["submissions"] = n_s
                stats["bulk_submissions_fallback_used"] = fb
        if settings.do_discussions:
            with _stage("discussions"):
                stats["discussions"] = export_course_discussions(
                    client, settings, course, root, downloader, manifest, csvs,
                )
        if settings.do_classic_quizzes:
            with _stage("classic_quizzes"):
                n_q, n_at, n_qr, n_qf = export_course_classic_quizzes(
                    client, settings, course, root, manifest, csvs, downloader,
                )
                stats["classic_quizzes"] = n_q
                stats["quiz_attempts"] = n_at
                stats["classic_quiz_reports"] = n_qr
                stats["quiz_fetches_failed"] = n_qf
        if settings.do_new_quizzes:
            with _stage("new_quizzes"):
                nq_n, nq_status, nq_reports = export_course_new_quizzes(
                    client, settings, course, root, manifest,
                )
                stats["new_quizzes_assignments"] = nq_n
                stats["new_quizzes_status"] = nq_status
                stats["new_quiz_reports"] = nq_reports

        with _stage("drain_downloads"):
            dl_stats = downloader.drain()

        if settings.do_gradebook and settings.do_assignments:
            with _stage("gradebook"):
                stats["gradebook_rows"] = export_course_gradebook(
                    client, course, root, manifest, dry_run=settings.dry_run,
                )
    finally:
        downloader.shutdown()

    stats["downloads"] = dl_stats
    stats["elapsed_sec"] = round(time.monotonic() - started, 2)
    return stats
