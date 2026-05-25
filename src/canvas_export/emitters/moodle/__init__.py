"""Moodle 4.5 native course backup (.mbz) emission.

Sibling to the WXR and HTML-site emitters under :mod:`canvas_export.emitters`.
All emitters share the in-memory course bundle (`canvas_export.course_bundle`)
and typed views (`canvas_export.model`), but Moodle's XML output and
orchestration concepts (contextids/cmids, the MBZ tree) are large enough to
warrant a dedicated subpackage.

Public entry point: :func:`build_moodle_backup`.
"""

from __future__ import annotations

from canvas_export.emitters.moodle.builder import build_moodle_backup

__all__ = ["build_moodle_backup"]
