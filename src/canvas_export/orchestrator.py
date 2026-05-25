"""Per-course orchestration: Canvas API → CD2 bundle → emit, end-to-end.

Each worker runs one course through every applicable step.
``export_course_full`` is the only per-course entry point. The CLI passes
the user's ``--refresh`` set and ``--regen-output`` flag; the worker then
examines the staging directory and decides per step whether to fetch
fresh, reuse the cache, or skip the work entirely. A slow Canvas export
only blocks its own course; other workers stream end-to-end in parallel.

This is the only place per-course ``try/except`` lives. A failure on one
course must not kill the run.
"""

from __future__ import annotations

import contextlib
import logging
import os
import shutil
import time
import traceback
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from canvas_export.bundle.io import (
    BUNDLE_VERSION,
    BundleCorrupt,
    BundleVersionMismatch,
    bundle_version_of,
    read_bundle,
    write_bundle,
)
from canvas_export.bundle.new_quizzes_io import (
    read_new_quizzes_sidecar,
    sidecar_path,
    write_new_quizzes_sidecar,
)
from canvas_export.canvas_api._quiz_v1_client import QuizV1Client
from canvas_export.canvas_api.content_export import (
    ContentExportError,
    CourseNotFoundOnCanvas,
    export_course,
)
from canvas_export.canvas_api.new_quizzes import fetch_new_quizzes_for_course
from canvas_export.canvas_files import extract_referenced_file_ids
from canvas_export.config import CanvasApiConfig
from canvas_export.course_bundle import CourseBundle, CourseNotFound, count_bundle
from canvas_export.emitters.html_site import Theme, build_html_site
from canvas_export.emitters.moodle import build_moodle_backup
from canvas_export.emitters.moodle import diagnostics as moodle_diagnostics
from canvas_export.emitters.moodle.files import ImsccFileIndex
from canvas_export.emitters.wxr import build_wxr
from canvas_export.files_zip import pack_web_resources
from canvas_export.logging_setup import course_log_context
from canvas_export.package.moodle_writer import MoodleBackupWriter
from canvas_export.package.writer import ZipWriter
from canvas_export.postgres.client import fetch_attachments_by_ids, fetch_course_pipelined
from canvas_export.types import CourseStatus, ExportFormat, FailurePhase

# The first argument is intentionally `Any`: postgres callers pass a
# `psycopg.Connection`, bundle callers pass `None` (the bundle dir is threaded
# through `db`). The two paths share no structural shape, so a Protocol
# wouldn't fit. Keep the call site duck-typed.
FetchFn = Callable[[Any, str, str], CourseBundle]

log = logging.getLogger(__name__)


@dataclass
class FailureDetail:
    """One failure event captured during export. Multiple per CourseResult are possible
    (e.g. multi-format runs where two formats fail independently)."""

    phase: FailurePhase
    error_type: str
    error_message: str
    traceback: str
    format: ExportFormat | None = None  # set for phase="emit"


@dataclass
class CourseResult:
    course_id: str
    status: CourseStatus
    counts: dict[str, int] = field(default_factory=dict)
    elapsed_s: float = 0.0
    error: str | None = None
    format_results: dict[ExportFormat, CourseStatus] = field(default_factory=dict)
    failures: list[FailureDetail] = field(default_factory=list)


_EXT_BY_FORMAT: dict[ExportFormat, str] = {
    "html": "-html.zip",
    "wxr": ".xml.zip",
    "mbz": ".mbz",
}


def _target_for(course_dir: Path, course_id: str, fmt: ExportFormat) -> Path:
    return course_dir / f"{course_id}{_EXT_BY_FORMAT[fmt]}"


def _expected_files(
    course_dir: Path,
    course_id: str,
    formats: Sequence[ExportFormat],
    include_files_zip: bool,
) -> list[Path]:
    """Files that must all exist (size > 0) for ``course_dir`` to count complete."""
    out = [_target_for(course_dir, course_id, fmt) for fmt in formats]
    if include_files_zip:
        out.append(course_dir / f"{course_id}-files.zip")
    return out


def _publish_outputs(src_dir: Path, dst_dir: Path) -> None:
    """Move each file in ``src_dir`` into ``dst_dir`` via per-file rename.

    Same-filesystem ``os.rename`` is atomic per file, so each artefact
    becomes visible to readers as a whole. We deliberately do **not**
    rmtree ``dst_dir`` first: that would clobber files from prior runs
    with different ``--format`` sets (e.g. a ``<cid>-files.zip`` written
    by an earlier ``--format fileszip`` pass shouldn't vanish when a
    later ``--format mbz`` run publishes only the ``.mbz``).

    Defensive cleanup at the end removes ``src_dir`` itself (any leftover
    subdirs, e.g. a MoodleBackupWriter spool dir from a killed earlier
    run, are rmtree'd with it).
    """
    dst_dir.mkdir(parents=True, exist_ok=True)
    for entry in sorted(src_dir.iterdir()):
        if entry.is_dir():
            # Skip stray subdirs — the writers clean their own spool dirs
            # in __exit__; anything still here is orphaned cruft.
            shutil.rmtree(entry, ignore_errors=True)
            continue
        target = dst_dir / entry.name
        if target.exists():
            target.unlink()
        os.rename(entry, target)
    shutil.rmtree(src_dir, ignore_errors=True)


