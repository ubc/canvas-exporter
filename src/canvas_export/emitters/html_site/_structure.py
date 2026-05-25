"""Index/admin pages — module TOC and instructor-only landing."""

from __future__ import annotations

from html import escape
from typing import Any

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters._ordering import module_sort_key
from canvas_export.emitters.html_site._badges import (
    badges_html,
    content_state,
    state_badge_html,
)
from canvas_export.emitters.html_site._format import format_display_date
from canvas_export.model.course import (
    Assignment,
    Course,
    Discussion,
    Module,
    ModuleItem,
    Page,
)
from canvas_export.model.quiz import Quiz

# Map module-item content_type strings (lowercased, no spaces) onto our
# badge "kind" vocabulary. Canvas's content_tags table uses the model name
# (e.g. "Assignment", "WikiPage", "DiscussionTopic") which we already
# lower-strip into the path_map keys at render time.
_KIND_BY_MODULE_TYPE: dict[str, str] = {
    "page": "page",
    "wikipage": "page",
    "assignment": "assignment",
    "quiz": "quiz",
    "quizzes::quiz": "quiz",
    "discussiontopic": "discussion",
    "discussion": "discussion",
}


def _toc_link(
    href: str,
    title: str,
    badges: str = "",
    date_text: str | None = None,
) -> str:
    """Render a TOC ``<li><a>`` with title left-aligned, optional date, and badges right.

    Title goes inside ``.toc-title`` and badges (already-rendered HTML) inside
    ``.toc-badges``; the parent anchor uses flex layout so badges hug the
    right edge regardless of title length. *date_text* (e.g. "Mar 3, 2026")
    renders as a small grey ``.toc-date`` span between title and badges.
    """
    date_span = f'<span class="toc-date">{escape(date_text)}</span>' if date_text else ""
    badge_span = f'<span class="toc-badges">{badges}</span>' if badges else ""
    return (
        f'<li><a href="{escape(href)}">'
        f'<span class="toc-title">{escape(title)}</span>'
        f"{date_span}{badge_span}"
        "</a></li>"
    )


def _format_group_weight(group: dict[str, Any]) -> str:
    """Render an assignment group's weight + drop rule as a small subtitle.

    Empty/zero weight returns ``""`` so groups without grade weighting (e.g.
    "Assignments" buckets that hold ungraded items) don't show a meaningless
    "0%" label.
    """
    pieces: list[str] = []
    weight = group.get("group_weight")
    try:
        weight_f = float(weight) if weight is not None else 0.0
    except TypeError, ValueError:
        weight_f = 0.0
    if weight_f:
        pieces.append(f"{weight_f:g}%")
    rules = group.get("rules")
    if isinstance(rules, str) and rules:
        # CD2 returns rules as a CSV-ish string ("drop_lowest:1,never_drop:[]")
        # or as a parsed dict via Glue projection. Handle both.
        if rules.startswith("{"):
            try:
                import json as _json

                parsed = _json.loads(rules)
            except ValueError, TypeError:
                parsed = None
            rules_dict = parsed if isinstance(parsed, dict) else None
        else:
            rules_dict = {}
            for token in rules.split(","):
                if ":" in token:
                    k, v = token.split(":", 1)
                    rules_dict[k.strip()] = v.strip()
    elif isinstance(rules, dict):
        rules_dict = rules
    else:
        rules_dict = None
    if rules_dict:
        drop_lo = rules_dict.get("drop_lowest")
        drop_hi = rules_dict.get("drop_highest")
        if drop_lo and str(drop_lo) not in ("0", "[]"):
            pieces.append(f"drop lowest {drop_lo}")
        if drop_hi and str(drop_hi) not in ("0", "[]"):
            pieces.append(f"drop highest {drop_hi}")
    return " · ".join(pieces)


