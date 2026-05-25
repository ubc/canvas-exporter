"""mod_label emitter — used to preserve Canvas SubHeader module items."""

from __future__ import annotations

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._plan import ActivityRef
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.activities._common import write_activity_sidecars
from canvas_export.moodle_version import MoodleProfile
from canvas_export.package.moodle_writer import MoodleBackupWriter


def emit_label(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    act: ActivityRef,
    profile: MoodleProfile,
) -> None:
    intro = f"<h3>{act.title}</h3>"
    writer.write_text(
        f"{act.directory}/label.xml",
        render("activities/label.xml.j2", act=act, intro=intro),
    )
    write_activity_sidecars(writer, act, profile)
