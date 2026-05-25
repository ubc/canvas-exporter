"""One-shot: rename per-course folders from <id> - <code>/ to <id> - <code> - <name>/.

Walks staged ``<staging>/<cid>.json.gz`` bundles to look up each course's
name, then renames the matching ``<output_dir>/<old>/`` to
``<output_dir>/<new>/``. Idempotent: a folder already at the CPE name is
skipped, as is a course whose name strip is empty (no rename needed).

Usage:
    uv run python scripts/rename_to_cpe_naming.py \\
        --output-dir exports/ \\
        [--staging-dir exports/_staging/] \\
        [--dry-run]
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import click
import dotenv

from canvas_export.bundle import read_bundle
from canvas_export.course_identifier import (
    identifier_folder_name,
    identifier_from_course_row,
)
from canvas_export.logging_setup import configure_logging

log = logging.getLogger(__name__)


@click.command()
@click.option(
    "--output-dir",
    required=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Per-course folders live here (the same --output-dir used by `canvas-exporter pipeline`).",
)
@click.option(
    "--staging-dir",
    default=None,
    type=click.Path(file_okay=False, path_type=Path),
    help=(
        "Where <cid>.json.gz bundles live. Defaults to <output-dir>/_staging. "
        "A bundle is required to look up each course's name."
    ),
)
@click.option("--dry-run", is_flag=True, help="Print renames without performing them.")
@click.option(
    "--log-level",
    default="INFO",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
    show_default=True,
)
def main(
    output_dir: Path,
    staging_dir: Path | None,
    dry_run: bool,
    log_level: str,
) -> None:
    configure_logging(log_level)
    staging = staging_dir if staging_dir is not None else output_dir / "_staging"
    if not staging.is_dir():
        click.echo(f"staging dir not found: {staging}", err=True)
        sys.exit(2)

    bundles = sorted(staging.glob("*.json.gz"))
    bundles = [b for b in bundles if not b.name.endswith("-new-quizzes.json.gz")]
    if not bundles:
        click.echo(f"no <cid>.json.gz bundles found in {staging}", err=True)
        sys.exit(2)

    log.info("found %d bundle(s) in %s", len(bundles), staging)

    renamed = 0
    already_cpe = 0
    skipped_no_old = 0
    collisions = 0
    name_empty = 0
    bundle_errors = 0

    for bp in bundles:
        cid = bp.name.removesuffix(".json.gz")
        try:
            bundle = read_bundle(staging, cid)
        except Exception as exc:
            log.warning("course %s: bundle read failed (%s); skipping", cid, exc)
            bundle_errors += 1
            continue

        old_id = identifier_from_course_row(bundle.course, use_cpe_naming=False)
        new_id = identifier_from_course_row(bundle.course, use_cpe_naming=True)

        old_folder_name = identifier_folder_name(cid, {cid: old_id})
        new_folder_name = identifier_folder_name(cid, {cid: new_id})

        if old_folder_name == new_folder_name:
            # Empty name, or both forms collapsed to the same string.
            name_empty += 1
            continue

        old_dir = output_dir / old_folder_name
        new_dir = output_dir / new_folder_name

        if new_dir.exists():
            already_cpe += 1
            continue
        if not old_dir.exists():
            skipped_no_old += 1
            continue

        verb = "would rename" if dry_run else "renaming"
        log.info("%s %s -> %s", verb, old_folder_name, new_folder_name)
        if dry_run:
            renamed += 1
            continue

        try:
            os.rename(old_dir, new_dir)
            renamed += 1
        except OSError as exc:
            log.warning("course %s: rename failed (%s)", cid, exc)
            collisions += 1

    summary_verb = "would rename" if dry_run else "renamed"
    log.info(
        "%s %d folder(s); %d already on CPE name; %d had no old folder; "
        "%d had empty name (no change needed); %d bundle read errors; %d rename errors",
        summary_verb,
        renamed,
        already_cpe,
        skipped_no_old,
        name_empty,
        bundle_errors,
        collisions,
    )


if __name__ == "__main__":
    path = dotenv.find_dotenv(usecwd=True)
    if path:
        dotenv.load_dotenv(path, override=False)
        os.environ.setdefault("_CANVAS_EXPORT_DOTENV_LOADED_FROM", path)
    main()
