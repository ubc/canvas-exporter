from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SubmissionsConfig:
    """Per-run configuration for ``canvas-exporter submissions``.

    Renamed from ``Settings`` in the standalone project to avoid clashing with
    ``canvas_export.config`` (which holds ``CanvasApiConfig`` / ``PostgresConfig``
    for the pipeline subcommand).
    """

    api_url: str
    api_token: str

    course_ids: list[int] = field(default_factory=list)
    course_identifiers: dict[int, str] = field(default_factory=dict)
    account_id: int | None = None
    term_id: int | None = None
    all_my_courses: bool = False

    do_assignments: bool = True
    do_discussions: bool = True
    do_classic_quizzes: bool = True
    do_new_quizzes: bool = True
    do_peer_reviews: bool = True
    do_groups: bool = True
    do_gradebook: bool = True
    do_quiz_reports: bool = True
    do_nq_lti_analysis: bool = True
    do_annotated_pdfs: bool = True
    include_announcements: bool = False

    latest_only: bool = False
    excluded_extensions: set[str] = field(default_factory=set)
    since: str | None = None

    out_dir: Path = Path("submissions")
    resume: bool = True
    force: bool = False

    download_workers: int = 16
    course_parallelism: int = 4
    max_retries: int = 5

    dry_run: bool = False
    verbose: bool = False
    quiet: bool = False

    def normalized_api_url(self) -> str:
        return self.api_url.rstrip("/")

    # Back-compat alias for ported exporter code that references settings.workers.
    @property
    def workers(self) -> int:
        return self.download_workers
