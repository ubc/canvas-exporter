"""``canvas-exporter pipeline`` — one-shot Canvas-API → CD2 emitter pipeline.

Each worker runs one course end-to-end through every applicable step:

  1. Canvas API → ``<staging>/<cid>.imscc`` (cartridge with ``web_resources/``
     blobs) and ``<staging>/<cid>-new-quizzes.json.gz`` (NQ sidecar). Only
     invoked when one of those files is missing or the corresponding
     ``--refresh`` kind is set.
  2. CD2 (Postgres or cached bundle) → fetch a ``CourseBundle``. The
     bundle cache ``<staging>/<cid>.json.gz`` is consulted first; Postgres
     is only contacted when the cache is missing/stale or ``--refresh``
     includes ``bundle``.
  3. Emit → ``<output-dir>/<course_identifier>/`` per-course folder with
     ``<cid>.mbz`` (and any of ``-html.zip`` / ``.xml.zip`` / ``-files.zip``
     requested via ``--format``). Output is rebuilt only when a staging
     file is newer than the existing output for one of the requested
     formats, or when ``--regen-output`` is passed.

A slow Canvas export only blocks its own course; other workers stream
through Canvas → bundle → emit in parallel.

With everything already cached and no ``--refresh``, the run touches
neither AWS, Postgres, nor Canvas — pure offline replay.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import click

from canvas_export.bundle import bundle_path, read_bundle
from canvas_export.bundle.io import BUNDLE_VERSION, BundleStale, bundle_version_of
from canvas_export.bundle.new_quizzes_io import sidecar_path
from canvas_export.config import CanvasApiConfig
from canvas_export.course_identifier import (
    fetch_identifiers,
    identifier_folder_name,
    identifier_from_course_row,
)
from canvas_export.emitters.html_site import DEFAULT_THEME, Theme, load_theme
from canvas_export.logging_setup import configure_logging
from canvas_export.orchestrator import CourseResult, export_course_full
from canvas_export.postgres.client import make_pool
from canvas_export.types import ExportFormat

from ._common import (
    _exit_with_summary,
    _normalize_formats,
    _resolve_postgres_config,
    parse_course_ids,
    parse_refresh,
)
from ._failures import _write_audit_log
from ._options import (
    audit_log_option,
    course_id_option,
    course_ids_file_option,
    dry_run_option,
    format_option,
    log_level_option,
    output_dir_option,
    refresh_option,
    regen_output_option,
    workers_option,
)
from ._runners import run_courses
from ._summary import _print_summary

log = logging.getLogger(__name__)


@click.command(name="pipeline")
@course_id_option
@course_ids_file_option
@output_dir_option
@click.option(
    "--staging-dir",
    default=None,
    type=click.Path(file_okay=False, path_type=Path),
    help=(
        "Where intermediate .imscc, NQ sidecar, and bundle-cache .json.gz "
        "files live. Emitter outputs (.mbz, -html.zip, .xml.zip, -files.zip) "
        "go directly to <output-dir>/<course_identifier>/. Defaults to "
        "<output-dir>/_staging."
    ),
)
@refresh_option
@regen_output_option
@click.option(
    "--aws-profile",
    default=None,
    envvar="AWS_PROFILE",
    help="AWS profile name (used by --postgres-secret-id to read Secrets Manager).",
)
@click.option(
    "--aws-region",
    default="us-east-1",
    envvar="AWS_REGION",
    show_default=True,
    help="AWS region (used by --postgres-secret-id).",
)
@click.option(
    "--postgres-url",
    default=None,
    envvar="POSTGRES_URL",
    help="postgresql:// DSN. Read from POSTGRES_URL env var (incl. .env).",
)
@click.option(
    "--postgres-secret-id",
    default=None,
    envvar="POSTGRES_SECRET_ID",
    help="AWS Secrets Manager secret id/ARN (RDS-format JSON).",
)
@click.option(
    "--postgres-schema",
    default="canvas",
    envvar="POSTGRES_SCHEMA",
    show_default=True,
    help="Postgres schema holding the Canvas tables.",
)
@click.option(
    "--canvas-base-url",
    default=None,
    envvar=["CANVAS_API_URL", "CANVAS_BASE_URL"],
    help=(
        "Canvas instance base URL, e.g. https://canvas.example.com. Read from "
        "CANVAS_API_URL (preferred) or CANVAS_BASE_URL (legacy alias)."
    ),
)
@click.option(
    "--brand",
    default=DEFAULT_THEME,
    show_default=True,
    metavar="NAME_OR_PATH",
    help=(
        "HTML-site theme: a built-in name ('generic', 'ubc') or a path "
        "to a custom theme.toml. Affects --format html only."
    ),
)
@click.option(
    "--canvas-poll-interval",
    default=5.0,
    show_default=True,
    type=float,
    help="Seconds between Canvas Content Export status polls.",
)
@click.option(
    "--canvas-poll-timeout",
    default=1800.0,
    show_default=True,
    type=float,
    help="Maximum seconds to wait for a single Canvas Content Export to finish.",
)
@click.option(
    "--canvas-lti-wait-timeout",
    default=30.0,
    show_default=True,
    type=float,
    help=(
        "Maximum seconds a course may stay in 'waiting_for_external_tool' "
        "before we abandon it (per-state cap layered under "
        "--canvas-poll-timeout). A stuck New Quizzes build then triggers a "
        "retry with NQ excluded, and the missing NQs are backfilled via "
        "the always-on /api/quiz/v1/ sidecar fetch."
    ),
)
@format_option
@workers_option
@log_level_option
@dry_run_option
@audit_log_option
def pipeline_cmd(
    course_id: str | None,
    course_ids_file: Path,
    output_dir: Path,
    staging_dir: Path | None,
    refresh: str | None,
    regen_output: bool,
    aws_profile: str | None,
    aws_region: str,
    postgres_url: str | None,
    postgres_secret_id: str | None,
    postgres_schema: str,
    canvas_base_url: str | None,
    brand: str,
    canvas_poll_interval: float,
    canvas_poll_timeout: float,
    canvas_lti_wait_timeout: float,
    export_formats_raw: tuple[str, ...],
    workers: int,
    log_level: str,
    dry_run: bool,
    audit_log: Path | None,
) -> None:
    """One-shot Canvas-API + CD2 pipeline keyed on identifier folders.

    \b
    Reads course ids from --course-ids-file or --course-id; each worker
    runs Canvas API → CD2 bundle → emit end-to-end for one course. Each
    step is auto-skipped when its staging artefact is already present
    and ``--refresh`` doesn't list its cache kind. Pass ``--refresh`` to
    force a fetch (bare = all; or ``--refresh=imscc,nq`` /
    ``--refresh=bundle``), or ``--regen-output`` to rebuild output even
    when the cache is no newer than the existing files.
    """
    configure_logging(log_level)
    dotenv_path = os.environ.pop("_CANVAS_EXPORT_DOTENV_LOADED_FROM", None)
    if dotenv_path:
        log.info("loaded environment from %s", dotenv_path)

    export_formats = _normalize_formats(export_formats_raw)
    if not export_formats:
        export_formats = _normalize_formats(("mbz", "html", "wxr", "fileszip"))

    refresh_set = parse_refresh(refresh)

    # Resolve --brand once; threaded into every per-course emit so workers
    # don't reload the theme file from disk.
    theme: Theme | None = None
    if "html" in export_formats:
        try:
            theme = load_theme(brand)
        except ValueError as exc:
            raise click.BadParameter(str(exc), param_hint="--brand") from exc

    if course_ids_file and course_id:
        raise click.BadParameter(
            "--course-ids-file and --course-id are mutually exclusive; choose one.",
            param_hint="--course-ids-file",
        )
    if course_id:
        course_ids = [course_id]
    elif course_ids_file:
        course_ids = parse_course_ids(course_ids_file)
    else:
        raise click.BadParameter(
            "--course-ids-file or --course-id is required.",
            param_hint="--course-ids-file",
        )
    if not course_ids:
        if course_ids_file is not None:
            click.echo(f"no course IDs found in {course_ids_file}", err=True)
        else:
            click.echo("no course IDs found", err=True)
        sys.exit(2)

    staging = staging_dir if staging_dir is not None else output_dir / "_staging"
    output_dir.mkdir(parents=True, exist_ok=True)
    staging.mkdir(parents=True, exist_ok=True)

    needs_canvas, needs_pg = _classify_needs(course_ids, staging, refresh_set, export_formats)

    # Canvas credentials: only required when at least one course needs an
    # imscc or NQ fetch (or --refresh asks for one). With everything
    # cached we never read CANVAS_API_TOKEN / CANVAS_API_URL.
    canvas_cfg: CanvasApiConfig | None = None
    if needs_canvas:
        if not canvas_base_url:
            click.echo(
                "--canvas-base-url (or CANVAS_API_URL / CANVAS_BASE_URL) "
                "is required.",
                err=True,
            )
            sys.exit(2)
        token = os.environ.get("CANVAS_API_TOKEN")
        if not token:
            click.echo("CANVAS_API_TOKEN environment variable is required.", err=True)
            sys.exit(2)
        canvas_cfg = CanvasApiConfig(
            base_url=canvas_base_url,
            token=token,
            poll_interval_s=canvas_poll_interval,
            poll_timeout_s=canvas_poll_timeout,
            lti_wait_timeout_s=canvas_lti_wait_timeout,
            export_type="common_cartridge",
        )

    # Postgres config only matters when at least one course needs a bundle
    # fetch; otherwise no pool, no AWS Secrets Manager call.
    pg_cfg = (
        _resolve_postgres_config(
            postgres_url, postgres_secret_id, postgres_schema, aws_region, aws_profile
        )
        if needs_pg
        else None
    )

    log.info(
        "pipeline: %d course(s) → %s (staging=%s, workers=%d, formats=%s, "
        "refresh=%s, regen-output=%s)",
        len(course_ids),
        output_dir,
        staging,
        workers,
        ",".join(export_formats),
        "{" + ",".join(sorted(refresh_set)) + "}" if refresh_set else "none",
        "yes" if regen_output else "no",
    )
    log.info("data sources:")
    if needs_canvas and canvas_cfg is not None:
        log.info("  canvas-api:    %s", canvas_cfg.base_url)
    else:
        log.info("  canvas-api:    (not required — all cached, no --refresh)")
    if needs_pg and pg_cfg is not None:
        log.info("  postgres:      %s", _describe_pg_url(pg_cfg.url, pg_cfg.schema))
        if postgres_secret_id:
            log.info(
                "    resolved via AWS Secrets Manager: secret=%s region=%s profile=%s",
                postgres_secret_id,
                aws_region,
                aws_profile or "(default)",
            )
    else:
        log.info("  postgres:      (not required — bundle cache covers every course)")
    log.info("  staging:       %s", staging)
    log.info("  output:        %s", output_dir)

    run_started = time.monotonic()
    pool = make_pool(pg_cfg, workers) if pg_cfg is not None else None
    try:
        # Pre-flight identifier resolution. With Postgres available, one
        # query on one connection; otherwise build the map from bundles on
        # disk so folder names match what the DB would have produced.
        if pool is not None and pg_cfg is not None:
            with pool.connection() as conn:
                id_map = fetch_identifiers(conn, pg_cfg.schema, course_ids)
            missing = [c for c in course_ids if c not in id_map]
            if missing:
                log.warning(
                    "%d course id(s) not in %s.courses; falling back to plain <course_id>/ "
                    "folder names: %s%s",
                    len(missing),
                    pg_cfg.schema,
                    ", ".join(missing[:10]),
                    "" if len(missing) <= 10 else f" (and {len(missing) - 10} more)",
                )
        else:
            id_map = _identifiers_from_staging(course_ids, staging)
            missing = [c for c in course_ids if c not in id_map]
            if missing:
                log.warning(
                    "%d course id(s) have no <cid>.json.gz in %s; falling back to "
                    "plain <course_id>/ folder names for: %s%s",
                    len(missing),
                    staging,
                    ", ".join(missing[:10]),
                    "" if len(missing) <= 10 else f" (and {len(missing) - 10} more)",
                )
        folder_map = {cid: identifier_folder_name(cid, id_map) for cid in course_ids}

        # Each worker runs Canvas API → bundle → emit end-to-end for one
        # course. A slow Canvas export only blocks its own course; other
        # workers stream through every step in parallel.
        captured_canvas_cfg = canvas_cfg
        captured_pool = pool
        captured_schema = pg_cfg.schema if pg_cfg is not None else None
        course_total = len(course_ids)
        course_positions = {cid: i + 1 for i, cid in enumerate(course_ids)}

        def _do_one(cid: str) -> CourseResult:
            canvas_factory = None
            if captured_canvas_cfg is not None:
                from canvas_export.canvas_api.client import make_canvas

                def canvas_factory():  # noqa: F811 — local closure
                    assert captured_canvas_cfg is not None
                    return make_canvas(captured_canvas_cfg)

            return export_course_full(
                cid,
                output_dir / folder_map[cid],
                staging,
                export_formats=export_formats,
                refresh=refresh_set,
                regen_output=regen_output,
                canvas_factory=canvas_factory,
                canvas_cfg=captured_canvas_cfg,
                pg_pool=captured_pool,
                pg_schema=captured_schema,
                dry_run=dry_run,
                course_index=course_positions[cid],
                course_total=course_total,
                theme=theme,
            )

        results = run_courses(course_ids, output_dir, workers, _do_one)
        _finalize(results, course_ids, output_dir, audit_log, run_started)
    finally:
        if pool is not None:
            with contextlib.suppress(Exception):  # pragma: no cover
                pool.close()


def _classify_needs(
    course_ids: list[str],
    staging: Path,
    refresh: frozenset[str],
    export_formats: list[ExportFormat],
) -> tuple[bool, bool]:
    """Return ``(needs_canvas, needs_pg)`` based on staging state + refresh set.

    Pure-fileszip runs never need Postgres (no bundle is read). Canvas
    creds are required when any course is missing its imscc/NQ sidecar
    or the user opted into refetching either.
    """
    needs_canvas = "imscc" in refresh or "nq" in refresh
    needs_bundle = bool(set(export_formats) - {"fileszip"})
    needs_pg = needs_bundle and "bundle" in refresh
    if needs_canvas and (needs_pg or not needs_bundle):
        return needs_canvas, needs_pg

    for cid in course_ids:
        if not needs_canvas:
            imscc = staging / f"{cid}.imscc"
            nq = sidecar_path(staging, cid)
            try:
                imscc_ok = imscc.exists() and imscc.stat().st_size > 0
            except OSError:
                imscc_ok = False
            if not imscc_ok or not nq.exists():
                needs_canvas = True
        if needs_bundle and not needs_pg:
            version = bundle_version_of(staging, cid)
            if version is None or version != BUNDLE_VERSION:
                needs_pg = True
        if needs_canvas and (needs_pg or not needs_bundle):
            break
    return needs_canvas, needs_pg


def _describe_pg_url(url: str, schema: str) -> str:
    """Render a Postgres DSN as ``user@host:port/db schema=<schema>`` (password stripped)."""
    try:
        parsed = urlparse(url)
    except Exception:
        return f"<unparseable dsn> schema={schema}"
    host = parsed.hostname or "?"
    port = f":{parsed.port}" if parsed.port else ""
    user = f"{parsed.username}@" if parsed.username else ""
    db = parsed.path.lstrip("/") or "?"
    return f"{user}{host}{port}/{db} schema={schema}"


def _identifiers_from_staging(course_ids: list[str], staging: Path) -> dict[str, str]:
    """Build the same ``id → "<id> - <course_code>"`` map from staged bundles.

    Used when Postgres isn't configured (all bundles cached) so folder
    names still match what the DB would have produced.
    """
    id_map: dict[str, str] = {}
    for cid in course_ids:
        path = bundle_path(staging, cid)
        if not path.exists():
            continue
        try:
            bundle = read_bundle(staging, cid)
        except BundleStale as e:
            log.warning("course %s: %s — folder name falls back to bare id", cid, e)
            continue
        except Exception as e:  # pragma: no cover — surfaced as plain warning
            log.warning("could not read bundle %s for identifier: %s", path, e)
            continue
        id_map[cid] = identifier_from_course_row(bundle.course)
    return id_map


def _finalize(
    results: list[CourseResult],
    course_ids: list[str],
    output_dir: Path,
    audit_log: Path | None,
    run_started: float,
) -> None:
    """Print summaries, write audit log, then exit."""
    wall = time.monotonic() - run_started
    _print_summary(results, output_dir, wall)
    _write_audit_log(audit_log, results)
    _exit_with_summary(results, course_ids, output_dir)
