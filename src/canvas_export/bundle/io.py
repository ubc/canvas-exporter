"""Read/write CourseBundle snapshots as gzipped JSON files on disk.

Lets emitter iteration loop on stable bundle dumps without re-fetching from
Canvas Data 2. The on-disk form is human-inspectable via ``gunzip -c | jq``.

Non-JSON-native scalars (datetime, Decimal, bytes, etc.) are wrapped in a
2-key sentinel dict ``{"__t__": "<tag>", "v": "<value>"}`` so the round-trip
is lossless. JSON-string blob fields like ``quiz_questions.question_data``
arrive from the cursor as ``str`` and stay as ``str`` — we never re-parse
them at write time, because that would hide the very encoding bugs the
bundle file is meant to help debug.
"""

from __future__ import annotations

import base64
import contextlib
import dataclasses
import gzip
import json
import logging
import os
import uuid
from dataclasses import fields
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

from canvas_export.course_bundle import CourseBundle, CourseNotFound

log = logging.getLogger(__name__)

# v2 added ``CourseBundle.foreign_attachments`` (attachments referenced by
# this course's HTML but owned by a different context — e.g. Blueprint
# master). v1 bundles lack the field; reading them with v2 code would
# silently produce under-rewritten output, so v1 is rejected as stale.
BUNDLE_VERSION = 2


class BundleError(Exception):
    """Base class for bundle IO errors."""


class BundleVersionMismatch(BundleError):
    """The bundle file's bundle_version is newer than this code understands."""


class BundleStale(BundleError):
    """The bundle file's bundle_version is older than the current code emits.

    Reading is refused so callers can decide what to do — typically refetch
    from Postgres and rewrite the bundle (normal pipeline mode), or fail
    the course with a regenerate hint (``--replay-staging`` mode, since
    there's nothing to refresh from).
    """


class BundleCorrupt(BundleError):
    """The bundle file is structurally malformed or unreadable."""


def bundle_path(bundle_dir: Path, course_id: str) -> Path:
    return Path(bundle_dir) / f"{course_id}.json.gz"


def bundle_version_of(bundle_dir: Path, course_id: str) -> int | None:
    """Return the on-disk bundle's ``bundle_version``, or ``None`` if the
    file is missing, unreadable, or malformed.

    Used by the pipeline dispatch to decide between the cached and
    fresh-fetch paths without doing a full :func:`read_bundle` decode.
    The whole gzipped JSON is still parsed (no streaming JSON in stdlib),
    but the bundle payload itself isn't walked, so it's cheap enough
    for per-course dispatch.
    """
    target = bundle_path(bundle_dir, course_id)
    if not target.exists():
        return None
    try:
        with gzip.open(target, "rt", encoding="utf-8") as fh:
            wrapper = json.load(fh)
    except (OSError, EOFError, gzip.BadGzipFile, json.JSONDecodeError):
        return None
    if not isinstance(wrapper, dict):
        return None
    version = wrapper.get("bundle_version")
    return version if isinstance(version, int) else None


# ---------------------------------------------------------------------------
# Encoding / decoding
# ---------------------------------------------------------------------------


