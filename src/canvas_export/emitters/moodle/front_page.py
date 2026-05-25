"""Surface Canvas's wiki front page as Moodle section 0's summary.

Canvas's ``courses.default_view = 'wiki'`` makes a designated wiki Page the
course's home page — the first thing a student sees when opening the course.
Moodle has no direct equivalent: ``course.summary`` only shows on the course
catalogue/info page, and the course view itself opens to section 0
("General") followed by the rest of the sections.

Section 0's ``<summary>`` HTML renders at the top of the course view, above
the section's activities and before any module sections. That makes it the
closest match to Canvas's home-page-as-landing behaviour. This helper
populates section 0's summary with the rewritten front-page body (inline
files embedded under the course context with
``component="course"`` / ``filearea="section"`` / ``itemid=<section0_id>``,
and cross-content links converted to Moodle restore-time placeholders).
"""

from __future__ import annotations

import dataclasses

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import BackupPlan, LinkTargets
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.moodle.files import (
    FileRef,
    ImsccFileIndex,
    rewrite_pluginfile_html,
)
from canvas_export.model.course import Page
from canvas_export.package.moodle_writer import MoodleBackupWriter


def prepare_section0_landing(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    plan: BackupPlan,
    refs: CourseRefs,
    *,
    index: ImsccFileIndex | None,
    ids: MoodleIdAllocator,
    link_targets: LinkTargets | None,
) -> tuple[dict[int, list[FileRef]], list[FileRef]]:
    """Inject the front-page HTML into section 0's summary, in place on the plan.

    Returns ``(section_file_refs, all_file_refs)``:
    - ``section_file_refs`` maps sectionid → file refs for that section's
      summary filearea. Consumed by :func:`emit_sections` so each section's
      ``inforef.xml`` advertises the right file ids.
    - ``all_file_refs`` is the flat list for the top-level ``files.xml``
      accumulator in the builder.

    Both are empty (and section 0's summary stays unchanged) when the course
    isn't using a wiki home page or no front page exists.
    """
    section_file_refs: dict[int, list[FileRef]] = {}
    all_refs: list[FileRef] = []

    body = _front_page_html(bundle)
    if not body:
        return section_file_refs, all_refs

    section0_idx = next((i for i, s in enumerate(plan.sections) if s.number == 0), None)
    if section0_idx is None:
        return section_file_refs, all_refs
    section0 = plan.sections[section0_idx]

    # Without an IMSCC handle we can't embed inline images, so file URLs
    # would survive as Canvas absolute URLs. Cross-content placeholders
    # would still work, but rewrite_pluginfile_html requires an index.
    # Skip when index is missing — the front page still surfaces via the
    # mod_page activity the planner emits.
    if index is None:
        return section_file_refs, all_refs

    rewritten, summary_refs = rewrite_pluginfile_html(
        writer,
        body,
        contextid=refs.course_ctxid,
        component="course",
        filearea="section",
        itemid=section0.sectionid,
        index=index,
        bundle=bundle,
        ids=ids,
        log_label=f"sections/section_{section0.sectionid}/summary",
        link_targets=link_targets,
    )
    plan.sections[section0_idx] = dataclasses.replace(section0, summary=rewritten)
    if summary_refs:
        section_file_refs[section0.sectionid] = list(summary_refs)
        all_refs.extend(summary_refs)
    return section_file_refs, all_refs


def _front_page_html(bundle: CourseBundle) -> str:
    """Pull the Canvas wiki front-page body when ``default_view == 'wiki'``."""
    if (bundle.course.get("default_view") or "").lower() != "wiki":
        return ""
    front_page_url = None
    if bundle.wiki is not None:
        front_page_url = bundle.wiki.get("front_page_url")
    for raw in bundle.pages:
        p = Page(raw)
        if (front_page_url and p.url == front_page_url) or p.front_page:
            return p.body
    return ""
