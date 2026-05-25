"""Build a course-id -> identifier mapping CSV from Postgres, and (optionally)
copy exported `course_id.*` files into per-identifier subfolders.

The identifier matches the SQL pattern shared with ``canvas-exporter pipeline``
(see :mod:`canvas_export.course_identifier`). It looks like
``12345 - DEPTV 200 001 2026SS``. The folder name uses only the part after
`` - `` (e.g. ``DEPTV 200 001 2026SS``).

Usage:
    uv run python scripts/organize_by_identifier.py \\
        --course-ids-file ids.csv \\
        --mapping-csv mapping.csv \\
        --source-dir exports/   # optional; if set, files are copied
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path

import click
import dotenv

from canvas_export.cli import parse_course_ids
from canvas_export.course_identifier import (
    fetch_identifiers_from_url,
    safe_folder_name,
    write_mapping_csv,
)
from canvas_export.logging_setup import configure_logging
from canvas_export.postgres.client import resolve_secret_url

log = logging.getLogger(__name__)


def organize_files(
    source_dir: Path,
    mapping: dict[str, str],
    dry_run: bool,
) -> tuple[int, int]:
    """Copy `<course_id>.*` files into `<course_code>/<course_id>.*` subfolders.

    The folder name uses the cleaned course_code portion of the identifier
    (i.e. the part after ` - `), so `12345 - DEPTV 200 001 2026SS` becomes
    `DEPTV 200 001 2026SS/`.

    Returns (copied, skipped). Skipped covers course IDs that had no matching
    files in source_dir or had no identifier.
    """
    copied = 0
    skipped = 0
    for cid, identifier in mapping.items():
        if not identifier:
            log.warning("course %s: no identifier in DB, leaving files in place", cid)
            skipped += 1
            continue
        # Match exactly `<cid>.<ext>` (and `<cid>.something.zip`), not `1234567.x`
        # when looking for `1234`. glob() with `<cid>.*` does that for us — `*`
        # in a glob doesn't cross the leading dot.
        matches = sorted(source_dir.glob(f"{cid}.*"))
        if not matches:
            skipped += 1
            continue
        # Strip the leading `<cid> - ` prefix; fall back to the full identifier
        # if it's missing (e.g. malformed DB row).
        _, sep, code = identifier.partition(" - ")
        folder_label = code if sep else identifier
        target_dir = source_dir / safe_folder_name(folder_label)
        if not dry_run:
            target_dir.mkdir(parents=True, exist_ok=True)
        for src in matches:
            dst = target_dir / src.name
            if dst.exists():
                log.warning("skip %s: target %s already exists", src, dst)
                continue
            log.info("%s -> %s", src.name, f"{target_dir.name}/{src.name}")
            if not dry_run:
                shutil.copy2(str(src), str(dst))
            copied += 1
    return copied, skipped


@click.command()
@click.option(
    "--course-ids-file",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="File of Canvas course IDs (CSV or one-per-line).",
)
@click.option(
    "--mapping-csv",
    required=True,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Output CSV: course_id,course_identifier.",
)
@click.option(
    "--postgres-url",
    default=None,
    envvar="POSTGRES_URL",
    help="postgresql:// DSN (or set POSTGRES_URL).",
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
)
@click.option("--aws-profile", default=None, envvar="AWS_PROFILE")
@click.option("--aws-region", default="us-east-1", envvar="AWS_REGION", show_default=True)
@click.option(
    "--source-dir",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="If set, copy files matching <course_id>.* into <course_code>/ subfolders here.",
)
@click.option("--dry-run", is_flag=True, help="Print copies without performing them.")
@click.option(
    "--log-level",
    default="INFO",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
    show_default=True,
)
def main(
    course_ids_file: Path,
    mapping_csv: Path,
    postgres_url: str | None,
    postgres_secret_id: str | None,
    postgres_schema: str,
    aws_profile: str | None,
    aws_region: str,
    source_dir: Path | None,
    dry_run: bool,
    log_level: str,
) -> None:
    configure_logging(log_level)
    if postgres_url and postgres_secret_id:
        raise click.BadParameter(
            "set --postgres-url OR --postgres-secret-id, not both",
            param_hint="--postgres-url",
        )
    if not postgres_url and not postgres_secret_id:
        raise click.BadParameter(
            "either --postgres-url or --postgres-secret-id is required",
            param_hint="--postgres-url",
        )

    if postgres_secret_id:
        log.info("resolving postgres credentials from secret %s", postgres_secret_id)
        url = resolve_secret_url(postgres_secret_id, aws_region, aws_profile)
    else:
        assert postgres_url is not None  # narrowed by the check above
        url = postgres_url

    course_ids = parse_course_ids(course_ids_file)
    if not course_ids:
        click.echo(f"no course IDs found in {course_ids_file}", err=True)
        sys.exit(2)
    log.info("looking up identifiers for %d course id(s)", len(course_ids))

    mapping = fetch_identifiers_from_url(url, postgres_schema, course_ids)
    missing = [c for c in course_ids if c not in mapping]
    if missing:
        log.warning(
            "%d course id(s) not found in %s.courses: %s%s",
            len(missing),
            postgres_schema,
            ", ".join(missing[:10]),
            "" if len(missing) <= 10 else f" (and {len(missing) - 10} more)",
        )

    write_mapping_csv(mapping_csv, course_ids, mapping)
    log.info("wrote %s (%d row(s))", mapping_csv, len(course_ids))

    if source_dir is not None:
        # Build a mapping ordered by the input course_ids so logs are predictable.
        ordered = {cid: mapping.get(cid, "") for cid in course_ids}
        copied, skipped = organize_files(source_dir, ordered, dry_run)
        verb = "would copy" if dry_run else "copied"
        log.info("%s %d file(s); skipped %d course id(s) with no matches", verb, copied, skipped)


if __name__ == "__main__":
    path = dotenv.find_dotenv(usecwd=True)
    if path:
        dotenv.load_dotenv(path, override=False)
        os.environ.setdefault("_CANVAS_EXPORT_DOTENV_LOADED_FROM", path)
    main()
