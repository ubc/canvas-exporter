"""Public entry point: build a static HTML site from a bundle."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from functools import partial
from html import escape
from typing import Any

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.html_site._assignment_groups import assignment_groups_body
from canvas_export.emitters.html_site._badges import content_state
from canvas_export.emitters.html_site._bank import render_bank
from canvas_export.emitters.html_site._course_settings import course_settings_body
from canvas_export.emitters.html_site._envelope import page_html
from canvas_export.emitters.html_site._format import (
    assignment_meta_html,
    discussion_meta_line,
    page_meta_line,
)
from canvas_export.emitters.html_site._grading import grading_scheme_body
from canvas_export.emitters.html_site._links import rewrite_canvas_links
from canvas_export.emitters.html_site._new_quiz import (
    render_new_quiz,
    render_new_quiz_item_bank,
)
from canvas_export.emitters.html_site._outcomes import outcomes_body
from canvas_export.emitters.html_site._quiz import render_quiz
from canvas_export.emitters.html_site._rubric import rubric_body
from canvas_export.emitters.html_site._structure import admin_body, index_body
from canvas_export.emitters.html_site._theme import DEFAULT_THEME, Theme, load_theme
from canvas_export.emitters.identifiers import unique_slugs
from canvas_export.emitters.moodle.files import ImsccFileIndex
from canvas_export.emitters.shadow import build_shadow_assignment_map
from canvas_export.model.course import (
    Assignment,
    Course,
    Discussion,
    Page,
    Rubric,
    RubricAssociation,
)
from canvas_export.model.quiz import Quiz
from canvas_export.package.writer import ZipWriter


def build_html_site(
    writer: ZipWriter,
    bundle: CourseBundle,
    *,
    index: ImsccFileIndex | None = None,
    theme: Theme | None = None,
) -> None:
    """Populate *writer* with a navigable HTML site for the course.

    ``index`` (when supplied by the orchestrator) lets the inline-link
    rewriter resolve Blueprint-foreign attachment references via the
    IMSCC hash index. With no ``index`` the rewriter falls back to
    course-scoped + AQ-context attachments only; URLs that need a hash
    lookup are placeholdered like before.

    ``theme`` selects the page-chrome stylesheet, wordmark, and footer.
    When ``None``, the built-in ``generic`` theme is loaded.
    """
    if theme is None:
        theme = load_theme(DEFAULT_THEME)
    render = partial(page_html, theme=theme)
    course = Course(bundle.course)
    path_map: dict[tuple[str, str], str] = {}

    writer.write_text("style.css", theme.css)

    # Pre-compute slugs so inline link rewriting can resolve targets before
    # any body is written.
    pages = [Page(p) for p in bundle.pages]
    page_slugs = unique_slugs([p.url or p.title for p in pages])
    assignments = [Assignment(a) for a in bundle.assignments]
    assignment_slugs = unique_slugs([a.title for a in assignments])
    discussions = [Discussion(d) for d in bundle.discussions]
    discussion_slugs = unique_slugs([d.title for d in discussions])
    quiz_pairs = [(Quiz(raw), raw) for raw in bundle.quizzes]
    quiz_slugs = unique_slugs([q.title for q, _ in quiz_pairs])

    # Lookup maps for inline link rewriting (Canvas embeds same-course links
    # like /courses/{id}/pages/{slug} or /assignments/{id} inside HTML bodies).
    pages_by_url = {p.url: slug for p, slug in zip(pages, page_slugs, strict=True) if p.url}
    assigns_by_id = {a.id: slug for a, slug in zip(assignments, assignment_slugs, strict=True)}
    discussions_by_id = {d.id: slug for d, slug in zip(discussions, discussion_slugs, strict=True)}
    quizzes_by_id = {q.id: slug for (q, _), slug in zip(quiz_pairs, quiz_slugs, strict=True)}

    # Canvas creates a hidden "shadow" Assignment row for each gradeable quiz
    # and graded discussion (so they show up in the gradebook). Pages often
    # link via that shadow's ``/assignments/{id}`` URL, which would resolve to
    # an empty stub assignment file with no quiz questions. Derive the
    # redirect maps from the shared shadow detection so MBZ/WXR see the same
    # set of shadows.
    shadow_map = build_shadow_assignment_map(bundle)
    quiz_slug_by_id = {q.id: slug for (q, _), slug in zip(quiz_pairs, quiz_slugs, strict=True)}
    discussion_slug_by_id = {
        d.id: slug for d, slug in zip(discussions, discussion_slugs, strict=True)
    }
    shadow_assignment_to_quiz_slug: dict[str, str] = {}
    shadow_assignment_to_discussion_slug: dict[str, str] = {}
    for shadow_id, (kind, target_id) in shadow_map.items():
        if kind == "quiz" and target_id in quiz_slug_by_id:
            shadow_assignment_to_quiz_slug[shadow_id] = quiz_slug_by_id[target_id]
        elif kind == "discussion" and target_id in discussion_slug_by_id:
            shadow_assignment_to_discussion_slug[shadow_id] = discussion_slug_by_id[target_id]

    # Drop shadows out of `assigns_by_id` so other rewriters (e.g. the index
    # rubric backlink) don't accidentally surface the dead stub path.
    assigns_by_id = {aid: slug for aid, slug in assigns_by_id.items() if aid not in shadow_map}

    course_id = course.id

    def _rewrite(html: str, *, base_href: str = "../") -> str:
        return rewrite_canvas_links(
            html,
            course_id,
            pages_by_url,
            assigns_by_id,
            quizzes_by_id,
            discussions_by_id,
            shadow_assignment_to_quiz_slug=shadow_assignment_to_quiz_slug,
            shadow_assignment_to_discussion_slug=shadow_assignment_to_discussion_slug,
            bundle=bundle,
            index=index,
            base_href=base_href,
        )

    # Pages
    for page, slug in zip(pages, page_slugs, strict=True):
        body = _rewrite(page.body.lstrip("﻿"))
        path = f"pages/{slug}.html"
        writer.write_text(
            path,
            render(
                escape(page.title),
                body,
                "../style.css",
                kind="page",
                state=content_state(page.raw),
                meta_line=page_meta_line(page.raw),
            ),
        )
        path_map[("wikipage", page.id)] = path
        path_map[("page", page.id)] = path

    # Assignments — skip Canvas's gradebook shadows (the real quiz/discussion
    # is exported elsewhere). For shadows, register a path_map redirect to the
    # underlying quiz/discussion file so module-item lookups don't dead-end.
    for assign, slug in zip(assignments, assignment_slugs, strict=True):
        if assign.id in shadow_assignment_to_quiz_slug:
            quiz_slug = shadow_assignment_to_quiz_slug[assign.id]
            path_map[("assignment", assign.id)] = f"quizzes/{quiz_slug}.html"
            continue
        if assign.id in shadow_assignment_to_discussion_slug:
            disc_slug = shadow_assignment_to_discussion_slug[assign.id]
            path_map[("assignment", assign.id)] = f"discussions/{disc_slug}.html"
            continue
        path = f"assignments/{slug}.html"
        body = assignment_meta_html(assign) + _rewrite(assign.description)
        writer.write_text(
            path,
            render(
                escape(assign.title),
                body,
                "../style.css",
                kind="assignment",
                state=content_state(assign.raw),
            ),
        )
        path_map[("assignment", assign.id)] = path

    # Discussions
    for disc, slug in zip(discussions, discussion_slugs, strict=True):
        path = f"discussions/{slug}.html"
        kind = "announcement" if disc.is_announcement else "discussion"
        writer.write_text(
            path,
            render(
                escape(disc.title),
                _rewrite(disc.message),
                "../style.css",
                kind=kind,
                state=content_state(disc.raw),
                meta_line=discussion_meta_line(disc.raw),
            ),
        )
        path_map[("discussiontopic", disc.id)] = path
        if disc.is_announcement:
            path_map[("announcement", disc.id)] = path

    # Question banks (assessment_question_banks). Build per-bank lists and an
    # id→row map so quiz questions sourced from a bank can hydrate their
    # question_data from the bank when the quiz_question's own snapshot is
    # missing (Canvas usually copies it at attach-time, but bank-edited
    # questions can leave quiz_questions.question_data stale).
    aq_by_id = {str(aq["id"]): aq for aq in bundle.assessment_questions}
    bank_qs_by_bank: dict[str, list[dict]] = defaultdict(list)
    for aq in bundle.assessment_questions:
        bid = str(aq.get("assessment_question_bank_id") or "")
        if bid:
            bank_qs_by_bank[bid].append(aq)
    banks_by_id = {str(b["id"]): b for b in bundle.assessment_question_banks}
    bank_slugs = unique_slugs(
        [b.get("title") or f"Bank {b['id']}" for b in bundle.assessment_question_banks]
    )
    bank_slug_by_id = {
        str(b["id"]): slug
        for b, slug in zip(bundle.assessment_question_banks, bank_slugs, strict=True)
    }

    def _hydrate(q_raw: dict) -> dict:
        aq_id = q_raw.get("assessment_question_id")
        if aq_id and not q_raw.get("question_data"):
            aq = aq_by_id.get(str(aq_id))
            if aq:
                return {**q_raw, "question_data": aq.get("question_data")}
        return q_raw

    # Quizzes
    by_quiz: dict[str, list[dict]] = defaultdict(list)
    for q_raw in bundle.quiz_questions:
        by_quiz[str(q_raw["quiz_id"])].append(_hydrate(q_raw))

    # quiz_groups → random-pull placeholder blocks (rendered before questions
    # in each quiz). Each group pulling from a bank becomes one block.
    random_groups_by_quiz: dict[str, list[str]] = defaultdict(list)
    for qg in bundle.quiz_groups:
        bank_id = qg.get("assessment_question_bank_id")
        if not bank_id:
            continue
        bid = str(bank_id)
        bank_title = banks_by_id.get(bid, {}).get("title") or f"Bank {bid}"
        pick_count = int(qg.get("pick_count") or 0)
        bank_slug = bank_slug_by_id.get(bid)
        href = f"../banks/{bank_slug}.html" if bank_slug else ""
        link = (
            f'<a href="{escape(href)}">{escape(bank_title)}</a>'
            if href
            else f"<em>{escape(bank_title)}</em>"
        )
        random_groups_by_quiz[str(qg["quiz_id"])].append(
            f'<div class="quiz-random-group">'
            f"<p><strong>Random selection.</strong> Pulls {pick_count} random "
            f"question{'s' if pick_count != 1 else ''} from bank {link} at attempt time.</p>"
            f"</div>"
        )

    def _with_random_groups(rendered: str, quiz_id: str) -> str:
        blocks = random_groups_by_quiz.get(quiz_id)
        if not blocks:
            return rendered
        return rendered + "\n" + "\n".join(blocks)

    quiz_admin_entries: list[tuple[str, str]] = []
    for (quiz, raw), slug in zip(quiz_pairs, quiz_slugs, strict=True):
        path = f"quizzes/{slug}.html"
        body = _rewrite(
            _with_random_groups(
                render_quiz(quiz, raw, by_quiz.get(quiz.id, []), show_answers=False),
                quiz.id,
            )
        )
        quiz_state = content_state(raw)
        writer.write_text(
            path,
            render(
                escape(quiz.title),
                body,
                "../style.css",
                kind="quiz",
                state=quiz_state,
            ),
        )
        path_map[("quiz", quiz.id)] = path
        path_map[("quizzes::quiz", quiz.id)] = path

        # Instructor-only answer key alongside the student-facing quiz page.
        answers_path = f"quiz-answers/{slug}.html"
        answers_body = _rewrite(
            _with_random_groups(
                render_quiz(quiz, raw, by_quiz.get(quiz.id, []), show_answers=True),
                quiz.id,
            )
        )
        writer.write_text(
            answers_path,
            render(
                escape(f"{quiz.title} — Answer Key"),
                answers_body,
                "../style.css",
                kind="quiz",
                state=quiz_state,
            ),
        )
        quiz_admin_entries.append((quiz.title, answers_path))

    # Rubrics — instructor-facing, one file per rubric. RubricAssociations link
    # rubrics to the assignments that use them; we surface that backlink so
    # instructors see where each rubric is applied.
    rubric_admin_entries: list[tuple[str, str, str]] = []
    rubrics = [Rubric(r) for r in bundle.rubrics]
    rubric_slugs = unique_slugs([r.title for r in rubrics])
    associations_by_rubric: dict[str, list[RubricAssociation]] = defaultdict(list)
    for raw in bundle.rubric_associations:
        ra = RubricAssociation(raw)
        associations_by_rubric[ra.rubric_id].append(ra)
    for rubric, slug in zip(rubrics, rubric_slugs, strict=True):
        associations: list[tuple[str, str, dict]] = []
        for ra in associations_by_rubric.get(rubric.id, []):
            if (ra.association_type or "").lower() != "assignment":
                continue
            assign_slug = assigns_by_id.get(ra.association_id)
            if not assign_slug:
                continue
            assign_title = next(
                (a.title for a in assignments if a.id == ra.association_id),
                ra.association_id,
            )
            associations.append(
                (assign_title, f"../assignments/{assign_slug}.html", ra.raw)
            )
        path = f"rubrics/{slug}.html"
        writer.write_text(
            path,
            render(escape(rubric.title), rubric_body(rubric, associations), "../style.css"),
        )
        used_summary = (
            f"used by {', '.join(t for t, _, _ in associations)}" if associations else ""
        )
        rubric_admin_entries.append((rubric.title, path, used_summary))

    # Per-bank "used by quizzes" backlinks. Two paths into a bank:
    #   1. quiz_groups.assessment_question_bank_id  → random-pull-N at attempt
    #      time (the quiz_groups already gets rendered as a placeholder block
    #      inside the quiz itself, see random_groups_by_quiz above).
    #   2. quiz_questions.assessment_question_id    → direct reference to a
    #      specific bank question; we need to look up which bank that
    #      assessment_question belongs to.
    used_by_by_bank: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    quiz_title_by_id = {q.id: q.title for (q, _) in quiz_pairs}
    for qg in bundle.quiz_groups:
        bid = qg.get("assessment_question_bank_id")
        if not bid:
            continue
        qid = str(qg.get("quiz_id") or "")
        if qid not in quiz_slug_by_id:
            continue
        pick = int(qg.get("pick_count") or 0)
        note = f"random {pick} of bank" if pick else "random pull"
        used_by_by_bank[str(bid)].append(
            (
                quiz_title_by_id.get(qid, qid),
                f"../quiz-answers/{quiz_slug_by_id[qid]}.html",
                note,
            )
        )
    # quiz_question → bank via the assessment_question intermediate.
    bank_of_aq: dict[str, str] = {
        str(aq["id"]): str(aq.get("assessment_question_bank_id") or "")
        for aq in bundle.assessment_questions
    }
    direct_pairs_seen: set[tuple[str, str]] = set()
    for qq in bundle.quiz_questions:
        aq_id = qq.get("assessment_question_id")
        if aq_id is None:
            continue
        bid = bank_of_aq.get(str(aq_id))
        if not bid:
            continue
        qid = str(qq.get("quiz_id") or "")
        if qid not in quiz_slug_by_id:
            continue
        if (bid, qid) in direct_pairs_seen:
            continue
        direct_pairs_seen.add((bid, qid))
        used_by_by_bank[bid].append(
            (
                quiz_title_by_id.get(qid, qid),
                f"../quiz-answers/{quiz_slug_by_id[qid]}.html",
                "direct reference",
            )
        )

    # Question banks — one page per Canvas assessment_question_bank.
    # Instructor-only; rendered with answers visible.
    bank_admin_entries: list[tuple[str, str, int]] = []
    for raw_bank in bundle.assessment_question_banks:
        bid = str(raw_bank["id"])
        title = raw_bank.get("title") or f"Bank {bid}"
        slug = bank_slug_by_id[bid]
        questions = bank_qs_by_bank.get(bid, [])
        path = f"banks/{slug}.html"
        writer.write_text(
            path,
            render(
                escape(title),
                _rewrite(render_bank(title, questions, used_by_by_bank.get(bid, []))),
                "../style.css",
            ),
        )
        bank_admin_entries.append((title, path, len(questions)))

    # Syllabus
    syllabus_body = bundle.course.get("syllabus_body")
    has_syllabus = bool(syllabus_body)
    if has_syllabus:
        writer.write_text(
            "syllabus.html",
            render(escape(course.name), _rewrite(syllabus_body, base_href=""), "style.css"),
        )

    # ── Admin reference pages ──────────────────────────────────────────────
    # Course settings: always rendered (every course has at least name/state).
    course_settings_href = "course-settings.html"
    writer.write_text(
        course_settings_href,
        render(
            escape(f"{course.name} — Course Settings"),
            course_settings_body(course, bundle.enrollment_term),
            "style.css",
        ),
    )

    grading_scheme_html = grading_scheme_body(bundle.grading_standards)
    grading_scheme_href: str | None = None
    if grading_scheme_html:
        grading_scheme_href = "grading-scheme.html"
        writer.write_text(
            grading_scheme_href,
            render(
                escape(f"{course.name} — Grading Scheme"),
                grading_scheme_html,
                "style.css",
            ),
        )

    assignment_groups_html = assignment_groups_body(
        bundle.assignment_groups,
        bundle.assignments,
        weighting_scheme=bundle.course.get("group_weighting_scheme"),
    )
    assignment_groups_href: str | None = None
    if assignment_groups_html:
        assignment_groups_href = "assignment-groups.html"
        writer.write_text(
            assignment_groups_href,
            render(
                escape(f"{course.name} — Assignment Groups"),
                assignment_groups_html,
                "style.css",
            ),
        )

    outcomes_html = outcomes_body(
        bundle.learning_outcomes,
        bundle.learning_outcome_groups,
        bundle.outcome_links,
    )
    outcomes_href: str | None = None
    if outcomes_html:
        outcomes_href = "outcomes.html"
        writer.write_text(
            outcomes_href,
            render(
                escape(f"{course.name} — Learning Outcomes"),
                outcomes_html,
                "style.css",
            ),
        )

    # ── New Quizzes (instructor-only) ──────────────────────────────────────
    new_quiz_admin_entries: list[tuple[str, str]] = []
    nq_items_by_quiz: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for it in bundle.new_quiz_items:
        nq_items_by_quiz[str(it.get("quiz_id") or "")].append(it)

    nq_titles: list[str] = []
    for nq in bundle.new_quizzes:
        # Prefer the assignment title (what students see in Canvas nav) over
        # the NQ's internal title, which is sometimes blank.
        aid = nq.get("assignment_id")
        assign_title = ""
        if aid is not None:
            assign_title = next(
                (a.title for a in assignments if a.id == str(aid)), ""
            )
        nq_titles.append(assign_title or str(nq.get("title") or f"New Quiz {nq.get('id')}"))
    nq_slugs = unique_slugs(nq_titles) if nq_titles else []

    # NQ item bank pages — one per course-scoped bank. Account-scoped banks
    # are out of scope (would conflate course content with cross-course data).
    nq_bank_titles: list[str] = []
    nq_banks_filtered: list[Mapping[str, Any]] = []
    for ib in bundle.new_quiz_item_banks:
        ctx_type = str(ib.get("context_type") or "").lower()
        if ctx_type and ctx_type != "course":
            continue
        nq_banks_filtered.append(ib)
        nq_bank_titles.append(str(ib.get("title") or f"NQ Bank {ib.get('id')}"))
    nq_bank_slugs = unique_slugs(nq_bank_titles) if nq_bank_titles else []
    nq_bank_slug_by_id = {
        str(b["id"]): slug for b, slug in zip(nq_banks_filtered, nq_bank_slugs, strict=True)
    }
    nq_bank_title_by_id = {
        str(b["id"]): title for b, title in zip(nq_banks_filtered, nq_bank_titles, strict=True)
    }
    nq_bank_items_by_bank: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for it in bundle.new_quiz_item_bank_items:
        nq_bank_items_by_bank[str(it.get("item_bank_id") or "")].append(it)
    for ib, slug in zip(nq_banks_filtered, nq_bank_slugs, strict=True):
        bid = str(ib["id"])
        path = f"new-quiz-banks/{slug}.html"
        writer.write_text(
            path,
            render(
                escape(nq_bank_title_by_id[bid]),
                render_new_quiz_item_bank(
                    nq_bank_title_by_id[bid], nq_bank_items_by_bank.get(bid, [])
                ),
                "../style.css",
            ),
        )

    for nq, title, slug in zip(bundle.new_quizzes, nq_titles, nq_slugs, strict=True):
        qid = str(nq.get("id"))
        path = f"new-quiz-answers/{slug}.html"
        writer.write_text(
            path,
            render(
                escape(f"{title} — Answer Key"),
                render_new_quiz(
                    title,
                    nq,
                    nq_items_by_quiz.get(qid, []),
                    item_bank_titles=nq_bank_title_by_id,
                    bank_slug_by_id=nq_bank_slug_by_id,
                ),
                "../style.css",
            ),
        )
        new_quiz_admin_entries.append((title, path))

    # Admin index — collects reference pages (course settings, grading scheme,
    # assignment groups, outcomes) and assessment pages (answer keys, rubrics,
    # banks). Course settings always renders, so admin.html always exists.
    writer.write_text(
        "admin.html",
        render(
            escape(f"{course.name} — Instructor View"),
            admin_body(
                course_settings_href=course_settings_href,
                grading_scheme_href=grading_scheme_href,
                assignment_groups_href=assignment_groups_href,
                outcomes_href=outcomes_href,
                new_quiz_entries=new_quiz_admin_entries,
                quiz_entries=quiz_admin_entries,
                rubric_entries=rubric_admin_entries,
                bank_entries=bank_admin_entries,
            ),
            "style.css",
        ),
    )
    has_admin = True

    # Index (must come last so path_map is fully populated)
    body_html = index_body(course, bundle, path_map, has_syllabus, has_admin=has_admin)
    writer.write_text(
        "index.html",
        render(escape(course.name), body_html, "style.css", show_breadcrumb=False),
    )