def _emit(
    fmt: ExportFormat,
    target: Path,
    bundle: CourseBundle,
    course_id: str,
    *,
    index: ImsccFileIndex | None = None,
    theme: Theme | None = None,
) -> None:
    if fmt == "html":
        with ZipWriter(target) as w:
            build_html_site(w, bundle, index=index, theme=theme)
    elif fmt == "wxr":
        # WXR XML is large and very compressible; ship it inside a zip with a
        # single .xml entry named after the course id so importers can extract
        # a meaningful filename.
        tmp = target.with_name(target.name + ".tmp")
        try:
            with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(f"{course_id}.xml", build_wxr(bundle, index=index))
            os.replace(tmp, target)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
    elif fmt == "mbz":
        with MoodleBackupWriter(target) as w:
            build_moodle_backup(w, bundle, filename=f"{course_id}.mbz", index=index)
    else:
        raise ValueError(f"unknown format {fmt!r}")


def _staging_max_mtime(staging_dir: Path | None, course_id: str) -> float:
    """Return the newest mtime among the per-course staging files, or 0.

    Considered files: ``<cid>.imscc``, ``<cid>-new-quizzes.json.gz``,
    ``<cid>.json.gz`` (bundle cache). Files that don't exist are skipped.
    A stat failure returns ``inf`` so the comparison side rebuilds — we
    err on the side of regenerating rather than silently skipping when
    the filesystem is in an unexpected state.
    """
    if staging_dir is None:
        return 0.0
    candidates = [
        staging_dir / f"{course_id}.imscc",
        sidecar_path(staging_dir, course_id),
        Path(staging_dir) / f"{course_id}.json.gz",
    ]
    newest = 0.0
    for p in candidates:
        try:
            if p.exists():
                m = p.stat().st_mtime
                if m > newest:
                    newest = m
        except OSError:
            return float("inf")
    return newest


def _outputs_up_to_date(
    expected: list[Path], staging_dir: Path | None, course_id: str
) -> bool:
    """True iff every expected output exists, non-empty, and is no older than
    the newest per-course staging file."""
    try:
        if not all(p.exists() and p.stat().st_size > 0 for p in expected):
            return False
        output_min = min(p.stat().st_mtime for p in expected)
    except OSError:
        return False
    return _staging_max_mtime(staging_dir, course_id) <= output_min