def _encode(value: Any) -> Any:
    """Recursively rewrite ``value`` so it's JSON-encodable.

    Containers (dict/list/tuple/set) are walked. Scalars are passed through
    or wrapped in a type-tagged sentinel.
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {k: _encode(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_encode(v) for v in value]
    if isinstance(value, set):
        return [_encode(v) for v in value]
    if isinstance(value, datetime):
        return {"__t__": "dt", "v": value.isoformat()}
    if isinstance(value, date):
        return {"__t__": "d", "v": value.isoformat()}
    if isinstance(value, time):
        return {"__t__": "tm", "v": value.isoformat()}
    if isinstance(value, Decimal):
        return {"__t__": "dec", "v": str(value)}
    if isinstance(value, bytes):
        return {"__t__": "b", "v": base64.b64encode(value).decode("ascii")}
    if isinstance(value, uuid.UUID):
        return {"__t__": "uuid", "v": str(value)}
    raise TypeError(f"bundle encoder cannot serialise value of type {type(value).__name__!r}")


def _decode(value: Any) -> Any:
    """Inverse of ``_encode``: detect type-tag dicts and rehydrate scalars."""
    if isinstance(value, list):
        return [_decode(v) for v in value]
    if isinstance(value, dict):
        if len(value) == 2 and "__t__" in value and "v" in value:
            tag = value["__t__"]
            raw = value["v"]
            if tag == "dt":
                return datetime.fromisoformat(raw)
            if tag == "d":
                return date.fromisoformat(raw)
            if tag == "tm":
                return time.fromisoformat(raw)
            if tag == "dec":
                return Decimal(raw)
            if tag == "b":
                return base64.b64decode(raw.encode("ascii"))
            if tag == "uuid":
                return uuid.UUID(raw)
            # Unknown tag → keep as-is so newer bundle versions don't crash
            # older readers. Forward-compatible.
            return value
        return {k: _decode(v) for k, v in value.items()}
    return value


# ---------------------------------------------------------------------------
# Bundle ↔ payload
# ---------------------------------------------------------------------------

_BUNDLE_FIELD_NAMES: tuple[str, ...] = tuple(f.name for f in fields(CourseBundle))


def _bundle_to_payload(bundle: CourseBundle) -> dict[str, Any]:
    return {name: _encode(getattr(bundle, name)) for name in _BUNDLE_FIELD_NAMES}


def _payload_to_bundle(payload: dict[str, Any]) -> CourseBundle:
    if not isinstance(payload, dict):
        raise BundleCorrupt("bundle payload is not a JSON object")
    if "course" not in payload:
        raise BundleCorrupt("bundle payload missing required key 'course'")
    decoded: dict[str, Any] = {}
    valid = set(_BUNDLE_FIELD_NAMES)
    for key, value in payload.items():
        if key not in valid:
            # Older code reading newer bundles: drop unknown keys.
            log.debug("ignoring unknown CourseBundle key %r in bundle file", key)
            continue
        decoded[key] = _decode(value)
    return CourseBundle(**decoded)


# ---------------------------------------------------------------------------
# Public IO
# ---------------------------------------------------------------------------


def write_bundle(
    bundle_dir: Path,
    course_id: str,
    bundle: CourseBundle,
    *,
    source: str,
    schema: str,
    fetched_at: datetime | None = None,
) -> Path:
    """Atomically write a CourseBundle to ``<bundle_dir>/<course_id>.json.gz``.

    Writes to ``<target>.tmp`` first and renames into place so a SIGINT
    mid-write leaves no half-file at the target path.
    """
    bundle_dir = Path(bundle_dir)
    bundle_dir.mkdir(parents=True, exist_ok=True)
    target = bundle_path(bundle_dir, course_id)
    tmp = target.with_name(target.name + ".tmp")

    if fetched_at is None:
        fetched_at = datetime.now(UTC)

    wrapper = {
        "bundle_version": BUNDLE_VERSION,
        "fetched_at": fetched_at.isoformat(),
        "source": source,
        "schema": schema,
        "course_id": str(course_id),
        "bundle": _bundle_to_payload(bundle),
    }

    try:
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            json.dump(wrapper, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, target)
    except Exception:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()
        raise
    return target


def read_bundle(bundle_dir: Path, course_id: str) -> CourseBundle:
    """Read and decode a bundle file. Raises:
    - ``CourseNotFound`` if the file is missing.
    - ``BundleVersionMismatch`` if ``bundle_version`` is newer than this code.
    - ``BundleCorrupt`` for malformed structure or course-id mismatch.
    """
    target = bundle_path(bundle_dir, course_id)
    if not target.exists():
        raise CourseNotFound(course_id)

    try:
        with gzip.open(target, "rt", encoding="utf-8") as fh:
            wrapper = json.load(fh)
    except (OSError, EOFError, gzip.BadGzipFile) as exc:
        raise BundleCorrupt(f"{target}: gzip read failed: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise BundleCorrupt(f"{target}: invalid JSON: {exc}") from exc

    if not isinstance(wrapper, dict):
        raise BundleCorrupt(f"{target}: top-level value is not an object")

    version = wrapper.get("bundle_version")
    if version is None:
        raise BundleCorrupt(f"{target}: missing bundle_version")
    if version > BUNDLE_VERSION:
        raise BundleVersionMismatch(
            f"{target}: bundle_version {version} is newer than supported "
            f"({BUNDLE_VERSION}); regenerate with newer canvas-exporter"
        )
    if version < BUNDLE_VERSION:
        raise BundleStale(
            f"{target}: bundle_version {version} predates current "
            f"({BUNDLE_VERSION}); regenerate with --bundle-refresh "
            f"(without --replay-staging, the next run will auto-refresh)"
        )

    wrapper_course_id = wrapper.get("course_id")
    if wrapper_course_id is not None and str(wrapper_course_id) != str(course_id):
        raise BundleCorrupt(
            f"{target}: course_id mismatch (file says {wrapper_course_id!r}, "
            f"requested {course_id!r})"
        )

    payload = wrapper.get("bundle")
    if not isinstance(payload, dict):
        raise BundleCorrupt(f"{target}: 'bundle' key missing or not an object")

    try:
        return _payload_to_bundle(payload)
    except BundleCorrupt:
        raise
    except Exception as exc:
        raise BundleCorrupt(f"{target}: failed to rebuild CourseBundle: {exc}") from exc


def fetch_course_bundle(conn: Any, db: str, course_id: str) -> CourseBundle:
    """``FetchFn``-compatible adapter: load a CourseBundle from disk.

    The orchestrator calls every fetcher with ``(conn, db, course_id)``. Here
    ``conn`` is ignored and ``db`` carries the bundle directory path — this
    matches Postgres mode, where ``db`` carries the schema name. Missing
    files raise ``CourseNotFound`` so the orchestrator records ``NOT_FOUND``.
    """
    del conn  # unused
    return read_bundle(Path(db), course_id)


# ---------------------------------------------------------------------------
# Helpers exposed for tests / debugging
# ---------------------------------------------------------------------------

# Make the dataclass roundtrip-friendly: dict comparison is sufficient for
# our nested-dict bundles, but we also want to compare CourseBundle objects.
# The dataclass ``__eq__`` already does field-wise equality, which works for
# the dict/list/datetime/Decimal contents we care about.
assert dataclasses.is_dataclass(CourseBundle)
