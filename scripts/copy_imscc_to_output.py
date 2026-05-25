"""Copy ``<staging>/<course_id>.imscc`` files into their per-course output folders.

Pipeline output folders are named ``<course_id> - <course_code>`` (or bare
``<course_id>`` when CD2 had no row for the course). The staged imscc files
live at ``<staging>/<course_id>.imscc``. This script walks staging, finds
each imscc's matching per-course folder under ``--output-dir``, and copies
the imscc into that folder.

No Postgres connection needed — folder names are read straight from disk,
so the script only depends on a pipeline run having already created the
output folders.

Usage:
    uv run python scripts/copy_imscc_to_output.py \\
        --staging-dir exports/_staging \\
        --output-dir exports/

    # Preview without copying:
    uv run python scripts/copy_imscc_to_output.py \\
        --staging-dir exports/_staging \\
        --output-dir exports/ \\
        --dry-run
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path

import click

from canvas_export.logging_setup import configure_logging

log = logging.getLogger(__name__)


def _folder_for_course(output_dir: Path, course_id: str) -> Path | None:
    """Find the per-course output folder for ``course_id``.

    Pipeline names folders as either ``<course_id> - <course_code>`` (when
    CD2 had a matching row) or bare ``<course_id>`` (fallback). Returns the
    first match found, or ``None`` if neither exists. Matching is exact for
    the bare case and ``startswith("<cid> ")`` for the prefixed case to
    avoid ``"123"`` matching ``"1234 - …"``.
    """
    bare = output_dir / course_id
    if bare.is_dir():
        return bare
    prefix = f"{course_id} "
    matches = sorted(p for p in output_dir.iterdir() if p.is_dir() and p.name.startswith(prefix))
    if not matches:
        return None
    if len(matches) > 1:
        log.warning(
            "course %s: multiple matching folders, picking %s (others: %s)",
            course_id,
            matches[0].name,
            ", ".join(m.name for m in matches[1:]),
        )
    return matches[0]


@click.command()
@click.option(
    "--staging-dir",
    required=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Where <course_id>.imscc files live (typically exports/_staging).",
)
@click.option(
    "--output-dir",
    required=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Per-course output root containing <course_id> - <course_code>/ folders.",
)
@click.option(
    "--force",
    is_flag=True,
    help="Overwrite an existing <course_id>.imscc in the target folder.",
)
@click.option(
    "--hardlink",
    is_flag=True,
    help=(
        "Hardlink instead of copy when staging and target are on the same volume "
        "and the filesystem supports it. Falls back to copy otherwise."
    ),
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print copies without performing them.",
)
@click.option(
    "--log-level",
    default="INFO",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
    show_default=True,
)
def main(
    staging_dir: Path,
    output_dir: Path,
    force: bool,
    hardlink: bool,
    dry_run: bool,
    log_level: str,
) -> None:
    configure_logging(log_level)

    imsccs = sorted(staging_dir.glob("*.imscc"))
    if not imsccs:
        log.warning("no .imscc files found in %s", staging_dir)
        sys.exit(0)

    log.info("found %d .imscc file(s) in %s", len(imsccs), staging_dir)

    staging_dev = staging_dir.stat().st_dev
    output_dev = output_dir.stat().st_dev
    cross_volume = staging_dev != output_dev
    if hardlink and cross_volume:
        log.warning(
            "--hardlink requested but staging (%s) and output (%s) are on different volumes; "
            "falling back to copy",
            staging_dir,
            output_dir,
        )

    linked = 0
    copied = 0
    skipped_no_folder = 0
    skipped_exists = 0
    for src in imsccs:
        course_id = src.stem
        target_folder = _folder_for_course(output_dir, course_id)
        if target_folder is None:
            log.warning(
                "course %s: no matching folder in %s, leaving imscc in staging",
                course_id,
                output_dir,
            )
            skipped_no_folder += 1
            continue

        dst = target_folder / src.name
        if dst.exists() and not force:
            log.info(
                "%s: target %s already exists, skipping (--force to overwrite)", course_id, dst
            )
            skipped_exists += 1
            continue

        try_link = hardlink and not cross_volume
        verb = (
            ("would hardlink" if try_link else "would copy")
            if dry_run
            else ("hardlinking" if try_link else "copying")
        )
        log.info("%s %s -> %s/%s", verb, src.name, target_folder.name, src.name)
        if dry_run:
            if try_link:
                linked += 1
            else:
                copied += 1
            continue

        if dst.exists():
            dst.unlink()

        if try_link:
            try:
                os.link(str(src), str(dst))
                linked += 1
                continue
            except OSError as exc:
                log.warning("%s: hardlink failed (%s); falling back to copy", course_id, exc)

        shutil.copy2(str(src), str(dst))
        copied += 1

    if hardlink:
        summary_verb = "would place" if dry_run else "placed"
        log.info(
            "%s %d file(s) (%d hardlinked, %d copied); %d had no matching folder; "
            "%d already in place",
            summary_verb,
            linked + copied,
            linked,
            copied,
            skipped_no_folder,
            skipped_exists,
        )
    else:
        summary_verb = "would copy" if dry_run else "copied"
        log.info(
            "%s %d file(s); %d had no matching folder; %d already in place",
            summary_verb,
            copied,
            skipped_no_folder,
            skipped_exists,
        )


if __name__ == "__main__":
    main()
