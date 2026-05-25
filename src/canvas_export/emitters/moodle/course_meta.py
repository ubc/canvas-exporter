"""Emit ``course/`` directory: course.xml, inforef.xml, and metadata stubs.

The course ``summary`` field carries Canvas's ``syllabus_body``. Canvas's
*home page* (the wiki page shown when ``default_view = 'wiki'``) is
surfaced at section-0 of the course view instead — see
``front_page.prepare_section0_landing`` — because Moodle's ``course.summary``
only appears on the course catalogue/info page, not as the course's
landing content.

When an :class:`ImsccFileIndex` is supplied, the syllabus body gets the
same inline-file rewrite as page content: embedded ``<img>``/``<a>``
references resolve to ``web_resources/`` blobs, are embedded in the .mbz
under the course context, and their URLs become ``@@PLUGINFILE@@``
tokens. The resulting file ids are written into ``course/inforef.xml``'s
``<fileref>`` so Moodle pulls the binaries into the course's
``summary`` filearea.
"""

from __future__ import annotations

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import BackupPlan, LinkTargets
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.files import (
    FileRef,
    ImsccFileIndex,
    rewrite_pluginfile_html,
)
from canvas_export.model.course import Course
from canvas_export.package.moodle_writer import MoodleBackupWriter


def emit_course_meta(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    refs: CourseRefs,
    plan: BackupPlan,
    *,
    question_category_ids: list[int],
    index: ImsccFileIndex | None = None,
    ids: MoodleIdAllocator | None = None,
    extra_file_refs: list[FileRef] | None = None,
    link_targets: LinkTargets | None = None,
) -> list[FileRef]:
    course = Course(bundle.course)
    raw = bundle.course

    # Number of "topic" sections excluding section 0 (Moodle convention).
    numsections = max(0, len(plan.sections) - 1)

    summary = course.syllabus_body or ""
    file_refs: list[FileRef] = []
    if index is not None and ids is not None and summary:
        summary, file_refs = rewrite_pluginfile_html(
            writer,
            summary,
            contextid=refs.course_ctxid,
            component="course",
            filearea="summary",
            itemid=0,
            index=index,
            bundle=bundle,
            ids=ids,
            log_label="course/summary",
            link_targets=link_targets,
        )

    writer.write_text(
        "course/course.xml",
        render(
            "course/course.xml.j2",
            refs=refs,
            shortname=course.code or course.name,
            fullname=course.name,
            idnumber=raw.get("sis_source_id") or raw.get("id") or "",
            summary=summary,
            startdate=raw.get("start_at"),
            enddate=raw.get("conclude_at") or raw.get("end_at"),
            numsections=numsections,
        ),
    )

    inforef_file_ids = [ref.file_id for ref in file_refs]
    if extra_file_refs:
        inforef_file_ids.extend(ref.file_id for ref in extra_file_refs)
    writer.write_text(
        "course/inforef.xml",
        render(
            "course/inforef.xml.j2",
            question_category_ids=question_category_ids,
            file_ids=inforef_file_ids,
        ),
    )
    writer.write_text("course/enrolments.xml", render("course/enrolments.xml.j2"))
    writer.write_text("course/roles.xml", render("course/roles.xml.j2"))
    writer.write_text("course/filters.xml", render("course/filters.xml.j2"))
    writer.write_text("course/calendar.xml", render("course/calendar.xml.j2"))
    writer.write_text("course/comments.xml", render("course/comments.xml.j2"))
    return file_refs
