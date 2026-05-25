"""Top-level metadata stub files Moodle's restorer parses unconditionally."""

from __future__ import annotations

from collections.abc import Iterable

from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.files import FileRef
from canvas_export.emitters.moodle.gradebook import GradebookContext
from canvas_export.package.moodle_writer import MoodleBackupWriter


def emit_top_level_stubs(
    writer: MoodleBackupWriter,
    refs: CourseRefs,
    ids: MoodleIdAllocator,
    *,
    gradebook_ctx: GradebookContext,
    file_refs: Iterable[FileRef] = (),
) -> None:
    writer.write_text("files.xml", render("files.xml.j2", file_refs=list(file_refs)))
    writer.write_text("outcomes.xml", render("outcomes.xml.j2"))
    writer.write_text(
        "scales.xml",
        render("scales.xml.j2", scale=gradebook_ctx.pass_fail_scale),
    )
    writer.write_text("roles.xml", render("roles.xml.j2"))
    writer.write_text("groups.xml", render("groups.xml.j2"))
    writer.write_text("users.xml", render("users.xml.j2"))
    writer.write_text("completion.xml", render("completion.xml.j2"))
    writer.write_text(
        "gradebook.xml",
        render(
            "gradebook.xml.j2",
            categories=gradebook_ctx.categories,
            root_category_id=gradebook_ctx.root_category_id,
            course_item_id=gradebook_ctx.course_item_id,
            course_item_sortorder=gradebook_ctx.course_item_sortorder,
            grade_letters=gradebook_ctx.grade_letters,
        ),
    )
