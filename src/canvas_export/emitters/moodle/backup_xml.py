"""Emit the top-level ``moodle_backup.xml`` manifest."""

from __future__ import annotations

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import BackupPlan
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.moodle._render import render
from canvas_export.model.course import Course
from canvas_export.moodle_version import MoodleProfile
from canvas_export.package.moodle_writer import MoodleBackupWriter


def emit_moodle_backup_xml(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    refs: CourseRefs,
    plan: BackupPlan,
    profile: MoodleProfile,
    ids: MoodleIdAllocator,
    *,
    filename: str,
    original_wwwroot: str = "https://canvas.local",
    include_files: bool = False,
) -> None:
    course = Course(bundle.course)
    writer.write_text(
        "moodle_backup.xml",
        render(
            "moodle_backup.xml.j2",
            filename=filename,
            profile=profile,
            refs=refs,
            plan=plan,
            original_wwwroot=original_wwwroot,
            shortname=course.code or course.name,
            fullname=course.name,
            startdate=bundle.course.get("start_at"),
            enddate=bundle.course.get("conclude_at") or bundle.course.get("end_at"),
            detail_backup_id=ids.detail_backup_id(refs.canvas_course_id),
            include_files=include_files,
        ),
    )
