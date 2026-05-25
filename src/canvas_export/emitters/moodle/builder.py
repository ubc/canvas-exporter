"""Public entry point: build a Moodle .mbz from a CourseBundle.

Phase order matters — emitters allocate ids and section sequences that
later phases consume. See plan-mode design doc for the rationale.

When ``imscc_path`` is supplied, ``web_resources/`` blobs from that
cartridge are embedded in the backup and referenced from ``files.xml``
+ each matched activity's ``inforef.xml``. Without it the .mbz remains
metadata-only (the original behaviour).
"""

from __future__ import annotations

import contextlib
from pathlib import Path

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import build_plan
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.moodle.activities.assignments import emit_assign
from canvas_export.emitters.moodle.activities.forums import emit_forum
from canvas_export.emitters.moodle.activities.labels import emit_label
from canvas_export.emitters.moodle.activities.pages import emit_page
from canvas_export.emitters.moodle.activities.quizzes import emit_quiz
from canvas_export.emitters.moodle.activities.resources import emit_resource
from canvas_export.emitters.moodle.activities.urls import emit_url
from canvas_export.emitters.moodle.backup_xml import emit_moodle_backup_xml
from canvas_export.emitters.moodle.course_meta import emit_course_meta
from canvas_export.emitters.moodle.files import (
    FileRef,
    ImsccFileIndex,
    build_resource_filerefs,
)
from canvas_export.emitters.moodle.front_page import prepare_section0_landing
from canvas_export.emitters.moodle.gradebook import build_gradebook_context
from canvas_export.emitters.moodle.grading import build_rubric_index
from canvas_export.emitters.moodle.misc_xml import emit_top_level_stubs
from canvas_export.emitters.moodle.questions import emit_questions
from canvas_export.emitters.moodle.sections import emit_sections
from canvas_export.moodle_version import DEFAULT_VERSION, get_profile
from canvas_export.package.moodle_writer import MoodleBackupWriter