def _assignments_section(
    bundle: CourseBundle,
    path_map: dict[tuple[str, str], str],
    referenced: set[tuple[str, str]],
) -> str:
    """Render standalone assignments grouped by ``assignment_groups.position``.

    Canvas presents assignments under their assignment_group with the group
    weight and any drop-lowest rules. Mirroring that here lets instructors
    see how the gradebook is structured at a glance.
    """
    # Bucket assignments by group.
    groups_sorted = sorted(
        bundle.assignment_groups, key=lambda g: (g.get("position") or 0, g.get("id") or 0)
    )
    # `Any`-typed buckets so TypedDict rows from bundle.assignments can be
    # stashed and re-wrapped via `Assignment(raw)` without ty rejecting the
    # TypedDict-into-dict assignment.
    by_group: dict[str, list[Any]] = {str(g.get("id", "")): [] for g in groups_sorted}
    ungrouped: list[Any] = []
    for raw in bundle.assignments:
        a = Assignment(raw)
        if ("assignment", a.id) in referenced:
            continue
        # Skip Canvas's shadow assignments — every quiz and graded discussion
        # auto-creates one for gradebook integration; the real activity is
        # already linked elsewhere.
        sub_types = {t.lower() for t in a.submission_types}
        if "online_quiz" in sub_types or "discussion_topic" in sub_types:
            continue
        gid = a.assignment_group_id or ""
        if gid in by_group:
            by_group[gid].append(raw)
        else:
            ungrouped.append(raw)

    body_parts: list[str] = []
    for g in groups_sorted:
        gid = str(g.get("id", ""))
        rows = by_group.get(gid) or []
        if not rows:
            continue
        items: list[str] = []
        for raw in rows:
            a = Assignment(raw)
            href = path_map.get(("assignment", a.id))
            if not href:
                continue
            badges = badges_html("assignment", content_state(raw))
            items.append(_toc_link(href, a.title, badges))
        if not items:
            continue
        gname = escape(str(g.get("name") or "Assignments"))
        weight_html = _format_group_weight(g)
        weight_span = (
            f' <span class="group-weight">{escape(weight_html)}</span>' if weight_html else ""
        )
        body_parts.append(
            f'<h3 class="assignment-group">{gname}{weight_span}</h3>\n<ul>\n{"".join(items)}\n</ul>'
        )
    if ungrouped:
        items = []
        for raw in ungrouped:
            a = Assignment(raw)
            href = path_map.get(("assignment", a.id))
            if href:
                badges = badges_html("assignment", content_state(raw))
                items.append(_toc_link(href, a.title, badges))
        if items:
            body_parts.append(
                f'<h3 class="assignment-group">Other</h3>\n<ul>\n{"".join(items)}\n</ul>'
            )

    if not body_parts:
        return ""
    return '<div class="toc-module"><h2>Assignments</h2>\n' + "\n".join(body_parts) + "\n</div>"


def admin_body(
    *,
    course_settings_href: str | None = None,
    grading_scheme_href: str | None = None,
    assignment_groups_href: str | None = None,
    outcomes_href: str | None = None,
    new_quiz_entries: list[tuple[str, str]] | None = None,
    quiz_entries: list[tuple[str, str]] | None = None,
    rubric_entries: list[tuple[str, str, str]] | None = None,
    bank_entries: list[tuple[str, str, int]] | None = None,
) -> str:
    """Index page for instructor-only content.

    Reference sections come first (course settings, grading scheme, assignment
    groups, outcomes) then assessment sections (NQ + classic quiz answer keys,
    rubrics, banks). Each section is rendered only when its argument is truthy.
    """
    parts: list[str] = [
        '<div class="admin-banner"><strong>Instructor view</strong> &mdash; '
        "this page collects reference and answer-key content that isn't part "
        "of the main course navigation.</div>"
    ]

    # Reference / configuration: small single-link entries grouped into one
    # section so they don't visually compete with the per-item lists below.
    ref_links: list[tuple[str, str]] = []
    if course_settings_href:
        ref_links.append(("Course settings", course_settings_href))
    if grading_scheme_href:
        ref_links.append(("Grading scheme", grading_scheme_href))
    if assignment_groups_href:
        ref_links.append(("Assignment groups", assignment_groups_href))
    if outcomes_href:
        ref_links.append(("Learning outcomes", outcomes_href))
    if ref_links:
        items = "".join(
            f'<li><a href="{escape(href)}">{escape(title)}</a></li>' for title, href in ref_links
        )
        parts.append(
            f'<div class="toc-module"><h2>Reference</h2>\n<ul>\n{items}\n</ul>\n</div>'
        )

    if new_quiz_entries:
        items = "".join(
            f'<li><a href="{escape(href)}">{escape(title)}</a></li>'
            for title, href in new_quiz_entries
        )
        parts.append(
            f'<div class="toc-module"><h2>New Quizzes (answer keys)</h2>\n<ul>\n{items}\n</ul>\n</div>'
        )
    if quiz_entries:
        items = "".join(
            f'<li><a href="{escape(href)}">{escape(title)}</a></li>' for title, href in quiz_entries
        )
        parts.append(
            f'<div class="toc-module"><h2>Quiz answer keys</h2>\n<ul>\n{items}\n</ul>\n</div>'
        )
    if rubric_entries:
        items = "".join(
            f'<li><a href="{escape(href)}">{escape(title)}</a>'
            f"{' &mdash; ' + escape(used) if used else ''}</li>"
            for title, href, used in rubric_entries
        )
        parts.append(f'<div class="toc-module"><h2>Rubrics</h2>\n<ul>\n{items}\n</ul>\n</div>')
    if bank_entries:
        items = "".join(
            f'<li><a href="{escape(href)}">{escape(title)}</a> '
            f"<em>({n} question{'s' if n != 1 else ''})</em></li>"
            for title, href, n in bank_entries
        )
        parts.append(
            f'<div class="toc-module"><h2>Question banks</h2>\n<ul>\n{items}\n</ul>\n</div>'
        )
    return "\n".join(parts)