def emit_from_bundle(
    bundle: CourseBundle,
    course_id: str,
    course_dir: Path,
    *,
    export_formats: list[ExportFormat],
    imscc_dir: Path | None = None,
    regen_output: bool = False,
    dry_run: bool = False,
    theme: Theme | None = None,
) -> CourseResult:
    """Emit all requested artefacts for one course into ``course_dir``.

    Writes happen into a sibling ``<course_dir>.tmp`` directory and only the
    final ``os.replace`` makes them visible — a killed worker leaves a tmp
    dir but never a half-populated public folder. ``-files.zip`` (packed
    from the imscc's ``web_resources/``) is produced inline when ``fileszip``
    is in ``export_formats`` and an imscc is present.

    ``imscc_dir`` is the directory holding ``<course_id>.imscc`` (used for
    blob embedding) and ``<course_id>-new-quizzes.json.gz`` (loaded and
    folded into the bundle when present). ``bundle`` is required even on
    the fileszip-only path; for that path callers pass an empty bundle.

    SKIP_EXISTS is decided by mtime comparison: if every requested-format
    output exists, is non-empty, and is at least as new as the newest
    staging file (imscc / NQ sidecar / bundle cache) for this course, the
    folder is left alone. ``regen_output`` forces a rebuild regardless.
    """
    started = time.monotonic()
    if not export_formats:
        raise ValueError("export_formats must be non-empty")
    include_files_zip = "fileszip" in export_formats
    # CD2 emitters: real formats only. fileszip is satisfied inline below.
    formats = [fmt for fmt in export_formats if fmt != "fileszip"]

    format_results: dict[ExportFormat, CourseStatus] = {}

    # Imscc lookup (used for both mbz embedding and files.zip packing).
    imscc_path: Path | None = None
    if imscc_dir is not None:
        candidate = imscc_dir / f"{course_id}.imscc"
        if candidate.is_file():
            imscc_path = candidate
    will_emit_files_zip = include_files_zip and imscc_path is not None

    expected = _expected_files(course_dir, course_id, formats, will_emit_files_zip)
    # SKIP_EXISTS: every requested-format output exists, is non-empty, and
    # is no older than the newest staging file for this course.
    if (
        not regen_output
        and course_dir.is_dir()
        and expected
        and _outputs_up_to_date(expected, imscc_dir, course_id)
    ):
        for fmt in formats:
            format_results[fmt] = "SKIP_EXISTS"
        log.info("all targets up to date, skipping")
        return CourseResult(course_id, "SKIP_EXISTS", elapsed_s=0.0, format_results=format_results)

    if not formats and not will_emit_files_zip:
        # Nothing to do — e.g. --format fileszip but no imscc available.
        return CourseResult(course_id, "SKIP_EXISTS", elapsed_s=0.0, format_results={})

    # Per-course tmp dir. Removed first to clear any leftover from a killed run.
    tmp_dir = course_dir.with_name(course_dir.name + ".tmp")
    shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    targets: list[tuple[ExportFormat, Path]] = [
        (fmt, _target_for(tmp_dir, course_id, fmt)) for fmt in formats
    ]
    to_emit = list(targets)

    # Files-zip-only path: no CD2 formats, just pack web_resources/ from
    # the imscc. No bundle work needed.
    if not formats:
        assert will_emit_files_zip and imscc_path is not None  # narrowed above
        if dry_run:
            log.info(
                "dry-run [fileszip]: would pack %s/web_resources/ -> %s/%s-files.zip",
                imscc_path.name,
                course_dir.name,
                course_id,
            )
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return CourseResult(course_id, "DRY_RUN", elapsed_s=time.monotonic() - started)
        try:
            n_files = pack_web_resources(imscc_path, tmp_dir / f"{course_id}-files.zip")
        except Exception as exc:
            log.exception("files.zip pack failed")
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return CourseResult(
                course_id,
                "FAILED",
                elapsed_s=time.monotonic() - started,
                error=str(exc),
                failures=[
                    FailureDetail(
                        phase="emit",
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                        traceback=traceback.format_exc(),
                    )
                ],
            )
        log.info(
            "wrote fileszip -> %s/%s-files.zip (%d entries)",
            course_dir.name,
            course_id,
            n_files,
        )
        _publish_outputs(tmp_dir, course_dir)
        return CourseResult(
            course_id,
            "OK",
            counts={"files_zip_entries": n_files},
            elapsed_s=time.monotonic() - started,
        )

    counts = count_bundle(bundle)

    if dry_run:
        target_str = ", ".join(str(t) for _, t in to_emit)
        fmt_str = ",".join(fmt for fmt, _ in to_emit)
        if will_emit_files_zip:
            fmt_str = f"{fmt_str},fileszip"
        log.info(
            "dry-run [%s]: would write %s pages=%d assignments=%d quizzes=%d "
            "discussions=%d modules=%d files=%d rubrics=%d",
            fmt_str,
            target_str,
            counts["pages"],
            counts["assignments"],
            counts["quizzes"],
            counts["discussions"],
            counts["modules"],
            counts["files"],
            counts["rubrics"],
        )
        for fmt, _ in to_emit:
            format_results[fmt] = "DRY_RUN"
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return CourseResult(
            course_id,
            "DRY_RUN",
            counts=counts,
            elapsed_s=time.monotonic() - started,
            format_results=format_results,
        )

    # New Quizzes sidecar (optional): produced by the Canvas API step
    # alongside the imscc. Carries question-level NQ content not available
    # from CD2. Loaded independently of imscc_path — the sidecar can exist
    # even when the cartridge doesn't.
    if imscc_dir is not None:
        try:
            payload = read_new_quizzes_sidecar(imscc_dir, course_id)
        except (BundleCorrupt, BundleVersionMismatch) as exc:
            log.warning(
                "new-quizzes sidecar for course %s unreadable (%s); continuing without NQ content",
                course_id,
                exc,
            )
            payload = None
        if payload is not None:
            bundle.new_quizzes = payload.quizzes
            bundle.new_quiz_items = payload.items
            bundle.new_quiz_item_banks = payload.item_banks
            bundle.new_quiz_item_bank_items = payload.item_bank_items
            counts["new_quizzes"] = len(payload.quizzes)
            counts["new_quiz_items"] = len(payload.items)
            log.info(
                "course %s: loaded %d new quiz(es), %d item(s), %d bank(s), %d bank item(s) from sidecar",
                course_id,
                len(payload.quizzes),
                len(payload.items),
                len(payload.item_banks),
                len(payload.item_bank_items),
            )

    if imscc_path is None and imscc_dir is not None:
        log.info(
            "no .imscc found at %s/%s.imscc for file embedding; emitting metadata-only",
            imscc_dir,
            course_id,
        )

    failures: dict[ExportFormat, str] = {}
    failure_details: list[FailureDetail] = []
    # Open the IMSCC index once for the whole emit pass: every format that
    # wants to resolve Blueprint-foreign attachments via content hash shares
    # the same open zipfile and the same lazy hash cache. Without an .imscc,
    # ``index`` stays None — emitters fall back to course-scoped lookups.
    imscc_stack = contextlib.ExitStack()
    index: ImsccFileIndex | None = None
    if imscc_path is not None:
        index = imscc_stack.enter_context(ImsccFileIndex(imscc_path))
    with imscc_stack:
        for fmt, target in to_emit:
            emit_started = time.monotonic()
            try:
                # Capture emit-time silent compromises (question downgrades,
                # field truncations) into the course counts so audit-log
                # consumers can see them without grepping stderr.
                with moodle_diagnostics.collect_diagnostics() as records:
                    _emit(fmt, target, bundle, course_id, index=index, theme=theme)
                if records:
                    for key, n in moodle_diagnostics.aggregate_counts(records).items():
                        counts[key] = counts.get(key, 0) + n
                log.info(
                    "wrote %s -> %s in %.1fs",
                    fmt,
                    target.name,
                    time.monotonic() - emit_started,
                )
                format_results[fmt] = "OK"
            except Exception as exc:
                log.exception("[%s] build failed", fmt)
                format_results[fmt] = "FAILED"
                failures[fmt] = str(exc)
                failure_details.append(
                    FailureDetail(
                        phase="emit",
                        format=fmt,
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                        traceback=traceback.format_exc(),
                    )
                )

    # Pack the imscc's web_resources/ into <cid>-files.zip in the same pass.
    # Failure here is treated as a per-artefact emit failure: it can leave
    # the run PARTIAL but doesn't roll back already-emitted CD2 formats.
    if will_emit_files_zip:
        files_zip_target = tmp_dir / f"{course_id}-files.zip"
        try:
            n_files = pack_web_resources(imscc_path, files_zip_target)  # type: ignore[arg-type]
            counts["files_zip_entries"] = n_files
            log.info("wrote fileszip -> %s (%d entries)", files_zip_target.name, n_files)
        except Exception as exc:
            log.exception("[fileszip] pack failed")
            failures["fileszip"] = str(exc)
            failure_details.append(
                FailureDetail(
                    phase="emit",
                    format="fileszip",
                    error_type=type(exc).__name__,
                    error_message=str(exc),
                    traceback=traceback.format_exc(),
                )
            )

    succeeded = [f for f in format_results if format_results[f] == "OK"]
    status: CourseStatus
    if failures and succeeded:
        status = "PARTIAL"
    elif failures:
        status = "FAILED"
    else:
        status = "OK"

    # Publish: rename tmp dir into place if anything succeeded; otherwise
    # cleanup so we don't leave a half-empty folder behind.
    if succeeded:
        _publish_outputs(tmp_dir, course_dir)
    else:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    error = "; ".join(f"{f}: {msg}" for f, msg in failures.items()) if failures else None
    return CourseResult(
        course_id,
        status,
        counts=counts,
        elapsed_s=time.monotonic() - started,
        error=error,
        format_results=format_results,
        failures=failure_details,
    )


