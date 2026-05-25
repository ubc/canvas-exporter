"""Per-course diagnostics collector for the Moodle emitter.

The emitter emits ``log.warning`` at each downgrade or truncation site so the
operator can see what happened in stderr; that's good for ad-hoc debugging but
useless for "how many quizzes in last night's batch silently lost a
question?" — there's no way to query the warnings.

This module provides a context-scoped collector that the emitter appends to
alongside its warning logs. The orchestrator wraps each ``_emit`` call with
:func:`collect_diagnostics` and rolls the resulting records into
``CourseResult.counts`` so they surface in the audit log without changing the
audit-log schema.

Intentionally not threaded through every function argument — the chain from
``build_moodle_backup`` down to the per-question render is many layers deep
and any new arg would force test fixtures to update. A :class:`ContextVar`
gives us a no-arg call site at each downgrade point and zero coupling for
callers that don't care.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class Diagnostic:
    """One record of a silent compromise made during emission.

    ``kind`` is a short stable slug — used as a counts-dict key prefix so the
    audit log surfaces e.g. ``quiz_downgrade_description=3``.
    ``quiz_canvas_id`` and ``question_canvas_id`` are best-effort identifiers
    so an operator can grep for the affected quiz; either may be empty when
    not known at the call site.
    """

    kind: str
    detail: str
    quiz_canvas_id: str = ""
    question_canvas_id: str = ""


_current: ContextVar[list[Diagnostic] | None] = ContextVar(
    "moodle_emit_diagnostics", default=None
)


@contextmanager
def collect_diagnostics() -> Iterator[list[Diagnostic]]:
    """Capture emitter diagnostics for the duration of the block.

    Nested calls share their parent's list — diagnostics from a nested
    block accumulate into the outer one. That keeps the orchestrator's
    single wrap around ``_emit`` complete even when emitters internally
    recurse.
    """
    parent = _current.get()
    if parent is not None:
        # Nested — share the parent's bucket so all records flow up.
        yield parent
        return
    bucket: list[Diagnostic] = []
    token = _current.set(bucket)
    try:
        yield bucket
    finally:
        _current.reset(token)


def record(
    kind: str,
    detail: str,
    *,
    quiz_canvas_id: str = "",
    question_canvas_id: str = "",
) -> None:
    """Append a diagnostic to the active collector, or no-op if none is active.

    Safe to call from any emitter code path — when no orchestrator wraps the
    call (e.g. unit tests rendering directly), records are dropped silently.
    """
    bucket = _current.get()
    if bucket is None:
        return
    bucket.append(
        Diagnostic(
            kind=kind,
            detail=detail,
            quiz_canvas_id=str(quiz_canvas_id or ""),
            question_canvas_id=str(question_canvas_id or ""),
        )
    )


def aggregate_counts(diagnostics: list[Diagnostic]) -> dict[str, int]:
    """Roll a flat list of records up to a counts-dict keyed by ``kind``.

    Used by the orchestrator to merge into ``CourseResult.counts``.
    """
    counts: dict[str, int] = {}
    for d in diagnostics:
        counts[d.kind] = counts.get(d.kind, 0) + 1
    return counts
