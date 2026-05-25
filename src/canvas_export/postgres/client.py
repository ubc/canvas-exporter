from __future__ import annotations

import contextlib
import json
import logging
import re
from typing import Any
from urllib.parse import quote

import psycopg
from psycopg_pool import ConnectionPool

from canvas_export import queries
from canvas_export.config import PostgresConfig
from canvas_export.course_bundle import CourseBundle, CourseNotFound
from canvas_export.queries import (
    ASSESSMENT_QUESTION_ATTACHMENTS_SQL,
    ASSESSMENT_QUESTION_BANKS_SQL,
    ASSESSMENT_QUESTIONS_SQL,
    ASSIGNMENT_GROUPS_SQL,
    ASSIGNMENT_OVERRIDES_SQL,
    ASSIGNMENTS_SQL,
    ATTACHMENTS_SQL,
    COURSE_SECTIONS_SQL,
    COURSE_SQL,
    DISCUSSIONS_SQL,
    ENROLLMENT_TERM_SQL,
    EXTERNAL_TOOLS_SQL,
    FOLDERS_SQL,
    GRADING_STANDARDS_SQL,
    LEARNING_OUTCOME_GROUPS_SQL,
    LEARNING_OUTCOMES_SQL,
    MODULE_ITEMS_SQL,
    MODULES_SQL,
    OUTCOME_LINKS_SQL,
    PAGES_SQL,
    QUIZ_GROUPS_SQL,
    QUIZ_QUESTIONS_SQL,
    QUIZZES_SQL,
    RUBRIC_ASSOCIATIONS_SQL,
    RUBRICS_SQL,
    WIKI_SQL,
)

log = logging.getLogger(__name__)

_SCHEMA_NAME_RE = re.compile(r"\A[A-Za-z0-9_]+\Z")

# Order matters only for caller readability; pipeline mode lets the server
# process them concurrently. Course is fetched separately so CourseNotFound
# can short-circuit before we issue the rest of the queries against an empty
# course id. Single-row queries (enrollment_term, wiki) are queued in the
# same pipeline but unwrapped from list-of-rows to a single dict (or None)
# post-sync, since their bundle fields are `dict | None`, not lists.
_NON_COURSE_QUERIES: tuple[tuple[str, str], ...] = (
    ("pages", PAGES_SQL),
    ("assignments", ASSIGNMENTS_SQL),
    ("assignment_groups", ASSIGNMENT_GROUPS_SQL),
    ("quizzes", QUIZZES_SQL),
    ("quiz_questions", QUIZ_QUESTIONS_SQL),
    ("quiz_groups", QUIZ_GROUPS_SQL),
    ("discussions", DISCUSSIONS_SQL),
    ("modules", MODULES_SQL),
    ("module_items", MODULE_ITEMS_SQL),
    ("attachments", ATTACHMENTS_SQL),
    ("folders", FOLDERS_SQL),
    ("rubrics", RUBRICS_SQL),
    ("rubric_associations", RUBRIC_ASSOCIATIONS_SQL),
    ("assignment_overrides", ASSIGNMENT_OVERRIDES_SQL),
    ("external_tools", EXTERNAL_TOOLS_SQL),
    ("course_sections", COURSE_SECTIONS_SQL),
    ("enrollment_term__rows", ENROLLMENT_TERM_SQL),
    ("grading_standards", GRADING_STANDARDS_SQL),
    ("outcome_links", OUTCOME_LINKS_SQL),
    ("learning_outcomes", LEARNING_OUTCOMES_SQL),
    ("learning_outcome_groups", LEARNING_OUTCOME_GROUPS_SQL),
    ("wiki__rows", WIKI_SQL),
    ("assessment_question_banks", ASSESSMENT_QUESTION_BANKS_SQL),
    ("assessment_questions", ASSESSMENT_QUESTIONS_SQL),
    ("assessment_question_attachments", ASSESSMENT_QUESTION_ATTACHMENTS_SQL),
)

# Names with this suffix are unwrapped from a list-of-rows to a single dict
# (or None) before being placed in the bundle. The bundle field name is the
# query name with the suffix removed.
_SCALAR_SUFFIX = "__rows"


def validate_schema_name(name: str) -> None:
    """Reject anything that isn't a bare identifier.

    The schema name is interpolated into SQL via ``str.format`` (the
    ``{db}`` placeholder convention from ``canvas_export.queries``);
    psycopg can't quote identifiers via parameter binding, so we restrict
    schema names to a safe character set instead.
    """
    if not _SCHEMA_NAME_RE.match(name):
        raise ValueError(f"invalid postgres schema name {name!r}: only [A-Za-z0-9_] allowed")