def run_canvas_step(
    canvas: Any,
    course_id: str,
    out_dir: Path,
    cfg: CanvasApiConfig,
    *,
    fetch_imscc: bool,
    fetch_nq: bool,
    dry_run: bool = False,
) -> CourseResult:
    """Canvas Content Export + New Quizzes sidecar fetch for one course.

    Outputs land in ``out_dir`` (typically the shared staging dir):
    ``<course_id>.imscc`` and ``<course_id>-new-quizzes.json.gz``. The
    caller decides per sub-step whether a fetch is needed; when both
    flags are ``False`` this is a no-op (``SKIP_EXISTS``). ``CourseResult``
    carries an ``OK | PARTIAL | FAILED | SKIP_EXISTS | NOT_FOUND |
    DRY_RUN`` status and any :class:`FailureDetail` with
    ``phase="canvas_api"`` so the failure log captures Canvas-API
    failures with full tracebacks.
    """
    started = time.monotonic()
    suffix = ".imscc" if cfg.export_type == "common_cartridge" else "-files.zip"
    target = out_dir / f"{course_id}{suffix}"
    if not fetch_imscc and not fetch_nq:
        return CourseResult(course_id, "SKIP_EXISTS", elapsed_s=0.0)

    if dry_run:
        log.info("dry-run [canvas-api]: would export course %s to %s", course_id, target)
        return CourseResult(course_id, "DRY_RUN", elapsed_s=time.monotonic() - started)

    outcome: Any = None
    if not fetch_imscc:
        log.info("course %s: imscc already staged at %s, leaving as-is", course_id, target)
    else:
        try:
            outcome = export_course(canvas, course_id, target, cfg)
        except CourseNotFoundOnCanvas:
            return CourseResult(
                course_id,
                "NOT_FOUND",
                elapsed_s=time.monotonic() - started,
                error="not visible on Canvas",
            )
        except ContentExportError as exc:
            log.warning("course %s canvas export failed: %s", course_id, exc)
            return CourseResult(
                course_id,
                "FAILED",
                elapsed_s=time.monotonic() - started,
                error=str(exc),
                failures=[
                    FailureDetail(
                        phase="canvas_api",
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                        traceback=traceback.format_exc(),
                    )
                ],
            )
        except Exception as exc:  # pragma: no cover - exercised in integration
            log.exception("course %s canvas export crashed", course_id)
            return CourseResult(
                course_id,
                "FAILED",
                elapsed_s=time.monotonic() - started,
                error=str(exc),
                failures=[
                    FailureDetail(
                        phase="canvas_api",
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                        traceback=traceback.format_exc(),
                    )
                ],
            )

    counts: dict[str, int] = {}
    if outcome is not None:
        counts["bytes"] = outcome.bytes_written
    nq_error: str | None = None
    nq_failure: FailureDetail | None = None
    nq_sidecar_ok = False
    # NQ sidecar only pairs with an .imscc (the Moodle emitter looks for it
    # next to one); skip it for --export-type zip even when the flag is on.
    if fetch_nq and cfg.include_new_quizzes_via_api and cfg.export_type == "common_cartridge":
        try:
            with QuizV1Client(cfg) as client:
                payload = fetch_new_quizzes_for_course(client, course_id)
            write_new_quizzes_sidecar(out_dir, course_id, payload)
            counts["new_quizzes"] = len(payload.quizzes)
            counts["new_quiz_items"] = len(payload.items)
            counts["new_quiz_item_banks"] = len(payload.item_banks)
            nq_sidecar_ok = True
        except Exception as exc:  # noqa: BLE001 — IMSCC succeeded; NQ fetch is best-effort
            log.exception("course %s new-quizzes fetch failed", course_id)
            nq_error = f"new-quizzes fetch failed: {exc}"
            nq_failure = FailureDetail(
                phase="canvas_api",
                error_type=type(exc).__name__,
                error_message=str(exc),
                traceback=traceback.format_exc(),
            )

    excluded_nq = outcome.excluded_new_quizzes if outcome is not None else 0
    nq_failures = [nq_failure] if nq_failure is not None else []
    if excluded_nq > 0:
        counts["excluded_new_quizzes"] = excluded_nq
        # Cartridge LTI stubs for N NQ assignments were dropped to unblock the
        # IMSCC build. When the sidecar fetched OK, downstream emit has the full
        # NQ content (questions, items, banks) and renders native mod_quiz
        # activities — the cartridge stubs would have been discarded anyway —
        # so there's nothing missing from the user's perspective. Only mark
        # PARTIAL when the sidecar didn't save us.
        if not nq_sidecar_ok:
            excluded_msg = f"excluded {excluded_nq} New Quiz assignment(s) after LTI wait timeout"
            return CourseResult(
                course_id,
                "PARTIAL",
                counts=counts,
                elapsed_s=time.monotonic() - started,
                error="; ".join([excluded_msg, *([nq_error] if nq_error else [])]),
                failures=[
                    FailureDetail(
                        phase="canvas_api",
                        error_type="NewQuizzesLTIExcluded",
                        error_message=excluded_msg,
                        traceback="",
                    ),
                    *nq_failures,
                ],
            )
        log.info(
            "course %s: cartridge LTI stubs for %d NQ assignment(s) excluded after "
            "wait timeout, but sidecar fetched OK — content preserved",
            course_id,
            excluded_nq,
        )
    if nq_error:
        return CourseResult(
            course_id,
            "PARTIAL",
            counts=counts,
            elapsed_s=time.monotonic() - started,
            error=nq_error,
            failures=nq_failures,
        )
    return CourseResult(
        course_id,
        "OK",
        counts=counts,
        elapsed_s=time.monotonic() - started,
    )


