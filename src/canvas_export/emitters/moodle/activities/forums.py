"""mod_forum emitter — Canvas Discussion or Announcement → Moodle forum.

Mapping:
- Regular discussion → ``type=general``, ``forcesubscribe=0``
- Announcement → ``type=news``, ``forcesubscribe=1`` (Moodle's News forum)

The Canvas discussion ``message`` goes into Moodle's forum ``<intro>`` field
rather than as a discussion post, because pre-enrollment exports don't carry
student replies — emitting a topic-only thread would look broken. When an
``ImsccFileIndex`` is supplied, inline Canvas file URLs in the message are
rewritten the same way pages and assignment intros are.
"""

from __future__ import annotations

import logging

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
from canvas_export.emitters.moodle.gradebook import AssignGradeMeta
from canvas_export.moodle_version import MoodleProfile
from canvas_export.package.moodle_writer import MoodleBackupWriter

log = logging.getLogger(__name__)


def emit_forum(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    act: ActivityRef,
    profile: MoodleProfile,
    *,
    index: ImsccFileIndex | None = None,
    ids: MoodleIdAllocator | None = None,
    grade_item: AssignGradeMeta | None = None,
    link_targets: LinkTargets | None = None,
) -> list[FileRef]:
    raw = next((d for d in bundle.discussions if str(d["id"]) == act.canvas_id), None) or {}
    is_announcement = act.canvas_kind == "announcement"

    # Canvas discussion_type: "threaded" (default) or "not_threaded".
    # Moodle's closest "not_threaded" equivalent is the blog-style forum where
    # each post stands alone; threaded becomes the standard general forum.
    if is_announcement:
        forum_type = "news"
    elif (raw.get("discussion_type") or "").lower() == "not_threaded":
        forum_type = "blog"
    else:
        forum_type = "general"

    message = raw.get("message") or ""
    file_refs: list[FileRef] = []
    if index is not None and ids is not None and message:
        message, file_refs = rewrite_pluginfile_html(
            writer,
            message,
            contextid=act.contextid,
            component="mod_forum",
            filearea="intro",
            itemid=0,
            index=index,
            bundle=bundle,
            ids=ids,
            log_label=act.directory,
            link_targets=link_targets,
        )

    writer.write_text(
        f"{act.directory}/forum.xml",
        render(
            "activities/forum.xml.j2",
            act=act,
            forum_type=forum_type,
            force_subscribe=is_announcement,
            message=message,
            cutoff_at=raw.get("lock_at"),
            timemodified=raw.get("updated_at"),
            grade_forum_max=grade_item.grademax if grade_item is not None else 0,
        ),
    )
    write_activity_sidecars(
        writer,
        act,
        profile,
        grade_item=grade_item,
        file_ids=[ref.file_id for ref in file_refs] or None,
    )
    return file_refs
