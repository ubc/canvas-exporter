"""Reusable Click option decorators shared across export-style commands.

Each command applies whichever of these match its surface — the goal is to
keep flag names, defaults, and help text consistent without repeating them.
"""

from __future__ import annotations

from pathlib import Path

import click

from ._common import _FORMAT_HELP, _VALID_REFRESH_KINDS


def course_ids_file_option(f):
    return click.option(
        "--course-ids-file",
        default=None,
        type=click.Path(exists=True, dir_okay=False, path_type=Path),
        help="File of Canvas course IDs (CSV or one-per-line). Mutually exclusive with --course-id.",
    )(f)


def course_id_option(f):
    return click.option(
        "--course-id",
        default=None,
        type=str,
        help="Single Canvas course ID. Mutually exclusive with --course-ids-file.",
    )(f)


def output_dir_option(f):
    return click.option(
        "--output-dir",
        default=Path("./exports"),
        type=click.Path(file_okay=False, path_type=Path),
        show_default=True,
        help="Where output files are written.",
    )(f)


def workers_option(f):
    return click.option(
        "--workers",
        default=1,
        show_default=True,
        type=click.IntRange(min=1),
        help="Number of courses to process in parallel. 1 = sequential.",
    )(f)


def regen_output_option(f):
    return click.option(
        "--regen-output",
        is_flag=True,
        default=False,
        help=(
            "Regenerate per-course output unconditionally, even when the cached "
            "staging files (.imscc, NQ sidecar, bundle) are no newer than the "
            "existing output. Default behaviour rebuilds output only when any "
            "staging file is newer than the output (mtime comparison)."
        ),
    )(f)


def refresh_option(f):
    return click.option(
        "--refresh",
        default=None,
        is_flag=False,
        flag_value="all",
        metavar="[KIND[,KIND...]]",
        help=(
            "Force a refetch of one or more staged caches. Bare --refresh "
            "refetches everything (imscc, NQ sidecar, bundle); pass a comma-"
            "separated subset (e.g. --refresh=bundle or --refresh=imscc,nq) "
            "to refetch only those. Without --refresh, any cached file "
            "present is reused as-is and only missing/stale caches trigger "
            "a fetch. Valid kinds: " + ",".join(sorted(_VALID_REFRESH_KINDS)) + "."
        ),
    )(f)


def log_level_option(f):
    return click.option(
        "--log-level",
        default="INFO",
        type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
        show_default=True,
    )(f)


def dry_run_option(f):
    return click.option(
        "--dry-run",
        is_flag=True,
        default=False,
        help="Plan only; log what would happen; produce no files.",
    )(f)


def audit_log_option(f):
    return click.option(
        "--audit-log",
        default=None,
        type=click.Path(dir_okay=False, path_type=Path),
        help="Optional JSONL file: one record per course.",
    )(f)


def format_option(f):
    return click.option(
        "--format",
        "export_formats_raw",
        default=(),
        multiple=True,
        help=_FORMAT_HELP,
    )(f)