@dataclass
class _BundleOutcome:
    """Result of the bundle-resolution step inside ``export_course_full``.

    Either yields a usable bundle (with a source_name for logging) or a
    terminal CourseResult (NOT_FOUND from CD2, stale-bundle FAILED with no
    Postgres available, generic FAILED on connection error, etc.) that
    short-circuits the rest of the course.
    """

    bundle: CourseBundle | None = None
    source_name: str = ""
    terminal: CourseResult | None = None


def _resolve_bundle(
    course_id: str,
    staging_dir: Path,
    *,
    fetch_fresh: bool,
    pg_pool: Any,
    pg_schema: str | None,
    pg_fetch_fn: FetchFn,
    started: float,
) -> _BundleOutcome:
    """Resolve a course's CourseBundle from cache or Postgres.

    With ``fetch_fresh=False``, prefer the current-version cache; on a
    stale or missing cache, fall through to Postgres (when a pool is
    available) or fail the course with a "rerun with ``--refresh=bundle``"
    hint. With ``fetch_fresh=True``, always read from Postgres and tee
    the result back to cache.
    """
    if not fetch_fresh:
        cached_version = bundle_version_of(staging_dir, course_id)
        if cached_version == BUNDLE_VERSION:
            try:
                bundle = read_bundle(staging_dir, course_id)
            except Exception as exc:
                log.exception("bundle cache read failed for course %s", course_id)
                return _BundleOutcome(
                    terminal=CourseResult(
                        course_id,
                        "FAILED",
                        elapsed_s=time.monotonic() - started,
                        error=str(exc),
                        failures=[
                            FailureDetail(
                                phase="fetch",
                                error_type=type(exc).__name__,
                                error_message=str(exc),
                                traceback=traceback.format_exc(),
                            )
                        ],
                    )
                )
            return _BundleOutcome(bundle=bundle, source_name="Bundle (cached)")
        # Cache miss or stale: need Postgres to recover.
        if pg_pool is None or pg_schema is None:
            if cached_version is None:
                msg = (
                    f"bundle not found at {staging_dir}/{course_id}.json.gz "
                    "and no Postgres connection is configured. Pre-stage the "
                    "bundle, or rerun with --refresh=bundle and Postgres creds."
                )
                err_type = "BundleNotFound"
            else:
                msg = (
                    f"bundle at {staging_dir}/{course_id}.json.gz is version "
                    f"{cached_version}, current is {BUNDLE_VERSION}, and no "
                    "Postgres connection is configured. Rerun with "
                    "--refresh=bundle and Postgres creds to regenerate."
                )
                err_type = "BundleVersionMismatch"
            return _BundleOutcome(
                terminal=CourseResult(
                    course_id=course_id,
                    status="FAILED",
                    elapsed_s=time.monotonic() - started,
                    error=msg,
                    failures=[
                        FailureDetail(
                            phase="fetch",
                            error_type=err_type,
                            error_message=msg,
                            traceback="",
                        )
                    ],
                )
            )
        if cached_version is not None and cached_version < BUNDLE_VERSION:
            log.warning(
                "course %s: cached bundle is version %d, current is %d; "
                "refetching from Postgres and overwriting the cache",
                course_id,
                cached_version,
                BUNDLE_VERSION,
            )

    # Postgres path.
    if pg_pool is None or pg_schema is None:
        msg = (
            f"course {course_id}: --refresh=bundle requested but no Postgres "
            "connection is configured. Pass --postgres-url / --postgres-secret-id."
        )
        return _BundleOutcome(
            terminal=CourseResult(
                course_id=course_id,
                status="FAILED",
                elapsed_s=time.monotonic() - started,
                error=msg,
                failures=[
                    FailureDetail(
                        phase="fetch",
                        error_type="MissingPostgresConfig",
                        error_message=msg,
                        traceback="",
                    )
                ],
            )
        )

    try:
        with pg_pool.connection() as conn:
            bundle = pg_fetch_fn(conn, pg_schema, course_id)
            # Second pass while the connection is alive: scan the freshly-built
            # bundle for Canvas file URLs that reference attachment ids the
            # course-scoped queries didn't fetch (Blueprint master copies in
            # particular). One bulk lookup keyed by id, no context filter.
            referenced = extract_referenced_file_ids(bundle)
            if referenced:
                known_ids = {str(a["id"]) for a in bundle.attachments} | {
                    str(a["id"]) for a in bundle.assessment_question_attachments
                }
                missing = sorted(int(x) for x in referenced - known_ids)
                if missing:
                    bundle.foreign_attachments = fetch_attachments_by_ids(
                        conn, pg_schema, missing
                    )
                    log.info(
                        "course %s: foreign attachments resolved %d/%d "
                        "(unique referenced=%d, in scoped fetch=%d)",
                        course_id,
                        len(bundle.foreign_attachments),
                        len(missing),
                        len(referenced),
                        len(referenced) - len(missing),
                    )
    except CourseNotFound:
        return _BundleOutcome(
            terminal=CourseResult(
                course_id,
                "NOT_FOUND",
                elapsed_s=time.monotonic() - started,
                error="not in CD2",
            )
        )
    except Exception as exc:  # pragma: no cover - exercised in integration
        log.exception("fetch failed")
        return _BundleOutcome(
            terminal=CourseResult(
                course_id,
                "FAILED",
                elapsed_s=time.monotonic() - started,
                error=str(exc),
                failures=[
                    FailureDetail(
                        phase="fetch",
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                        traceback=traceback.format_exc(),
                    )
                ],
            )
        )

    try:
        write_bundle(staging_dir, course_id, bundle, source="postgres", schema=pg_schema)
    except Exception:  # pragma: no cover - logged, not raised
        log.warning("failed to write bundle file for course %s", course_id, exc_info=True)

    return _BundleOutcome(bundle=bundle, source_name="Postgres")


