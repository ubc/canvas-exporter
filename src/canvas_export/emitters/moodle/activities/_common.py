"""Per-activity files every Moodle activity directory needs.

Each activity gets its own ``<activityname>.xml`` (rendered by the
type-specific emitter) plus a fixed family of seven sidecar files,
all of which Moodle's restorer parses unconditionally.

This module renders the shared sidecars; type-specific emitters render
``<activityname>.xml`` themselves.
"""

from __future__ import annotations

from canvas_export.emitters.moodle._plan import ActivityRef
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.gradebook import AssignGradeMeta
from canvas_export.moodle_version import MoodleProfile
from canvas_export.package.moodle_writer import MoodleBackupWriter


def write_activity_sidecars(
    writer: MoodleBackupWriter,
    act: ActivityRef,
    profile: MoodleProfile,
    *,
    grade_item: AssignGradeMeta | None = None,
    file_ids: list[int] | None = None,
) -> None:
    """Write the seven shared per-activity files for one activity directory.

    When ``grade_item`` is supplied, ``grades.xml`` and ``inforef.xml`` carry
    the activity's gradebook entry (Moodle rejects mod-type grade_items in
    the top-level gradebook.xml; they belong in the activity sidecar).
    ``file_ids`` populates ``inforef.xml``'s ``<fileref>`` so Moodle pulls
    the matching ``files.xml`` rows (and their binaries) into this activity
    on restore.
    """
    base = act.directory
    writer.write_text(
        f"{base}/module.xml",
        render(
            "activities/module.xml.j2",
            act=act,
            mod_version=profile.mod_versions.get(act.modname, profile.moodle_version),
        ),
    )
    writer.write_text(
        f"{base}/inforef.xml",
        render("activities/inforef.xml.j2", grade_item=grade_item, file_ids=file_ids or []),
    )
    writer.write_text(
        f"{base}/grades.xml",
        render(
            "activities/grades.xml.j2",
            grade_item=grade_item,
            itemmodule=act.modname,
        ),
    )
    writer.write_text(f"{base}/roles.xml", render("activities/activity_roles.xml.j2"))
    writer.write_text(f"{base}/filters.xml", render("activities/activity_filters.xml.j2"))
    writer.write_text(f"{base}/calendar.xml", render("activities/activity_calendar.xml.j2"))
    writer.write_text(f"{base}/comments.xml", render("activities/activity_comments.xml.j2"))
    writer.write_text(f"{base}/completion.xml", render("activities/activity_completion.xml.j2"))
