"""Shared helpers used by every CLI subcommand.

Course-id parsing, format normalization, and small formatting utilities live
here so each command module can stay focused on its own argument surface.
"""

from __future__ import annotations

import csv
import logging
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast, get_args

import click

from canvas_export.types import ExportFormat

if TYPE_CHECKING:
    from canvas_export.config import PostgresConfig
    from canvas_export.orchestrator import CourseResult

log = logging.getLogger(__name__)

_VALID_FORMATS: frozenset[str] = frozenset(get_args(ExportFormat))

_VALID_REFRESH_KINDS: frozenset[str] = frozenset({"imscc", "nq", "bundle"})


def parse_refresh(raw: str | None) -> frozenset[str]:
    """Parse the --refresh value into a set of cache-kind tokens.

    ``None`` (flag absent) returns an empty set. The bare ``--refresh``
    form supplies the sentinel ``"all"`` (Click ``flag_value="all"``),
    which expands to every kind.
    """
    if raw is None:
        return frozenset()
    pieces = [p.strip().lower() for p in raw.split(",") if p.strip()]
    if not pieces:
        return frozenset()
    if any(p == "all" for p in pieces):
        return frozenset(_VALID_REFRESH_KINDS)
    invalid = [p for p in pieces if p not in _VALID_REFRESH_KINDS]
    if invalid:
        raise click.BadParameter(
            f"invalid --refresh kind(s) {','.join(invalid)!r}; "
            f"valid kinds are {','.join(sorted(_VALID_REFRESH_KINDS))} or 'all'.",
            param_hint="--refresh",
        )
    return frozenset(pieces)

_FORMAT_HELP = (
    "Output format: html (static HTML site -html.zip), wxr (WordPress WXR .xml.zip), "
    "mbz (Moodle 4.5 native backup .mbz), or fileszip (emit "
    "<course_id>-files.zip from the matching .imscc's web_resources/). "
    "Pass repeatedly or comma-separate to enable multiple "
    "(e.g. --format html --format mbz, or --format html,mbz,fileszip)."
)


def _normalize_formats(raw: tuple[str, ...]) -> list[ExportFormat]:
    seen: list[ExportFormat] = []
    for item in raw:
        for piece in item.split(","):
            piece = piece.strip().lower()
            if not piece:
                continue
            if piece not in _VALID_FORMATS:
                raise click.BadParameter(
                    f"invalid format {piece!r}; choose from {', '.join(sorted(_VALID_FORMATS))}",
                    param_hint="--format",
                )
            fmt = cast(ExportFormat, piece)
            if fmt not in seen:
                seen.append(fmt)
    return seen