def resolve_secret_url(
    secret_id: str,
    region: str,
    profile: str | None = None,
) -> str:
    """Fetch an RDS-format JSON secret and return a postgresql:// DSN.

    Expected secret fields: ``username``, ``password``, ``host``, optionally
    ``port`` (default 5432) and ``dbname`` (default ``postgres``). Username and
    password are URL-encoded so special characters survive.
    """
    import boto3

    session = boto3.Session(profile_name=profile, region_name=region)
    client = session.client("secretsmanager")
    response = client.get_secret_value(SecretId=secret_id)
    secret = json.loads(response["SecretString"])

    for key in ("username", "password", "host"):
        if key not in secret:
            raise ValueError(f"secret {secret_id} missing required field {key!r}")

    user = quote(str(secret["username"]), safe="")
    pw = quote(str(secret["password"]), safe="")
    host = secret["host"]
    port = secret.get("port", 5432)
    dbname = secret.get("dbname", "postgres")
    return f"postgresql://{user}:{pw}@{host}:{port}/{dbname}"


def make_pool(cfg: PostgresConfig, workers: int) -> ConnectionPool:
    """Open a sized pool. min == max so worker count caps physical connections.

    Pool reconnects automatically after a broken connection, which protects
    long batch runs from idle timeouts and brief network blips.
    """
    validate_schema_name(cfg.schema)
    size = max(1, workers)
    return ConnectionPool(
        conninfo=cfg.url,
        min_size=size,
        max_size=size,
        open=True,
        timeout=30.0,
    )


def _rows(cursor: psycopg.Cursor[Any]) -> list[dict[str, Any]]:
    # description is only None on a cursor that hasn't executed a row-returning
    # query; every caller here just executed a SELECT, so this can't trip.
    assert cursor.description is not None
    cols = [d[0] for d in cursor.description]
    return [dict(zip(cols, row, strict=False)) for row in cursor.fetchall()]


def fetch_course_pipelined(
    conn: psycopg.Connection,
    schema: str,
    course_id: str,
) -> CourseBundle:
    """Fetch one course via psycopg3 pipeline mode.

    1. ``COURSE_SQL`` runs serially so a missing course raises ``CourseNotFound``
       before we issue follow-ups against empty result sets.
    2. The remaining queries are queued inside ``with conn.pipeline()`` on
       independent cursors. The server processes them without waiting on
       individual round trips; psycopg syncs results when the pipeline exits.
    """
    validate_schema_name(schema)
    course_id_int = int(course_id)
    fmt_args = {"db": schema}

    with conn.cursor() as cur:
        # Schema validated above; .format only injects a bare identifier.
        cur.execute(COURSE_SQL.format(**fmt_args), {"course_id": course_id_int})  # ty: ignore[invalid-argument-type]
        course_rows = _rows(cur)
    if not course_rows:
        raise CourseNotFound(course_id)

    cursors: list[tuple[str, Any]] = []
    try:
        with conn.pipeline():
            for name, sql in _NON_COURSE_QUERIES:
                c = conn.cursor()
                c.execute(sql.format(**fmt_args), {"course_id": course_id_int})  # ty: ignore[invalid-argument-type]
                cursors.append((name, c))
        # Pipeline has exited and synced; every cursor now holds its result.
        bundle_kwargs: dict[str, Any] = {"course": course_rows[0]}
        for name, c in cursors:
            rows = _rows(c)
            if name.endswith(_SCALAR_SUFFIX):
                # Single-row scalar field on CourseBundle, not a list.
                field_name = name[: -len(_SCALAR_SUFFIX)]
                bundle_kwargs[field_name] = rows[0] if rows else None
            else:
                bundle_kwargs[name] = rows
    finally:
        for _, c in cursors:
            with contextlib.suppress(Exception):  # pragma: no cover
                c.close()

    return CourseBundle(**bundle_kwargs)


def fetch_attachments_by_ids(
    conn: psycopg.Connection,
    schema: str,
    ids: list[int],
) -> list[dict[str, Any]]:
    """Bulk-fetch ``attachments`` rows by global id, ignoring context.

    Used by the orchestrator's "foreign attachments" second pass to recover
    file rows referenced by HTML in this course but owned by another context
    (e.g. the Blueprint master course). One round-trip per course; returned
    rows go straight into ``CourseBundle.foreign_attachments``.
    """
    if not ids:
        return []
    validate_schema_name(schema)
    sql = queries.ATTACHMENTS_BY_IDS_SQL.format(db=schema)
    with conn.cursor() as cur:
        cur.execute(sql, {"ids": ids})  # ty: ignore[invalid-argument-type]
        return _rows(cur)