def build_moodle_backup(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    *,
    moodle_version: str = DEFAULT_VERSION,
    filename: str | None = None,
    original_wwwroot: str = "https://canvas.local",
    imscc_path: Path | None = None,
    index: ImsccFileIndex | None = None,
) -> None:
    """Populate ``writer`` with every file the .mbz needs.

    The IMSCC handle can be passed pre-opened via ``index`` (the orchestrator
    does this so multiple emitters share one open zipfile and one hash
    cache per course). For tests and other callers that just have a path,
    ``imscc_path`` opens its own short-lived index. Mutually compatible: if
    ``index`` is supplied, ``imscc_path`` is ignored.
    """
    profile = get_profile(moodle_version)
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas(str(bundle.course["id"]), ids)
    plan = build_plan(bundle, refs, ids)

    rubric_idx = build_rubric_index(bundle.rubrics, bundle.rubric_associations, bundle=bundle)
    gradebook_ctx = build_gradebook_context(bundle, plan, refs, ids)
    # GradeItemMeta lookup keyed on (modname, canvas_id) — quizzes, forums,
    # and assigns can in principle share a canvas_id otherwise.
    grade_item_by_key = {(it.modname, it.canvas_id): it for it in gradebook_ctx.items}

    # File embedding (optional): pull web_resources/ blobs from the IMSCC,
    # match them to mod_resource attachments, embed binaries, and collect
    # FileRefs to thread into files.xml + inforef.xml below. mod_page also
    # picks up inline image/file rewrites when ``index`` is set.
    resource_filerefs: dict[int, FileRef] = {}
    page_filerefs: list[FileRef] = []
    assign_filerefs: list[FileRef] = []
    forum_filerefs: list[FileRef] = []
    quiz_filerefs: list[FileRef] = []
    question_filerefs: list[FileRef] = []
    course_filerefs: list[FileRef] = []
    section_filerefs: list[FileRef] = []
    section_file_refs_by_id: dict[int, list[FileRef]] = {}
    # ImsccFileIndex owns an open zipfile; keep it alive for the whole build
    # so emitters can stream blobs on demand. Eager spool inside _embed_binary
    # means the writer's flush no longer needs the zip handle.
    # ``index`` supplied by the orchestrator wins; only open from ``imscc_path``
    # when we need to (test/standalone callers).
    with contextlib.ExitStack() as stack:
        if index is None and imscc_path is not None:
            index = stack.enter_context(ImsccFileIndex(imscc_path))
        if index is not None:
            resource_filerefs = build_resource_filerefs(writer, bundle, plan, index, ids)

        link_targets = plan.link_targets

        # Phase 0: surface the Canvas wiki front page (when default_view='wiki')
        # as section 0's summary, so it lands above the other section content on
        # the restored course view. Mutates ``plan.sections[0]`` in place.
        section_file_refs_by_id, section_filerefs = prepare_section0_landing(
            writer,
            bundle,
            plan,
            refs,
            index=index,
            ids=ids,
            link_targets=link_targets,
        )

        # Phase 1: per-activity directories.
        for act in plan.activities:
            if act.modname == "page":
                page_filerefs.extend(
                    emit_page(
                        writer,
                        bundle,
                        act,
                        profile,
                        index=index,
                        ids=ids,
                        link_targets=link_targets,
                    )
                )
            elif act.modname == "assign":
                assign_filerefs.extend(
                    emit_assign(
                        writer,
                        bundle,
                        act,
                        profile,
                        rubric_by_assignment=rubric_idx,
                        ids=ids,
                        grade_item=grade_item_by_key[("assign", str(act.canvas_id))],
                        index=index,
                        link_targets=link_targets,
                    )
                )
            elif act.modname == "forum":
                forum_filerefs.extend(
                    emit_forum(
                        writer,
                        bundle,
                        act,
                        profile,
                        index=index,
                        ids=ids,
                        grade_item=grade_item_by_key.get(("forum", str(act.canvas_id))),
                        link_targets=link_targets,
                    )
                )
            elif act.modname == "url":
                emit_url(writer, bundle, act, profile)
            elif act.modname == "resource":
                emit_resource(
                    writer, bundle, act, profile, file_ref=resource_filerefs.get(act.cmid)
                )
            elif act.modname == "label":
                emit_label(writer, bundle, act, profile)
            elif act.modname == "quiz":
                quiz_filerefs.extend(
                    emit_quiz(
                        writer,
                        bundle,
                        act,
                        profile,
                        ids=ids,
                        index=index,
                        grade_item=grade_item_by_key.get(("quiz", str(act.canvas_id))),
                        rubric_data=rubric_idx.get(str(act.canvas_id)),
                        link_targets=link_targets,
                    )
                )

        # Phase 2: sections.
        emit_sections(writer, plan, section_file_refs=section_file_refs_by_id)

        # Phase 3: top-level question bank.
        qcat_ids, question_filerefs = emit_questions(
            writer, bundle, refs, ids, index=index, link_targets=link_targets
        )

        # Phase 4: course/* meta files. Question-bank file refs live at the course
        # context (component="question"), so course/inforef.xml needs to advertise
        # them alongside the syllabus summary refs.
        course_filerefs = emit_course_meta(
            writer,
            bundle,
            refs,
            plan,
            question_category_ids=qcat_ids,
            index=index,
            ids=ids,
            extra_file_refs=question_filerefs,
            link_targets=link_targets,
        )

        # Phase 5: top-level stubs.
        all_filerefs = [
            *resource_filerefs.values(),
            *page_filerefs,
            *assign_filerefs,
            *forum_filerefs,
            *quiz_filerefs,
            *question_filerefs,
            *course_filerefs,
            *section_filerefs,
        ]
        emit_top_level_stubs(
            writer,
            refs,
            ids,
            gradebook_ctx=gradebook_ctx,
            file_refs=all_filerefs,
        )

        # Phase 6: manifest LAST.
        emit_moodle_backup_xml(
            writer,
            bundle,
            refs,
            plan,
            profile,
            ids,
            filename=filename or f"{refs.canvas_course_id}.mbz",
            original_wwwroot=original_wwwroot,
            include_files=bool(all_filerefs),
        )
