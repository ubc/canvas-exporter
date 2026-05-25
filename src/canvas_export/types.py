"""Cross-cutting Literal aliases used in dataclass fields and signatures.

Centralised so emitters, CLI, orchestrator, and config can share them
without circular imports. The runtime values are still bare strings —
these aliases only sharpen `ty`'s checks.
"""

from __future__ import annotations

from typing import Literal

ExportFormat = Literal["html", "wxr", "mbz", "fileszip"]
"""``--format`` values accepted by ``canvas-exporter pipeline``.

``html``, ``wxr``, and ``mbz`` drive the CD2 emitters in Phase 2.
``fileszip`` toggles packing of ``<course_id>-files.zip`` from the matching
``.imscc``'s ``web_resources/`` tree alongside the CD2 emitter outputs in
the same per-course pass.
"""

CourseStatus = Literal["OK", "PARTIAL", "FAILED", "SKIP_EXISTS", "DRY_RUN", "NOT_FOUND"]
"""Per-course outcome reported by :class:`orchestrator.CourseResult`."""

FailurePhase = Literal["canvas_api", "fetch", "emit", "worker"]
"""Stage of ``export_course_full`` where a failure was captured.

``canvas_api`` covers Phase-1-equivalent work (imscc download, NQ sidecar
fetch); ``fetch`` covers the CD2 Postgres / bundle-cache step; ``emit``
covers per-format build failures; ``worker`` is the thread-pool crash
catch-all in :func:`canvas_export.cli._runners.run_courses`.
"""

CanvasApiExportType = Literal["common_cartridge", "zip"]
"""Canvas Content Exports API ``export_type`` values we expose."""

# Moodle activity module names. Restricted to the subset we actually emit;
# Moodle has more (mod_book, mod_lesson, etc.) but we don't produce them.
ModName = Literal["page", "assign", "forum", "url", "resource", "label", "quiz"]
