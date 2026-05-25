"""mod_resource emitter — Canvas Attachment module item → Moodle resource.

When the IMSCC carries a matching ``web_resources/`` blob, the file is
embedded in the .mbz under ``files/<ab>/<sha1>`` and registered in
``files.xml`` (component=mod_resource, filearea=content). Without an
IMSCC match the resource is metadata-only; the activity stays in the
backup with a stub intro so the structure is still visible.
"""

from __future__ import annotations

from html import escape

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._plan import ActivityRef
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.activities._common import write_activity_sidecars
from canvas_export.emitters.moodle.files import FileRef
from canvas_export.moodle_version import MoodleProfile
from canvas_export.package.moodle_writer import MoodleBackupWriter


def emit_resource(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    act: ActivityRef,
    profile: MoodleProfile,
    *,
    file_ref: FileRef | None = None,
) -> None:
    raw = next((f for f in bundle.attachments if str(f["id"]) == act.canvas_id), None) or {}
    name = raw.get("display_name") or raw.get("filename") or act.title
    if file_ref is None:
        intro = f"<p>{escape(name)} (file content not included in metadata-only export)</p>"
    else:
        intro = f"<p>{escape(name)}</p>"
    writer.write_text(
        f"{act.directory}/resource.xml",
        render(
            "activities/resource.xml.j2",
            act=act,
            intro=intro,
            timemodified=raw.get("updated_at"),
        ),
    )
    write_activity_sidecars(
        writer,
        act,
        profile,
        file_ids=[file_ref.file_id] if file_ref else None,
    )