def parse_course_mapping(path: Path) -> list[tuple[int, str]]:
    """Read a CSV with ``id`` and ``course_identifier`` columns.

    Returns a list of ``(course_id, identifier)`` tuples in file order. The
    identifier is used verbatim as the per-course output folder name in
    ``canvas-exporter submissions`` (see ``submissions/paths.py::course_dir``).

    Raises ``click.BadParameter`` if the file is missing or its header lacks
    the required columns; logs (and skips) rows whose ``id`` isn't an
    integer.
    """
    if not path.exists():
        raise click.BadParameter(f"--course-mapping not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = {(name or "").strip().lower() for name in (reader.fieldnames or [])}
        if "id" not in fields or "course_identifier" not in fields:
            raise click.BadParameter(
                f"--course-mapping CSV must have 'id' and 'course_identifier' columns; "
                f"found {sorted(fields)}"
            )
        out: list[tuple[int, str]] = []
        for row in reader:
            raw_id = (row.get("id") or row.get("ID") or "").strip()
            ident = (row.get("course_identifier") or row.get("Course_Identifier") or "").strip()
            if not raw_id:
                continue
            try:
                cid = int(raw_id)
            except ValueError:
                log.warning("ignoring non-integer id in mapping: %r", raw_id)
                continue
            if not ident:
                log.warning(
                    "course %s has blank course_identifier — falling back to default name",
                    cid,
                )
            out.append((cid, ident))
    return out


def parse_course_ids(path: Path) -> list[str]:
    """Read a course-id file. Auto-detects CSV (first column) vs one-per-line.

    Lines starting with `#` and blank lines are ignored. Duplicate IDs are
    deduped (first occurrence wins) with a warning so the operator can fix
    the source file.
    """
    raw = path.read_text(encoding="utf-8").splitlines()
    lines = [ln.strip() for ln in raw if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        return []
    first = lines[0]
    first_cell = first.split(",", 1)[0].strip().lower().replace(" ", "_")
    has_header = first_cell == "course_id"
    is_csv = "," in first or has_header

    ids: list[str] = []
    if not is_csv:
        ids = lines
    elif has_header:
        reader = csv.DictReader(lines)
        ids = []
        for row in reader:
            for k, v in row.items():
                if k and k.lower().replace(" ", "_") == "course_id" and v:
                    ids.append(v.strip())
                    break
        ids = [i for i in ids if i]
    else:
        reader2 = csv.reader(lines)
        ids = []
        for row in reader2:
            if row and row[0].strip():
                ids.append(row[0].strip())

    return _dedupe_with_warning(ids, path)


def _dedupe_with_warning(ids: list[str], path: Path) -> list[str]:
    """Return ids with duplicates removed (first occurrence wins).

    Emits a warning naming the duplicated IDs so the operator can correct
    the source file — duplicates usually mean a CSV-prep mistake (a course
    listed twice, or the same id under two columns).
    """
    counts: dict[str, int] = {}
    deduped: list[str] = []
    for cid in ids:
        if cid in counts:
            counts[cid] += 1
        else:
            counts[cid] = 1
            deduped.append(cid)

    dupes = [(cid, n) for cid, n in counts.items() if n > 1]
    if dupes:
        examples = ", ".join(f"{cid} (x{n})" for cid, n in dupes[:5])
        more = f", and {len(dupes) - 5} more" if len(dupes) > 5 else ""
        log.warning(
            "%s contains %d duplicate course id(s): %s%s — deduping (%d unique to process)",
            path,
            len(dupes),
            examples,
            more,
            len(deduped),
        )
    return deduped


# Re-export so existing callers (cli._runners, tests) keep working.
from canvas_export._sort import course_id_sort_key  # noqa: E402, F401


def _resolve_postgres_config(
    postgres_url: str | None,
    postgres_secret_id: str | None,
    postgres_schema: str,
    aws_region: str,
    aws_profile: str | None,
) -> PostgresConfig:
    """Build a :class:`PostgresConfig` from one of ``--postgres-url`` or
    ``--postgres-secret-id``.

    Raises ``click.BadParameter`` if neither (or both) is set. Resolves
    Secrets-Manager-backed credentials at startup so the rest of the run
    works with a static DSN.
    """
    from canvas_export.config import PostgresConfig
    from canvas_export.postgres.client import resolve_secret_url

    if not postgres_url and not postgres_secret_id:
        raise click.BadParameter(
            "--postgres-url (or POSTGRES_URL env var) or --postgres-secret-id is required.",
            param_hint="--postgres-url",
        )
    if postgres_url and postgres_secret_id:
        raise click.BadParameter(
            "set --postgres-url OR --postgres-secret-id, not both",
            param_hint="--postgres-url",
        )
    if postgres_secret_id:
        log.info("resolving postgres credentials from secret %s", postgres_secret_id)
        url = resolve_secret_url(postgres_secret_id, aws_region, aws_profile)
    else:
        assert postgres_url is not None  # narrowed by the checks above
        url = postgres_url
    return PostgresConfig(url=url, schema=postgres_schema)


def _exit_with_summary(
    results: list[CourseResult], course_ids: list[str], output_dir: Path
) -> None:
    """Emit a final-line warning and exit non-zero if any course failed or the
    run was interrupted.

    Lives here (not in ``export.py``) so every export-style command exits
    with the same convention: 130 for SIGINT, 1 for failures, 0 otherwise.
    """
    from canvas_export.shutdown import shutdown_event

    from ._failures import _failed_dir

    if shutdown_event.is_set():
        log.warning(
            "Run interrupted by signal — %d course(s) processed, %d not started. "
            "Rerun the same command to resume; completed courses will be skipped.",
            len(results),
            len(course_ids) - len(results),
        )
        # 128 + SIGINT(2) = 130, the standard convention for Ctrl-C exits.
        sys.exit(130)
    if any(r.status in ("FAILED", "PARTIAL") for r in results):
        log.warning(
            "%d course(s) had failures; see %s",
            sum(1 for r in results if r.status in ("FAILED", "PARTIAL")),
            _failed_dir(output_dir) / "failures.log",
        )
        sys.exit(1)


def _fmt_duration(seconds: float) -> str:
    """Compact human-readable duration: 12.3s / 5m 34s / 1h 23m."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    total = int(round(seconds))
    minutes, sec = divmod(total, 60)
    if minutes < 60:
        return f"{minutes}m {sec:02d}s"
    hours, mins = divmod(minutes, 60)
    return f"{hours}h {mins:02d}m"
