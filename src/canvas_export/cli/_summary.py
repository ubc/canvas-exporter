"""Rich-formatted run summary printed at the end of every export command."""

from __future__ import annotations

import logging
from pathlib import Path

from rich.console import Console
from rich.table import Table

from canvas_export.orchestrator import CourseResult

from ._common import _fmt_duration

log = logging.getLogger(__name__)
console = Console()


def _emit_progress(r: CourseResult, done: int, total: int) -> None:
    log.info(
        "[%d/%d] course %s -> %s (%.1fs)%s",
        done,
        total,
        r.course_id,
        r.status,
        r.elapsed_s,
        f" {r.error}" if r.error else "",
    )


def _print_summary(results: list[CourseResult], out_dir: Path, wall_seconds: float) -> None:
    table = Table(title="Canvas Export Summary", show_lines=False)
    table.add_column("Course ID", style="bold")
    table.add_column("Status")
    table.add_column("Pages", justify="right")
    table.add_column("Assigns", justify="right")
    table.add_column("Quizzes", justify="right")
    table.add_column("Discs", justify="right")
    table.add_column("Modules", justify="right")
    table.add_column("Files", justify="right")
    table.add_column("Rubrics", justify="right")
    table.add_column("Duration", justify="right")
    table.add_column("Note")

    for r in results:
        c = r.counts or {}
        table.add_row(
            r.course_id,
            r.status,
            str(c.get("pages", "-")),
            str(c.get("assignments", "-")),
            str(c.get("quizzes", "-")),
            str(c.get("discussions", "-")),
            str(c.get("modules", "-")),
            str(c.get("files", "-")),
            str(c.get("rubrics", "-")),
            f"{r.elapsed_s:.1f}s",
            r.error or "",
        )

    console.print(table)
    ok = sum(1 for r in results if r.status in ("OK", "SKIP_EXISTS", "DRY_RUN"))
    partial = sum(1 for r in results if r.status == "PARTIAL")
    failed = sum(1 for r in results if r.status == "FAILED")
    summary = f"Exported {ok}/{len(results)} courses; {failed} failed"
    if partial:
        summary += f"; {partial} partial"
    summary += f". Output: {out_dir}/"
    console.print(summary)

    # Skip rows have elapsed_s=0; average across actually-processed courses only.
    processed = [r for r in results if r.status != "SKIP_EXISTS"]
    cumulative = sum(r.elapsed_s for r in processed)
    timing = f"Wall time: {_fmt_duration(wall_seconds)}"
    if processed:
        avg = cumulative / len(processed)
        timing += f"  ·  avg {_fmt_duration(avg)}/course (n={len(processed)})"
    # Workers > 1 makes wall < cumulative; surface the speedup so users see
    # what parallelism bought them.
    if processed and cumulative > wall_seconds * 1.2:
        timing += f"  ·  cumulative work {_fmt_duration(cumulative)}"
    console.print(timing)