def export_course_full(
    course_id: str,
    course_dir: Path,
    staging_dir: Path,
    *,
    export_formats: list[ExportFormat],
    refresh: frozenset[str],
    regen_output: bool,
    canvas_factory: Callable[[], Any] | None,
    canvas_cfg: CanvasApiConfig | None,
    pg_pool: Any,
    pg_schema: str | None,
    pg_fetch_fn: FetchFn = fetch_course_pipelined,
    dry_run: bool = False,
    course_index: int | None = None,
    course_total: int | None = None,
    theme: Theme | None = None,
) -> CourseResult:
    """Run Canvas API → bundle (cache or Postgres) → emit for one course.

    The single per-course entry point. Per-step decisions are derived
    from the per-course staging state and the user's ``--refresh`` set:

    * imscc fetch runs when ``<staging>/<cid>.imscc`` is missing/empty
      or ``"imscc"`` is in ``refresh``.
    * NQ sidecar fetch runs when the sidecar file is missing or
      ``"nq"`` is in ``refresh``.
    * Bundle fetch runs when the bundle cache is missing/stale or
      ``"bundle"`` is in ``refresh``.
    * Emit runs unless every requested-format output already exists,
      is non-empty, and is at least as new as the newest staging file
      (``regen_output=True`` forces a rebuild).

    Canvas API failures don't short-circuit the course unless the
    course is ``NOT_FOUND`` on Canvas AND no bundle resource (cache or
    Postgres) is available: an imscc-less mbz can still embed metadata.

    ``course_index`` (1-based) and ``course_total`` tag every log line
    emitted during this course with ``[X/Y course=Z]`` so users can see
    the course's position in the run at a glance.
    """
    started = time.monotonic()
    with course_log_context(course_id, index=course_index, total=course_total):
        agg_counts: dict[str, int] = {}
        agg_failures: list[FailureDetail] = []
        agg_errors: list[str] = []
        canvas_status: CourseStatus | None = None

        # Per-step decisions: cache presence + refresh kind.
        imscc_path = staging_dir / f"{course_id}.imscc"
        nq_path = sidecar_path(staging_dir, course_id)
        try:
            imscc_present = imscc_path.exists() and imscc_path.stat().st_size > 0
        except OSError:
            imscc_present = False
        fetch_imscc = "imscc" in refresh or not imscc_present
        fetch_nq = "nq" in refresh or not nq_path.exists()

        # A pure fileszip run never needs a bundle.
        needs_bundle = bool(set(export_formats) - {"fileszip"})
        cached_bundle_version = bundle_version_of(staging_dir, course_id) if needs_bundle else None
        fetch_bundle = needs_bundle and (
            "bundle" in refresh
            or cached_bundle_version is None
            or cached_bundle_version != BUNDLE_VERSION
        )

        # Step 1: Canvas API (imscc + NQ sidecar). Only runs when at
        # least one sub-step actually needs to fetch.
        if fetch_imscc or fetch_nq:
            if canvas_factory is None or canvas_cfg is None:
                msg = (
                    f"course {course_id} needs a Canvas API fetch "
                    f"(fetch_imscc={fetch_imscc}, fetch_nq={fetch_nq}) but no "
                    "Canvas credentials are configured. Set CANVAS_API_TOKEN + "
                    "--canvas-base-url, or pre-stage the imscc / NQ sidecar."
                )
                return CourseResult(
                    course_id=course_id,
                    status="FAILED",
                    elapsed_s=time.monotonic() - started,
                    error=msg,
                    failures=[
                        FailureDetail(
                            phase="canvas_api",
                            error_type="MissingCanvasCreds",
                            error_message=msg,
                            traceback="",
                        )
                    ],
                )
            canvas = canvas_factory()
            canvas_started = time.monotonic()
            ca_result = run_canvas_step(
                canvas,
                course_id,
                staging_dir,
                canvas_cfg,
                fetch_imscc=fetch_imscc,
                fetch_nq=fetch_nq,
                dry_run=dry_run,
            )
            canvas_status = ca_result.status
            for key, val in ca_result.counts.items():
                agg_counts[key] = agg_counts.get(key, 0) + val
            agg_failures.extend(ca_result.failures)
            if ca_result.error:
                agg_errors.append(ca_result.error)
            log.info(
                "canvas-api %s in %.1fs",
                canvas_status,
                time.monotonic() - canvas_started,
            )
            # NOT_FOUND from Canvas: the course isn't visible. If we have no
            # way to recover a bundle either (no cache, no pg), surface
            # NOT_FOUND directly.
            if canvas_status == "NOT_FOUND" and not needs_bundle:
                return CourseResult(
                    course_id=course_id,
                    status="NOT_FOUND",
                    counts=agg_counts,
                    elapsed_s=time.monotonic() - started,
                    error=ca_result.error,
                    failures=agg_failures,
                )
            if canvas_status == "NOT_FOUND" and pg_pool is None and cached_bundle_version is None:
                return CourseResult(
                    course_id=course_id,
                    status="NOT_FOUND",
                    counts=agg_counts,
                    elapsed_s=time.monotonic() - started,
                    error=ca_result.error,
                    failures=agg_failures,
                )

        # Step 2: bundle resolution (cache or Postgres) — skipped on
        # pure-fileszip runs.
        bundle: CourseBundle | None = None
        if needs_bundle:
            bundle_started = time.monotonic()
            outcome = _resolve_bundle(
                course_id,
                staging_dir,
                fetch_fresh=fetch_bundle,
                pg_pool=pg_pool,
                pg_schema=pg_schema,
                pg_fetch_fn=pg_fetch_fn,
                started=started,
            )
            if outcome.terminal is not None:
                final = outcome.terminal
                merged_counts = dict(agg_counts)
                for key, val in final.counts.items():
                    merged_counts[key] = merged_counts.get(key, 0) + val
                merged_failures = agg_failures + list(final.failures)
                merged_error = "; ".join(e for e in (*agg_errors, final.error) if e) or None
                return CourseResult(
                    course_id=course_id,
                    status=final.status,
                    counts=merged_counts,
                    elapsed_s=time.monotonic() - started,
                    error=merged_error,
                    format_results=final.format_results,
                    failures=merged_failures,
                )
            bundle = outcome.bundle
            log.info(
                "fetched from %s in %.1fs (formats=%s)",
                outcome.source_name,
                time.monotonic() - bundle_started,
                ",".join(export_formats),
            )

        # Step 3: emit.
        emit_started = time.monotonic()
        emit_target_bundle: CourseBundle
        emit_formats: list[ExportFormat]
        if bundle is not None:
            emit_target_bundle = bundle
            emit_formats = export_formats
        else:
            emit_target_bundle = CourseBundle(course={"id": course_id})
            fileszip_fmt: ExportFormat = "fileszip"
            emit_formats = [fileszip_fmt]
        emit_result = emit_from_bundle(
            emit_target_bundle,
            course_id,
            course_dir,
            export_formats=emit_formats,
            imscc_dir=staging_dir,
            regen_output=regen_output,
            dry_run=dry_run,
            theme=theme,
        )
        if emit_result.status not in ("SKIP_EXISTS", "DRY_RUN"):
            log.info(
                "emit %s in %.1fs",
                emit_result.status,
                time.monotonic() - emit_started,
            )

        # Step 4: merge.
        for key, val in emit_result.counts.items():
            agg_counts[key] = agg_counts.get(key, 0) + val
        agg_failures.extend(emit_result.failures)
        if emit_result.error:
            agg_errors.append(emit_result.error)

        final_status = _merge_status(canvas_status, emit_result.status)
        final_error = "; ".join(agg_errors) or None
        return CourseResult(
            course_id=course_id,
            status=final_status,
            counts=agg_counts,
            elapsed_s=time.monotonic() - started,
            error=final_error,
            format_results=emit_result.format_results,
            failures=agg_failures,
        )


def _merge_status(
    canvas: CourseStatus | None,
    emit: CourseStatus,
) -> CourseStatus:
    """Worst-of-both reconciliation between Canvas-API and bundle/emit statuses.

    Priority: FAILED > PARTIAL > NOT_FOUND > SKIP_EXISTS / DRY_RUN passthrough
    > OK. ``canvas=None`` means Canvas API was not attempted; in that case
    the emit status is the final status. The historical rule is preserved:
    a Canvas NOT_FOUND must not downgrade a successful CD2 emit, since the
    pipeline gracefully degrades when a course is visible in CD2 but not on
    Canvas.
    """
    if canvas is None:
        return emit
    if canvas == "FAILED" or emit == "FAILED":
        return "FAILED"
    if canvas == "PARTIAL" or emit == "PARTIAL":
        return "PARTIAL"
    # NOT_FOUND from Canvas with successful CD2 emit shouldn't poison the run.
    return emit
