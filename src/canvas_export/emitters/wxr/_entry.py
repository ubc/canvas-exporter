"""Public entry point: build a WXR 1.2 XML string from a CourseBundle."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from lxml import etree
from slugify import slugify as _slugify

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters._ordering import module_sort_key
from canvas_export.emitters.identifiers import unique_slugs
from canvas_export.emitters.moodle.files import ImsccFileIndex
from canvas_export.emitters.shadow import build_shadow_assignment_map, is_shadow_assignment
from canvas_export.emitters.wxr._format import (
    parse_date,
    pick_date,
    pick_discussion_date,
    status,
)
from canvas_export.emitters.wxr._links import rewrite_canvas_links_wxr
from canvas_export.emitters.wxr._meta import assignment_meta, discussion_meta
from canvas_export.emitters.wxr._quiz import question_html, quiz_html
from canvas_export.emitters.wxr._xml import (
    CONTENT,
    DC,
    EXCERPT,
    NSMAP,
    cdata,
    channel_cat,
    item_cat,
    sub,
    wp,
)
from canvas_export.model.course import Assignment, Course, Discussion, Module, ModuleItem, Page
from canvas_export.model.question_data import MalformedQuestion, parse_question_data
from canvas_export.model.quiz import Quiz

# Built-in content-type categories: (nicename, display-name)
_TYPE_CATS: list[tuple[str, str]] = [
    ("canvas-pages", "Pages"),
    ("canvas-assignments", "Assignments"),
    ("canvas-discussions", "Discussions"),
    ("canvas-announcements", "Announcements"),
    ("canvas-quizzes", "Quizzes"),
    ("canvas-question-banks", "Question Banks"),
]


def build_wxr(
    bundle: CourseBundle,
    *,
    index: ImsccFileIndex | None = None,
) -> str:
    """Return a WXR 1.2 XML string for the given course bundle.

    Per quiz, emits TWO posts: a public student-view post (no answers) and a
    companion ``-answer-key`` post with ``wp:status=private`` containing the
    answer key. WordPress shows ``private`` posts only to authenticated
    editors, matching the answer-key gating of the HTML emitter without
    introducing a CLI flag.

    ``index`` (when supplied by the orchestrator) lets the link-rewriter
    resolve Blueprint-foreign attachment references via the IMSCC hash
    index. With no ``index`` foreign refs fall back to ``data-canvas-filename``
    only, since the rewriter can't compute a ``data-imscc-path`` without
    the cartridge.
    """
    course = Course(bundle.course)

    rss = etree.Element("rss", version="2.0", nsmap=NSMAP)
    channel = etree.SubElement(rss, "channel")

    sub(channel, "title", course.name)
    sub(channel, "link", "")
    sub(channel, "description", "")
    sub(channel, "language", "en-US")
    wp(channel, "wxr_version", "1.2")
    wp(channel, "base_site_url", "https://example.com", cdata=True)
    wp(channel, "base_blog_url", "https://example.com", cdata=True)

    # Content-type categories (term IDs 1-5)
    for term_id, (nicename, name) in enumerate(_TYPE_CATS, 1):
        channel_cat(channel, term_id, nicename, name)

    # One category per module (term IDs starting at 100)
    modules = sorted(bundle.modules, key=module_sort_key)
    mod_slug: dict[str, str] = {}  # module_id → nicename
    mod_name: dict[str, str] = {}  # module_id → display name
    for term_id, raw_mod in enumerate(modules, 100):
        mod = Module(raw_mod)
        nicename = f"canvas-module-{_slugify(mod.name) or mod.id}"
        mod_slug[mod.id] = nicename
        mod_name[mod.id] = mod.name
        channel_cat(channel, term_id, nicename, mod.name)

    # Map (lowercased content_type, content_id) → list of module IDs
    content_modules: dict[tuple[str, str], list[str]] = defaultdict(list)
    for raw_mi in bundle.module_items:
        ct = (raw_mi.get("content_type") or "").lower()
        cid = str(raw_mi.get("content_id") or "")
        mid = ModuleItem(raw_mi).module_id
        if ct and cid and mid:
            content_modules[(ct, cid)].append(mid)

    post_counter = 0

    def _add_item(
        *,
        title: str,
        slug: str,
        body: str,
        post_type: str,
        type_nicename: str,
        type_name: str,
        date_iso: str | datetime | None,
        status: str = "publish",
        position: int = 0,
        module_key: tuple[str, str] | None = None,
    ) -> None:
        nonlocal post_counter
        post_counter += 1
        wp_date, pub_date = parse_date(date_iso)

        item = etree.SubElement(channel, "item")
        sub(item, "title", title)
        sub(item, "link", "")
        sub(item, "pubDate", pub_date)
        cdata(item, f"{{{DC}}}creator", "canvas")
        cdata(item, f"{{{CONTENT}}}encoded", body)
        cdata(item, f"{{{EXCERPT}}}encoded", "")
        wp(item, "post_id", str(post_counter))
        wp(item, "post_date", wp_date, cdata=True)
        wp(item, "post_date_gmt", wp_date, cdata=True)
        wp(item, "comment_status", "closed", cdata=True)
        wp(item, "ping_status", "closed", cdata=True)
        wp(item, "post_name", slug, cdata=True)
        wp(item, "status", status, cdata=True)
        wp(item, "post_parent", "0")
        wp(item, "menu_order", str(position))
        wp(item, "post_type", post_type, cdata=True)
        wp(item, "post_password", "", cdata=True)
        wp(item, "is_sticky", "0")
        item_cat(item, type_nicename, type_name)
        if module_key:
            for mid in content_modules.get(module_key, []):
                if mid in mod_slug:
                    item_cat(item, mod_slug[mid], mod_name[mid])

    # Pre-compute slugs + per-id lookup maps so inline link rewriting can
    # resolve targets before any body is emitted. Slugs are deduplicated
    # within their own kind; cross-kind collisions are unlikely but not
    # actively prevented (matches existing HTML emitter assumptions).
    pages = [Page(p) for p in bundle.pages]
    page_slugs = unique_slugs([p.url or p.title for p in pages])
    assignments = [Assignment(a) for a in bundle.assignments]
    assignment_slugs = unique_slugs([a.title for a in assignments])
    discussions = [Discussion(d) for d in bundle.discussions]
    discussion_slugs = unique_slugs([d.title for d in discussions])
    quiz_pairs = [(Quiz(raw), raw) for raw in bundle.quizzes]
    # Deduplicate student + answer-key slugs together so an instructor's
    # quiz titled "Foo Answer Key" can't collide with the synthetic
    # "-answer-key" suffix of another quiz.
    all_quiz_labels = [q.title for q, _ in quiz_pairs] + [
        f"{q.title} — Answer Key" for q, _ in quiz_pairs
    ]
    combined = unique_slugs(all_quiz_labels)
    n_quizzes = len(quiz_pairs)
    quiz_slugs = combined[:n_quizzes]
    answer_key_slugs = combined[n_quizzes:]

    pages_by_url = {p.url: slug for p, slug in zip(pages, page_slugs, strict=True) if p.url}
    assigns_by_id = {a.id: slug for a, slug in zip(assignments, assignment_slugs, strict=True)}
    discussions_by_id = {d.id: slug for d, slug in zip(discussions, discussion_slugs, strict=True)}
    quizzes_by_id = {q.id: slug for (q, _), slug in zip(quiz_pairs, quiz_slugs, strict=True)}

    # Canvas shadow assignments — every gradeable quiz / graded discussion
    # has one. They'd otherwise appear as duplicate "Assignments" posts that
    # compete with the real quiz/discussion post.
    shadow_map = build_shadow_assignment_map(bundle)
    shadow_to_quiz_slug: dict[str, str] = {}
    shadow_to_discussion_slug: dict[str, str] = {}
    for shadow_id, (kind, target_id) in shadow_map.items():
        if kind == "quiz" and target_id in quizzes_by_id:
            shadow_to_quiz_slug[shadow_id] = quizzes_by_id[target_id]
        elif kind == "discussion" and target_id in discussions_by_id:
            shadow_to_discussion_slug[shadow_id] = discussions_by_id[target_id]
    # Drop shadows out of assigns_by_id so link rewriting doesn't surface the
    # dead stub path (parity with HTML emitter).
    assigns_by_id = {aid: slug for aid, slug in assigns_by_id.items() if aid not in shadow_map}

    course_id = course.id

    def _rewrite(body: str) -> str:
        return rewrite_canvas_links_wxr(
            body,
            course_id,
            pages_by_url,
            assigns_by_id,
            quizzes_by_id,
            discussions_by_id,
            shadow_assignment_to_quiz_slug=shadow_to_quiz_slug,
            shadow_assignment_to_discussion_slug=shadow_to_discussion_slug,
            bundle=bundle,
            index=index,
        )

    # Syllabus
    if course.syllabus_body:
        _add_item(
            title=f"{course.name} — Syllabus",
            slug="syllabus",
            body=_rewrite(course.syllabus_body),
            post_type="page",
            type_nicename="canvas-pages",
            type_name="Pages",
            date_iso=bundle.course.get("start_at"),
        )

    # Pages
    for page, slug in zip(pages, page_slugs, strict=True):
        _add_item(
            title=page.title,
            slug=slug,
            body=_rewrite(page.body),
            post_type="page",
            type_nicename="canvas-pages",
            type_name="Pages",
            date_iso=pick_date(page.raw),
            status="publish" if page.published else "draft",
            module_key=("page", page.id),
        )

    # Assignments — skip Canvas's gradebook shadows.
    for assign, slug in zip(assignments, assignment_slugs, strict=True):
        if is_shadow_assignment(assign.raw, shadow_map):
            continue
        meta = assignment_meta(assign.raw)
        body = f"{meta}\n{assign.description}" if meta else assign.description
        _add_item(
            title=assign.title,
            slug=slug,
            body=_rewrite(body),
            post_type="post",
            type_nicename="canvas-assignments",
            type_name="Assignments",
            date_iso=pick_date(assign.raw),
            status=status(assign.raw),
            module_key=("assignment", assign.id),
        )

    # Discussions
    for disc, slug in zip(discussions, discussion_slugs, strict=True):
        if disc.is_announcement:
            type_nicename, type_name = "canvas-announcements", "Announcements"
        else:
            type_nicename, type_name = "canvas-discussions", "Discussions"
        meta = discussion_meta(disc.raw)
        body = f"{meta}\n{disc.message}" if meta else disc.message
        _add_item(
            title=disc.title,
            slug=slug,
            body=_rewrite(body),
            post_type="post",
            type_nicename=type_nicename,
            type_name=type_name,
            date_iso=pick_discussion_date(disc.raw),
            status=status(disc.raw),
            module_key=("discussiontopic", disc.id),
        )

    # Question banks — emitted as private WP pages. Build hydration map so
    # quiz_questions referencing a bank can pull question_data from the bank.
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

    # quiz_groups → random-pull placeholders, rendered inside each quiz body.
    random_groups_by_quiz: dict[str, list[str]] = defaultdict(list)
    for qg in bundle.quiz_groups:
        bank_id = qg.get("assessment_question_bank_id")
        if not bank_id:
            continue
        bid = str(bank_id)
        bank_title = banks_by_id.get(bid, {}).get("title") or f"Bank {bid}"
        pick_count = int(qg.get("pick_count") or 0)
        bank_slug = bank_slug_by_id.get(bid)
        link = (
            f'<a href="/{bank_slug}/">{bank_title}</a>' if bank_slug else f"<em>{bank_title}</em>"
        )
        random_groups_by_quiz[str(qg["quiz_id"])].append(
            f'<div class="quiz-random-group">'
            f"<p><strong>Random selection.</strong> Pulls {pick_count} random "
            f"question{'s' if pick_count != 1 else ''} from bank {link} at attempt time.</p>"
            f"</div>"
        )

    # Quizzes — two posts each: published student view + private answer-key view.
    by_quiz: dict[str, list[dict]] = defaultdict(list)
    for q_raw in bundle.quiz_questions:
        by_quiz[str(q_raw["quiz_id"])].append(_hydrate(q_raw))

    for i, ((quiz, raw), slug) in enumerate(zip(quiz_pairs, quiz_slugs, strict=True)):
        questions = by_quiz.get(quiz.id, [])
        random_blocks = "\n".join(random_groups_by_quiz.get(quiz.id, []))
        student_body = _rewrite(quiz_html(quiz, raw, questions, show_answers=False))
        if random_blocks:
            student_body += "\n" + random_blocks
        _add_item(
            title=quiz.title,
            slug=slug,
            body=student_body,
            post_type="post",
            type_nicename="canvas-quizzes",
            type_name="Quizzes",
            date_iso=pick_date(raw),
            status=status(raw),
            module_key=("quiz", quiz.id),
        )
        answer_body = _rewrite(quiz_html(quiz, raw, questions, show_answers=True))
        if random_blocks:
            answer_body += "\n" + random_blocks
        _add_item(
            title=f"{quiz.title} — Answer Key",
            slug=answer_key_slugs[i],
            body=answer_body,
            post_type="post",
            type_nicename="canvas-quizzes",
            type_name="Quizzes",
            date_iso=pick_date(raw),
            status="private",
            module_key=("quiz", quiz.id),
        )

    # Question banks — one private page per bank. Rendered with answers
    # always visible since banks are instructor content.
    for raw_bank in bundle.assessment_question_banks:
        bid = str(raw_bank["id"])
        title = raw_bank.get("title") or f"Bank {bid}"
        slug = bank_slug_by_id[bid]
        questions = bank_qs_by_bank.get(bid, [])
        # Reuse the answer-key rendering path for bank questions. Build a
        # minimal Quiz-shaped wrapper so quiz_html's interface fits.
        body_parts = [
            f"<p><em>{len(questions)} question{'s' if len(questions) != 1 else ''}.</em></p>"
        ]
        for idx, q_raw in enumerate(questions, 1):
            try:
                qd = parse_question_data(q_raw.get("question_data"))
            except MalformedQuestion:
                continue
            body_parts.append(question_html(idx, qd, show_answers=True))
        body = (
            "<hr/>".join(body_parts) if body_parts else "<p><em>No questions in this bank.</em></p>"
        )
        _add_item(
            title=title,
            slug=slug,
            body=body,
            post_type="page",
            type_nicename="canvas-question-banks",
            type_name="Question Banks",
            date_iso=None,
            status="private",
        )

    return etree.tostring(rss, xml_declaration=True, encoding="UTF-8", pretty_print=True).decode(
        "utf-8"
    )
