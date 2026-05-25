"""Read/write the per-course New Quizzes sidecar file.

The sidecar lives next to the ``.imscc`` produced by ``canvas-api-export``
at ``<staging>/<course_id>-new-quizzes.json.gz``. Phase 2's orchestrator
reads it (when present) to populate the ``CourseBundle.new_quiz*`` fields
that the Moodle emitter renders as ``mod_quiz`` activities.

Wrapper format mirrors :mod:`canvas_export.bundle.io` — same gzipped JSON,
same type-tagged sentinel for non-JSON-native scalars — so a future reader
can use the same decoder pipeline. The on-disk shape is:

    {
        "bundle_version": 1,
        "fetched_at": "<iso8601>",
        "source": "canvas_quiz_v1_api",
        "course_id": "<id>",
        "new_quizzes_v1": {
            "quizzes": [...],
            "items": [...],
            "item_banks": [...],
            "item_bank_items": [...]
        }
    }

Determinism is a project invariant — every list is sorted with a stable
key and the JSON is written with ``sort_keys=True``, so re-fetching a
course produces a byte-identical file unless the upstream data has
actually changed.
"""

from __future__ import annotations

import contextlib
import gzip
import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from canvas_export.bundle.io import (
    BUNDLE_VERSION,
    BundleCorrupt,
    BundleVersionMismatch,
    _decode,
    _encode,
)
from canvas_export.model.new_quiz import (
    NewQuizItemBankItemRow,
    NewQuizItemBankRow,
    NewQuizItemRow,
    NewQuizPayload,
    NewQuizRow,
)

log = logging.getLogger(__name__)

SIDECAR_SUFFIX = "-new-quizzes.json.gz"
SOURCE_TAG = "canvas_quiz_v1_api"


def sidecar_path(sidecar_dir: Path, course_id: str) -> Path:
    return Path(sidecar_dir) / f"{course_id}{SIDECAR_SUFFIX}"


# ---------------------------------------------------------------------------
# Sort keys (determinism)
# ---------------------------------------------------------------------------


def _row_key(*names: str):
    """Return a sort key that looks up the named fields on a row dict
    (treating missing values as empty strings). ``str(...)`` coerces ints
    so they compare with str ids without TypeErrors."""

    def keyfn(row: dict[str, Any]) -> tuple[str, ...]:
        return tuple(str(row.get(n, "")) for n in names)

    return keyfn


def _sort_payload(payload: NewQuizPayload) -> NewQuizPayload:
    return NewQuizPayload(
        quizzes=sorted(payload.quizzes, key=_row_key("assignment_id", "id")),
        items=sorted(payload.items, key=_row_key("quiz_id", "position", "id")),
        item_banks=sorted(payload.item_banks, key=_row_key("id")),
        item_bank_items=sorted(
            payload.item_bank_items, key=_row_key("item_bank_id", "position", "id")
        ),
    )


# ---------------------------------------------------------------------------
# Public IO
# ---------------------------------------------------------------------------


def write_new_quizzes_sidecar(
    sidecar_dir: Path,
    course_id: str,
    payload: NewQuizPayload,
    *,
    fetched_at: datetime | None = None,
) -> Path:
    """Atomically write a :class:`NewQuizPayload` to
    ``<sidecar_dir>/<course_id>-new-quizzes.json.gz``.

    Writes to ``<target>.tmp`` first and renames into place so a crash
    mid-write leaves no half-file at the target path. Lists are sorted by
    the determinism rules above before encoding so repeat fetches produce
    byte-identical files unless the upstream data has actually changed.
    """
    sidecar_dir = Path(sidecar_dir)
    sidecar_dir.mkdir(parents=True, exist_ok=True)
    target = sidecar_path(sidecar_dir, course_id)
    tmp = target.with_name(target.name + ".tmp")

    if fetched_at is None:
        fetched_at = datetime.now(UTC)

    sorted_payload = _sort_payload(payload)
    wrapper = {
        "bundle_version": BUNDLE_VERSION,
        "fetched_at": fetched_at.isoformat(),
        "source": SOURCE_TAG,
        "course_id": str(course_id),
        "new_quizzes_v1": {
            "quizzes": _encode(sorted_payload.quizzes),
            "items": _encode(sorted_payload.items),
            "item_banks": _encode(sorted_payload.item_banks),
            "item_bank_items": _encode(sorted_payload.item_bank_items),
        },
    }

    try:
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            json.dump(wrapper, fh, indent=2, ensure_ascii=False, sort_keys=True)
        os.replace(tmp, target)
    except Exception:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()
        raise
    return target


def read_new_quizzes_sidecar(sidecar_dir: Path, course_id: str) -> NewQuizPayload | None:
    """Read and decode the New Quizzes sidecar for ``course_id``.

    Returns ``None`` if the sidecar file is absent — callers treat that as
    "no New Quizzes data for this course" and proceed (NQ rendering is
    opt-in via the canvas-api-export sidecar). Raises
    :class:`BundleCorrupt` for malformed structure or course-id mismatch,
    and :class:`BundleVersionMismatch` if ``bundle_version`` is newer than
    this code understands.
    """
    target = sidecar_path(sidecar_dir, course_id)
    if not target.exists():
        return None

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

    wrapper_course_id = wrapper.get("course_id")
    if wrapper_course_id is not None and str(wrapper_course_id) != str(course_id):
        raise BundleCorrupt(
            f"{target}: course_id mismatch (file says {wrapper_course_id!r}, "
            f"requested {course_id!r})"
        )

    nq = wrapper.get("new_quizzes_v1")
    if not isinstance(nq, dict):
        raise BundleCorrupt(f"{target}: 'new_quizzes_v1' key missing or not an object")

    return NewQuizPayload(
        quizzes=_decode_list(nq.get("quizzes", []), NewQuizRow.__name__),
        items=_decode_list(nq.get("items", []), NewQuizItemRow.__name__),
        item_banks=_decode_list(nq.get("item_banks", []), NewQuizItemBankRow.__name__),
        item_bank_items=_decode_list(
            nq.get("item_bank_items", []), NewQuizItemBankItemRow.__name__
        ),
    )


def _decode_list(raw: Any, type_name: str) -> list[Any]:
    if not isinstance(raw, list):
        raise BundleCorrupt(f"{type_name} list is not a JSON array")
    return [_decode(row) for row in raw]
