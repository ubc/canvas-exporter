from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from rich.logging import RichHandler

_current_course_id: ContextVar[str | None] = ContextVar("current_course_id", default=None)
_current_course_position: ContextVar[tuple[int, int] | None] = ContextVar(
    "current_course_position", default=None
)


@contextmanager
def course_log_context(
    course_id: str,
    *,
    index: int | None = None,
    total: int | None = None,
) -> Iterator[None]:
    """Tag every log record emitted during this block with ``[X/Y course=Z]``.

    When ``index`` (1-based) and ``total`` are supplied, every log line
    inside the block is prefixed with ``[X/Y course=Z]`` so users can see
    the course's position in the run at a glance. Without them, the prefix
    is just ``[course=Z]`` (used by tests that drive the orchestrator
    directly with no run context).

    Backed by a ContextVar so it stays attributable in parallel runs
    (ThreadPoolExecutor copies the context per task) without having to
    thread a LoggerAdapter through every module.
    """
    cid_token = _current_course_id.set(str(course_id))
    pos_token = _current_course_position.set(
        (index, total) if index is not None and total is not None else None
    )
    try:
        yield
    finally:
        _current_course_position.reset(pos_token)
        _current_course_id.reset(cid_token)


class _CourseFilter(logging.Filter):
    """Prepend ``[X/Y course=Z]`` (or ``[course=Z]``) when a course context is active."""

    def filter(self, record: logging.LogRecord) -> bool:
        cid = _current_course_id.get()
        if not cid:
            return True
        pos = _current_course_position.get()
        if pos is not None:
            idx, total = pos
            record.msg = f"[{idx}/{total} course={cid}] {record.msg}"
        else:
            record.msg = f"[course={cid}] {record.msg}"
        return True


def configure_logging(level: str = "INFO") -> None:
    handler = RichHandler(
        rich_tracebacks=True,
        show_path=False,
        markup=False,
        show_time=True,
        show_level=True,
    )
    # Attach to the handler (not a logger) so every record reaching the sink
    # gets tagged regardless of which module logger emitted it.
    handler.addFilter(_CourseFilter())
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(message)s",
        datefmt="[%X]",
        handlers=[handler],
        force=True,
    )
    # boto3 (used by Secrets Manager), psycopg, and canvasapi are noisy at
    # INFO; quiet them. canvasapi.requester in particular emits a
    # "Request: GET …" + "Response: GET … 200" pair on every poll cycle,
    # which is most of the lines in a long export. Bumping to WARNING
    # keeps real errors (4xx/5xx) visible while dropping the polling noise.
    for noisy in (
        "botocore",
        "boto3",
        "urllib3",
        "s3transfer",
        "psycopg",
        "psycopg.pool",
        "canvasapi",
        "canvasapi.requester",
    ):
        logging.getLogger(noisy).setLevel(logging.WARNING)
