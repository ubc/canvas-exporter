"""mod_url emitter — Canvas ExternalUrl module item → Moodle URL activity."""

from __future__ import annotations

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._plan import ActivityRef
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.activities._common import write_activity_sidecars
from canvas_export.moodle_version import MoodleProfile
from canvas_export.package.moodle_writer import MoodleBackupWriter


def emit_url(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    act: ActivityRef,
    profile: MoodleProfile,
) -> None:
    # canvas_id is "externalurl:<module_item_id>" or "externaltool:<module_item_id>".
    _, _, mi_id = (act.canvas_id or "").partition(":")
    raw = next((m for m in bundle.module_items if str(m["id"]) == mi_id), None) or {}
    external_url = raw.get("url") or raw.get("external_url") or ""

    writer.write_text(
        f"{act.directory}/url.xml",
        render(
            "activities/url.xml.j2",
            act=act,
            external_url=external_url,
        ),
    )
    write_activity_sidecars(writer, act, profile)
