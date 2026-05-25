from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from canvas_export.types import CanvasApiExportType


@dataclass(frozen=True)
class CanvasApiConfig:
    base_url: str
    token: str
    poll_interval_s: float = 5.0
    # Cap for the per-poll sleep when the export is still in flight. The poll
    # loop ramps from poll_interval_s by 1.5× each iteration and clamps here,
    # then resets on every workflow_state transition so transitions are still
    # caught quickly. With many parallel workers this halves the polling rate
    # against Canvas during the long "exporting" plateau.
    poll_interval_cap_s: float = 10.0
    poll_timeout_s: float = 1800.0
    # Maximum seconds a course may sit in workflow_state=waiting_for_external_tool
    # before we abandon it. This is a per-state cap layered under poll_timeout_s
    # so a single stuck LTI tool can't pin a worker for the full poll budget.
    lti_wait_timeout_s: float = 30.0
    # When an export is abandoned in waiting_for_external_tool, retry once
    # with a `select` hash that excludes New Quizzes (Quiz LTI assignments).
    # The retried cartridge omits New Quizzes but includes everything else;
    # callers can detect this by inspecting the returned ExportOutcome.
    # Default-on: paired with include_new_quizzes_via_api so the IMSCC half
    # doesn't hang on Quiz LTI while the sidecar captures NQ content via REST.
    # CLI opt-out: --no-retry-excluding-new-quizzes.
    retry_excluding_new_quizzes_on_lti_wait: bool = True
    # Canvas content_exports API value: "common_cartridge" (.imscc) or "zip"
    # (course files only). Other API values (e.g. "qti") are not exposed.
    export_type: CanvasApiExportType = "common_cartridge"
    # When True, also fetch New Quizzes (Quiz LTI / Quizzes.Next) content
    # via Canvas's /api/quiz/v1/ REST API and write it next to the .imscc
    # as <course_id>-new-quizzes.json.gz. The IMSCC half is unaffected.
    # Default-on because the IMSCC export only carries an LTI launch shell
    # for NQs; without this fetch, NQ question content is silently lost.
    # Best-effort: a fetch failure degrades the course to PARTIAL but does
    # not lose the .imscc. CLI opt-out: --no-include-new-quizzes-via-api.
    include_new_quizzes_via_api: bool = True
    # Retry transient network/SSL failures on Canvas API calls and the
    # cartridge download. Backoff doubles each attempt, capped per sleep.
    network_retry_max_attempts: int = 5
    network_retry_backoff_initial_s: float = 1.0
    network_retry_backoff_cap_s: float = 10.0


@dataclass(frozen=True)
class PostgresConfig:
    url: str
    schema: str = "canvas"


@dataclass(frozen=True)
class RunConfig:
    source: PostgresConfig | CanvasApiConfig
    course_ids_file: Path
    output_dir: Path
    workers: int = 1
    force: bool = False
    dry_run: bool = False
    audit_log: Path | None = None
    log_level: str = "INFO"
