"""Resolve `course_id → "<id> - <sanitized course_code>"` from the CD2 replica.

The identifier format follows the SQL pattern documented in GitHub issue #11
and used by downstream systems to slot exports into per-course folders:

    SUBSTR(
      CONCAT(cast(courses.id as varchar), ' - ',
             regexp_replace(courses.course_code, '[^a-zA-Z0-9 ]', '')),
      1, 128
    )

The output looks like ``12345 - DEPTV 200 001 2026SS``. Spaces are kept
because Canvas course codes commonly contain them; punctuation that the SQL
strips is also stripped by ``safe_folder_name`` so the database value matches
the filesystem name byte-for-byte.

This module is the single source of truth for the SQL and the sanitiser.
``scripts/organize_by_identifier.py`` and ``canvas-exporter pipeline`` both
import from here.
"""

from __future__ import annotations

import csv
import logging
import re
from pathlib import Path
from typing import Any

import psycopg

from canvas_export.model.rows import CourseRow
from canvas_export.postgres.client import validate_schema_name

log = logging.getLogger(__name__)

# Spaces are kept (the SQL emits them); strip anything else that's not safe
# across macOS/Linux/zip filenames.
_INVALID_FS = re.compile(r"[^A-Za-z0-9 ._-]+")

# Mirrors regexp_replace(course_code, '[^a-zA-Z0-9 ]', '', 'g') from the SQL.
_COURSE_CODE_PUNCT = re.compile(r"[^a-zA-Z0-9 ]")


def safe_folder_name(s: str) -> str:
    """Sanitise an identifier for filesystem use, preserving spaces."""
    cleaned = _INVALID_FS.sub("-", s).strip(" -_.")
    return cleaned or "unknown"


def identifier_from_course_row(
    course_row: CourseRow,
    *,
    use_cpe_naming: bool = False,
) -> str:
    """Build the ``"<id> - <sanitized course_code>"`` identifier in Python.

    The DB path uses :data:`_IDENTIFIER_SQL` (or :data:`_IDENTIFIER_SQL_CPE`
    when ``use_cpe_naming`` is true); this is the offline equivalent used by
    ``pipeline --replay-staging``. It mirrors the SQL byte-for-byte:

    - ``regexp_replace(<col>, '[^a-zA-Z0-9 ]', '', 'g')`` strips non
      alphanumeric / non-space characters from each appended column.
    - ``SUBSTR(..., 1, 128)`` caps the joined string at 128 characters.

    With ``use_cpe_naming``, the course ``name`` is appended as a third
    segment: ``"<id> - <code> - <name>"``. Missing ``course_code`` / ``name``
    are treated as empty (the SQL ``regexp_replace`` on NULL returns NULL,
    which ``CONCAT`` coerces to ``''``).
    """
    raw_code = course_row.get("course_code") or ""
    cleaned_code = _COURSE_CODE_PUNCT.sub("", raw_code)
    if use_cpe_naming:
        raw_name = course_row.get("name") or ""
        cleaned_name = _COURSE_CODE_PUNCT.sub("", raw_name)
        joined = f"{course_row.get('id')} - {cleaned_code} - {cleaned_name}"[:128]
    else:
        joined = f"{course_row.get('id')} - {cleaned_code}"[:128]
    return safe_folder_name(joined)


_IDENTIFIER_SQL = """
SELECT
    cast(id as varchar) AS course_id,
    SUBSTR(
        CONCAT(
            cast(id as varchar),
            ' - ',
            regexp_replace(course_code, '[^a-zA-Z0-9 ]', '', 'g')
        ),
        1,
        128
    ) AS course_identifier
FROM {schema}.courses
WHERE id = ANY(%(ids)s)
"""


_IDENTIFIER_SQL_CPE = """
SELECT
    cast(id as varchar) AS course_id,
    SUBSTR(
        CONCAT(
            cast(id as varchar),
            ' - ',
            regexp_replace(course_code, '[^a-zA-Z0-9 ]', '', 'g'),
            ' - ',
            regexp_replace(name, '[^a-zA-Z0-9 ]', '', 'g')
        ),
        1,
        128
    ) AS course_identifier
FROM {schema}.courses
WHERE id = ANY(%(ids)s)
"""


def fetch_identifiers(
    conn: psycopg.Connection[Any],
    schema: str,
    course_ids: list[str],
    *,
    use_cpe_naming: bool = False,
) -> dict[str, str]:
    """Return ``{course_id: course_identifier}`` for ids found in ``{schema}.courses``.

    With ``use_cpe_naming``, identifiers include the course name appended as
    a third ``" - "``-separated segment. Missing courses are silently absent
    from the result; the caller decides whether that's a warning or a hard
    error. The connection is borrowed for one query and not held.
    """
    validate_schema_name(schema)
    if not course_ids:
        return {}
    int_ids = [int(c) for c in course_ids]
    sql = _IDENTIFIER_SQL_CPE if use_cpe_naming else _IDENTIFIER_SQL
    with conn.cursor() as cur:
        cur.execute(sql.format(schema=schema), {"ids": int_ids})  # ty: ignore[invalid-argument-type]
        rows = cur.fetchall()
    return {str(cid): identifier for cid, identifier in rows}


def fetch_identifiers_from_url(
    url: str,
    schema: str,
    course_ids: list[str],
    *,
    use_cpe_naming: bool = False,
) -> dict[str, str]:
    """One-shot variant for callers that don't have a pooled connection.

    Opens a single psycopg connection, runs :func:`fetch_identifiers`, and
    closes it. Used by ``scripts/organize_by_identifier.py``; production
    callers should prefer the pooled form.
    """
    with psycopg.connect(url) as conn:
        return fetch_identifiers(conn, schema, course_ids, use_cpe_naming=use_cpe_naming)


def identifier_folder_name(course_id: str, id_map: dict[str, str]) -> str:
    """Resolve the per-course folder name for ``course_id``.

    Falls back to the bare ``course_id`` (sanitised) when the id is missing
    from the map or the mapped identifier is empty — keeps the pipeline
    producing output for courses that aren't in ``courses`` yet.
    """
    raw = id_map.get(course_id) or course_id
    return safe_folder_name(raw)


def write_mapping_csv(path: Path, course_ids: list[str], id_map: dict[str, str]) -> None:
    """Write a 2-column CSV (``course_id,course_identifier``) preserving input order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["course_id", "course_identifier"])
        for cid in course_ids:
            writer.writerow([cid, id_map.get(cid, "")])