def index_body(
    course: Course,
    bundle: CourseBundle,
    path_map: dict[tuple[str, str], str],
    has_syllabus: bool,
    has_admin: bool = False,
) -> str:
    items_by_module: dict[str, list[ModuleItem]] = {}
    for raw in bundle.module_items:
        mi = ModuleItem(raw)
        items_by_module.setdefault(mi.module_id, []).append(mi)

    # Build (kind, id) -> raw row lookup so badge rendering for module items
    # has access to the underlying content's workflow_state without re-walking
    # the bundle each time. Value type is the row's TypedDict family — Any
    # keeps that flexible without ty rejecting TypedDict-into-dict assigns.
    raw_by_key: dict[tuple[str, str], Any] = {}
    for p in bundle.pages:
        pid = str(p.get("id", ""))
        raw_by_key[("page", pid)] = p
        raw_by_key[("wikipage", pid)] = p
    for a in bundle.assignments:
        raw_by_key[("assignment", str(a.get("id", "")))] = a
    for q in bundle.quizzes:
        qid = str(q.get("id", ""))
        raw_by_key[("quiz", qid)] = q
        raw_by_key[("quizzes::quiz", qid)] = q
    for d in bundle.discussions:
        did = str(d.get("id", ""))
        raw_by_key[("discussiontopic", did)] = d
        raw_by_key[("discussion", did)] = d

    def _link_with_badges(href: str, title: str, ct: str, content_id: str) -> str:
        kind = _KIND_BY_MODULE_TYPE.get(ct)
        raw = raw_by_key.get((ct, content_id))
        badges = badges_html(kind, content_state(raw)) if kind and raw is not None else ""
        return _toc_link(href, title, badges)

    parts: list[str] = []
    if has_syllabus:
        parts.append('<a class="syllabus-link" href="syllabus.html">Syllabus</a>')

    # Front page — Canvas's default landing tile when ``courses.default_view``
    # is "wiki". The pointer is on ``wikis.front_page_url`` (a wiki_pages.url
    # slug); cross-reference into ``path_map`` to find the rendered file.
    fp_url = (bundle.wiki or {}).get("front_page_url") if bundle.wiki else None
    default_view = (course.raw.get("default_view") or "").lower()
    if default_view == "wiki" and fp_url:
        fp_page = next((p for p in bundle.pages if p.get("url") == fp_url), None)
        if fp_page is not None:
            fp_id = str(fp_page.get("id", ""))
            fp_href = path_map.get(("page", fp_id)) or path_map.get(("wikipage", fp_id))
            if fp_href:
                fp_title = escape(fp_page.get("title") or "Course Home")
                parts.append(
                    '<div class="front-page-card">'
                    '<p class="front-page-label">Course home</p>'
                    f'<a class="front-page-link" href="{escape(fp_href)}">{fp_title}</a>'
                    "</div>"
                )

    referenced: set[tuple[str, str]] = set()
    for raw in sorted(bundle.modules, key=module_sort_key):
        m = Module(raw)
        li_items: list[str] = []
        for mi in sorted(items_by_module.get(m.id, []), key=lambda x: x.position):
            ct = (mi.content_type or "").lower().replace(" ", "")
            href = path_map.get((ct, mi.content_id or ""))
            if href:
                if mi.content_id:
                    referenced.add((ct, mi.content_id))
                li_items.append(_link_with_badges(href, mi.title, ct, mi.content_id or ""))
            elif ct in ("externalurl", "externaltool", "contextexternaltool") and mi.url:
                li_items.append(
                    f'<li><a href="{escape(mi.url)}" target="_blank" rel="noopener">'
                    f"{escape(mi.title)}</a></li>"
                )
            else:
                li_items.append(f'<li><span class="item-label">{escape(mi.title)}</span></li>')
        ul = f"<ul>\n{''.join(li_items)}\n</ul>" if li_items else ""
        module_state_pill = state_badge_html(content_state(raw))
        parts.append(
            f'<div class="toc-module"><h2>{escape(m.name)}{module_state_pill}</h2>\n{ul}\n</div>'
        )

    # Announcements — Canvas rarely lists these in modules, so they'd otherwise
    # be invisible from the index even though their files exist on disk.
    announcement_items: list[str] = []
    for raw in sorted(
        bundle.discussions, key=lambda r: (str(r.get("posted_at") or ""), str(r.get("id")))
    ):
        d = Discussion(raw)
        if not d.is_announcement:
            continue
        href = path_map.get(("announcement", d.id)) or path_map.get(("discussiontopic", d.id))
        if href:
            badges = badges_html("announcement", content_state(d.raw))
            date_text = format_display_date(d.raw.get("posted_at") or d.raw.get("created_at"))
            announcement_items.append(_toc_link(href, d.title, badges, date_text=date_text))
    if announcement_items:
        parts.append(
            '<div class="toc-module"><h2>Announcements</h2>\n'
            f"<ul>\n{''.join(announcement_items)}\n</ul>\n</div>"
        )

    # Standalone content — pages / assignments / quizzes / discussions that
    # aren't pinned in any module. Canvas's left navigation surfaces these as
    # separate top-level sections (Pages, Assignments, Quizzes, Discussions);
    # mirror that structure instead of dumping everything into one "Other"
    # bucket.

    page_items: list[str] = []
    for raw in bundle.pages:
        p = Page(raw)
        if ("page", p.id) in referenced or ("wikipage", p.id) in referenced:
            continue
        href = path_map.get(("page", p.id))
        if href:
            badges = badges_html("page", content_state(raw))
            date_text = format_display_date(raw.get("updated_at"))
            page_items.append(_toc_link(href, p.title, badges, date_text=date_text))
    if page_items:
        parts.append(
            f'<div class="toc-module"><h2>Pages</h2>\n<ul>\n{"".join(page_items)}\n</ul>\n</div>'
        )

    parts.append(_assignments_section(bundle, path_map, referenced))

    quiz_items: list[str] = []
    for raw in bundle.quizzes:
        q = Quiz(raw)
        if ("quiz", q.id) in referenced or ("quizzes::quiz", q.id) in referenced:
            continue
        href = path_map.get(("quiz", q.id))
        if href:
            badges = badges_html("quiz", content_state(raw))
            quiz_items.append(_toc_link(href, q.title, badges))
    if quiz_items:
        parts.append(
            f'<div class="toc-module"><h2>Quizzes</h2>\n<ul>\n{"".join(quiz_items)}\n</ul>\n</div>'
        )

    discussion_items: list[str] = []
    for raw in bundle.discussions:
        d = Discussion(raw)
        if d.is_announcement:
            continue
        if ("discussiontopic", d.id) in referenced or ("discussion", d.id) in referenced:
            continue
        href = path_map.get(("discussiontopic", d.id))
        if href:
            badges = badges_html("discussion", content_state(raw))
            discussion_items.append(_toc_link(href, d.title, badges))
    if discussion_items:
        parts.append(
            '<div class="toc-module"><h2>Discussions</h2>\n'
            f"<ul>\n{''.join(discussion_items)}\n</ul>\n</div>"
        )

    if has_admin:
        parts.append(
            '<a class="admin-link" href="admin.html">Instructor view (answer keys, rubrics)</a>'
        )

    return "\n".join(parts)
