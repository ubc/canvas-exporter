"""mod_page emitter — Canvas Page or Syllabus → Moodle page activity.

When an :class:`ImsccFileIndex` is supplied, inline ``<img src>`` and
``<a href>`` references to Canvas files are resolved against the IMSCC's
``web_resources/`` tree, the matching blobs are embedded in the .mbz, and
the URLs are rewritten to Moodle's ``@@PLUGINFILE@@`` token so the page
renders with working images and downloads after restore.
"""

from __future__ import annotations

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import ActivityRef, LinkTargets
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.activities._common import write_activity_sidecars
from canvas_export.emitters.moodle.files import (
    FileRef,
    ImsccFileIndex,
    rewrite_pluginfile_html,
)
from canvas_export.moodle_version import MoodleProfile
from canvas_export.package.moodle_writer import MoodleBackupWriter


def emit_page(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    act: ActivityRef,
    profile: MoodleProfile,
    *,
    index: ImsccFileIndex | None = None,
    ids: MoodleIdAllocator | None = None,
    link_targets: LinkTargets | None = None,
) -> list[FileRef]:
    if act.canvas_kind == "syllabus":
        body = bundle.course.get("syllabus_body") or ""
        timemodified = bundle.course.get("updated_at") or bundle.course.get("created_at")
    else:
        raw = next((p for p in bundle.pages if str(p["id"]) == act.canvas_id), None)
        body = (raw or {}).get("body") or ""
        timemodified = (raw or {}).get("updated_at")

    file_refs: list[FileRef] = []
    if index is not None and ids is not None and body:
        body, file_refs = rewrite_pluginfile_html(
            writer,
            body,
            contextid=act.contextid,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=index,
            bundle=bundle,
            ids=ids,
            log_label=act.directory,
            link_targets=link_targets,
        )

    writer.write_text(
        f"{act.directory}/page.xml",
        render(
            "activities/page.xml.j2",
            act=act,
            content=body,
            timemodified=timemodified,
        ),
    )
    write_activity_sidecars(
        writer,
        act,
        profile,
        file_ids=[ref.file_id for ref in file_refs] or None,
    )
    return file_refs
