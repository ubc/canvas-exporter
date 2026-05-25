"""Walk a Canvas course bundle and produce a deterministic backup plan.

A :class:`BackupPlan` is the moral equivalent of CC's ``ResourceMap``:
the single source-of-truth for what activities and sections exist in the
output, what cmids/sectionids/instanceids they carry, and where each
activity sits in the section tree. Every downstream emitter reads from
the plan rather than re-walking ``CourseBundle``.

Section layout:
- **Section 0** ("General") — syllabus (if present) and every announcement.
- **Section 1..N** — one per Canvas module, in ``position`` order, holding
  that module's items in ``position`` order.
- **Section N+1** ("Other Content", only if non-empty) — pages, assignments,
  quizzes, and discussions that aren't referenced by any module_item.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters._ordering import module_item_sort_key, module_sort_key
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.shadow import build_shadow_assignment_map, is_shadow_assignment
from canvas_export.model.course import (
    Assignment,
    Attachment,
    Discussion,
    Module,
    ModuleItem,
    Page,
)
from canvas_export.model.new_quiz import NewQuizRow
from canvas_export.model.quiz import Quiz
from canvas_export.model.rows import (
    AssignmentRow,
    ModuleItemRow,
    PageRow,
    QuizRow,
)
from canvas_export.types import ModName

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ActivityRef:
    """Everything an emitter needs to render one activity directory."""

    modname: ModName
    cmid: int
    instanceid: int
    contextid: int
    sectionid: int
    sectionnumber: int
    title: str
    visible: bool
    canvas_kind: str  # "page", "assignment", "discussion", "announcement", ...
    canvas_id: str | None  # None for synthetic activities (subheaders, etc.)
    directory: str = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "directory", f"activities/{self.modname}_{self.cmid}")


@dataclass(frozen=True)
class SectionRef:
    sectionid: int
    number: int  # 0..N
    name: str  # human-readable; section 0 conventionally empty
    summary: str  # HTML (e.g., module description)
    visible: bool
    timemodified: object = None  # Canvas module updated_at; None for synthetic sections.


@dataclass(frozen=True)
class LinkTargets:
    """Maps a Canvas in-course link to the matching Moodle cmid + modname.

    Populated at the end of :func:`build_plan`. Used by
    :func:`rewrite_pluginfile_html` to convert ``/courses/<cid>/pages/<slug>``
    style URLs in HTML bodies to Moodle's restore-time placeholders
    (``$@PAGEVIEWBYID*<cmid>@$``, ``$@ASSIGNVIEWBYID*<cmid>@$``,
    ``$@QUIZVIEWBYID*<cmid>@$``, ``$@FORUMVIEWBYID*<cmid>@$``). Moodle's
    per-mod ``restore_decode_rule`` rewrites those to the destination
    course's actual URLs at restore time.

    Values are ``(modname, cmid)`` tuples — the modname picks the placeholder
    family. Assignment lookups are shadow-aware: a Canvas ``/assignments/X``
    URL whose ``X`` is the auto-shadow for a quiz/discussion/new-quiz is
    routed to the underlying quiz or forum cmid, matching how the html_site
    emitter handles the same case.
    """

    canvas_course_id: str
    moodle_course_id: int  # for /courses/<cid> and /courses/<cid>/modules (index)
    pages: dict[str, tuple[str, int]]  # wiki_pages.url AND canvas page id → ("page", cmid)
    assignments: dict[
        str, tuple[str, int]
    ]  # canvas assignment id → ("assign"|"quiz"|"forum", cmid)
    quizzes: dict[str, tuple[str, int]]  # canvas quiz id → ("quiz", cmid)
    discussions: dict[str, tuple[str, int]]  # canvas discussion id → ("forum", cmid)
    modules: dict[str, tuple[str, int]]  # canvas module id → ("section", moodle_sectionid)


@dataclass
class BackupPlan:
    sections: list[SectionRef] = field(default_factory=list)
    activities: list[ActivityRef] = field(default_factory=list)
    section_sequence: dict[int, list[int]] = field(default_factory=dict)
    """sectionid → ordered list of cmids in that section."""
    link_targets: LinkTargets | None = None


def build_plan(bundle: CourseBundle, refs: CourseRefs, ids: MoodleIdAllocator) -> BackupPlan:
    plan = BackupPlan()

    # Section 0: General — syllabus + announcements + (later) standalone content.
    section0_id = ids.section_id(f"course:{refs.canvas_course_id}:general")
    plan.sections.append(
        SectionRef(
            sectionid=section0_id,
            number=0,
            name="",
            summary="",
            visible=True,
        )
    )
    plan.section_sequence[section0_id] = []

    # Index pages/assignments/quizzes/discussions by id for module-item lookup.
    pages_by_id = {str(p["id"]): p for p in bundle.pages}
    assigns_by_id = {str(a["id"]): a for a in bundle.assignments}
    quizzes_by_id = {str(q["id"]): q for q in bundle.quizzes}
    discussions_by_id = {str(d["id"]): d for d in bundle.discussions}
    attachments_by_id = {str(f["id"]): f for f in bundle.attachments}

    # Shadow assignment map (assignment_id → (kind, target_id)) covers
    # classic quizzes, graded discussions, and New Quizzes. The planner uses
    # the "new_quiz" kind to redirect a module item that points at the
    # shadow's assignment id to a quiz activity backed by the NQ instead of
    # an empty mod_assign placeholder.
    shadow_map = build_shadow_assignment_map(bundle)
    new_quizzes_by_id = {str(q["id"]): q for q in bundle.new_quizzes if q.get("id") is not None}

    referenced: set[tuple[str, str]] = set()  # (canvas_kind, canvas_id) seen in modules

    # Syllabus → mod_page in section 0.
    syllabus_body = bundle.course.get("syllabus_body") or ""
    if syllabus_body.strip():
        title = "Syllabus"
        canvas_id = f"syllabus:{refs.canvas_course_id}"
        cmid = ids.cmid("page", canvas_id)
        plan.activities.append(
            ActivityRef(
                modname="page",
                cmid=cmid,
                instanceid=ids.instance_id("page", canvas_id),
                contextid=ids.context_id("module", cmid),
                sectionid=section0_id,
                sectionnumber=0,
                title=title,
                visible=True,
                canvas_kind="syllabus",
                canvas_id=None,
            )
        )
        plan.section_sequence[section0_id].append(cmid)

    # Announcements → mod_forum (type=news) in section 0, ordered by posted_at.
    announcements = sorted(
        [d for d in bundle.discussions if Discussion(d).is_announcement],
        key=lambda d: (str(d.get("posted_at") or ""), str(d.get("id"))),
    )
    for raw in announcements:
        d = Discussion(raw)
        cmid = ids.cmid("forum", f"announcement:{d.id}")
        plan.activities.append(
            ActivityRef(
                modname="forum",
                cmid=cmid,
                instanceid=ids.instance_id("forum", f"announcement:{d.id}"),
                contextid=ids.context_id("module", cmid),
                sectionid=section0_id,
                sectionnumber=0,
                title=d.title,
                visible=True,
                canvas_kind="announcement",
                canvas_id=d.id,
            )
        )
        plan.section_sequence[section0_id].append(cmid)
        referenced.add(("announcement", d.id))

    # Sections 1..N: one per Canvas module, in position order.
    modules = sorted(bundle.modules, key=module_sort_key)
    items_by_module: dict[str, list[ModuleItemRow]] = {}
    for raw in bundle.module_items:
        items_by_module.setdefault(ModuleItem(raw).module_id, []).append(raw)

    seen_cmids: set[int] = set()
    for module_index, raw_mod in enumerate(modules, start=1):
        mod = Module(raw_mod)
        secid = ids.section_id(mod.id)
        plan.sections.append(
            SectionRef(
                sectionid=secid,
                number=module_index,
                name=mod.name,
                summary="",
                visible=raw_mod.get("workflow_state") != "deleted",
                timemodified=raw_mod.get("updated_at"),
            )
        )
        plan.section_sequence[secid] = []

        items = sorted(items_by_module.get(mod.id, []), key=module_item_sort_key)
        for raw_item in items:
            item = ModuleItem(raw_item)
            ref = _activity_for_item(
                item,
                module_index,
                secid,
                pages_by_id,
                assigns_by_id,
                quizzes_by_id,
                discussions_by_id,
                attachments_by_id,
                ids,
                referenced,
                shadow_map=shadow_map,
                new_quizzes_by_id=new_quizzes_by_id,
            )
            if ref is None:
                continue
            if ref.cmid in seen_cmids:
                # Canvas allows the same content (assignment, page, quiz, etc.) to
                # be linked from multiple modules. Moodle requires a course module
                # to live in exactly one section, so we keep the first occurrence.
                log.warning(
                    "module_item %s references %s %s already linked from an earlier module; "
                    "keeping first occurrence (Moodle cmids belong to one section)",
                    item.id,
                    ref.canvas_kind,
                    ref.canvas_id,
                )
                continue
            seen_cmids.add(ref.cmid)
            plan.activities.append(ref)
            plan.section_sequence[secid].append(ref.cmid)

    # "Other Content" section (last) for any pages/assignments/quizzes/discussions
    # not referenced by a module_item. Keeps Moodle from silently dropping content.
    standalone = list(
        _standalone_activities(
            bundle,
            refs,
            ids,
            referenced,
            len(modules) + 1,
            shadow_map=shadow_map,
            new_quizzes_by_id=new_quizzes_by_id,
        )
    )
    if standalone:
        secid = ids.section_id(f"course:{refs.canvas_course_id}:other")
        plan.sections.append(
            SectionRef(
                sectionid=secid,
                number=len(modules) + 1,
                name="Other Content",
                summary="",
                visible=True,
            )
        )
        plan.section_sequence[secid] = []
        for ref in standalone:
            ref = ActivityRef(  # rebind sectionid + sectionnumber
                modname=ref.modname,
                cmid=ref.cmid,
                instanceid=ref.instanceid,
                contextid=ref.contextid,
                sectionid=secid,
                sectionnumber=len(modules) + 1,
                title=ref.title,
                visible=ref.visible,
                canvas_kind=ref.canvas_kind,
                canvas_id=ref.canvas_id,
            )
            plan.activities.append(ref)
            plan.section_sequence[secid].append(ref.cmid)

    plan.link_targets = _build_link_targets(plan, bundle, refs, ids, pages_by_id, shadow_map)
    return plan


def _build_link_targets(
    plan: BackupPlan,
    bundle: CourseBundle,
    refs: CourseRefs,
    ids: MoodleIdAllocator,
    pages_by_id: dict[str, PageRow],
    shadow_map: dict[str, tuple[str, str]],
) -> LinkTargets:
    """Derive the slug/id → (modname, cmid) maps used for cross-content link rewriting.

    Shadow-aware: assignment ids that Canvas auto-created for a classic
    quiz / graded discussion / new quiz are mapped to the underlying
    quiz/forum cmid, so a page body that links to ``/assignments/<shadow>``
    still resolves to the right activity.
    """
    pages: dict[str, tuple[str, int]] = {}
    assignments: dict[str, tuple[str, int]] = {}
    quizzes: dict[str, tuple[str, int]] = {}
    discussions: dict[str, tuple[str, int]] = {}
    modules: dict[str, tuple[str, int]] = {}

    # canvas_kind+canvas_id → cmid for every activity in the plan.
    cmid_by_kv: dict[tuple[str, str], int] = {}
    for act in plan.activities:
        if act.canvas_id is None:
            continue
        cmid_by_kv[(act.canvas_kind, str(act.canvas_id))] = act.cmid

    # Pages: key on both the wiki_pages.url slug and the canvas page id.
    # Canvas page bodies sometimes use either form.
    for canvas_id, raw in pages_by_id.items():
        cmid = cmid_by_kv.get(("page", canvas_id))
        if cmid is None:
            continue
        page = Page(raw)
        pages[canvas_id] = ("page", cmid)
        slug = page.url
        if slug:
            pages[slug] = ("page", cmid)

    # Quizzes (classic): mod_quiz cmid keyed on canvas quiz id.
    for raw in bundle.quizzes:
        canvas_id = str(raw["id"])
        cmid = cmid_by_kv.get(("quiz", canvas_id))
        if cmid is not None:
            quizzes[canvas_id] = ("quiz", cmid)

    # Discussions: mod_forum cmid keyed on canvas discussion id (announcements
    # included — Canvas sometimes links to them as /discussion_topics/<id>).
    for raw in bundle.discussions:
        d = Discussion(raw)
        cmid = cmid_by_kv.get(("discussion", d.id))
        if cmid is None and d.is_announcement:
            cmid = cmid_by_kv.get(("announcement", d.id))
        if cmid is not None:
            discussions[d.id] = ("forum", cmid)

    # Assignments: walk every Canvas assignment row so links work even if
    # the shadow's underlying quiz/forum is missing from the plan.
    for raw in bundle.assignments:
        canvas_id = str(raw["id"])
        shadow = shadow_map.get(canvas_id)
        if shadow is not None:
            kind, target_id = shadow
            if kind == "quiz":
                cmid = cmid_by_kv.get(("quiz", target_id))
                if cmid is not None:
                    assignments[canvas_id] = ("quiz", cmid)
                    continue
            elif kind == "discussion":
                cmid = cmid_by_kv.get(("discussion", target_id))
                if cmid is not None:
                    assignments[canvas_id] = ("forum", cmid)
                    continue
            elif kind == "new_quiz":
                cmid = cmid_by_kv.get(("new_quiz", target_id))
                if cmid is not None:
                    assignments[canvas_id] = ("quiz", cmid)
                    continue
        cmid = cmid_by_kv.get(("assignment", canvas_id))
        if cmid is not None:
            assignments[canvas_id] = ("assign", cmid)

    # Canvas modules → Moodle sections. Section ids are derived deterministically
    # from the canvas module id (mirrors ``build_plan``'s ``ids.section_id(mod.id)``
    # call); ``COURSESECTIONBYID`` remaps that to the destination course's new
    # section id at restore time.
    plan_section_ids = {s.sectionid for s in plan.sections}
    for raw_mod in bundle.modules:
        mod_id = Module(raw_mod).id
        sectionid = ids.section_id(mod_id)
        if sectionid in plan_section_ids:
            modules[mod_id] = ("section", sectionid)

    return LinkTargets(
        canvas_course_id=refs.canvas_course_id,
        moodle_course_id=refs.courseid,
        pages=pages,
        assignments=assignments,
        quizzes=quizzes,
        discussions=discussions,
        modules=modules,
    )


_CONTENT_TYPE_ALIASES = {
    # Canvas content_tags.content_type → planner-internal kind.
    # Canvas Data 2 returns CamelCase / ::-namespaced values; normalise here so
    # module_items match the per-kind dispatch below. Without these, pages,
    # quizzes, subheaders, and external tools linked from modules fall through
    # to the "Other Content" standalone bucket.
    "wikipage": "page",
    "page": "page",
    "assignment": "assignment",
    "quiz": "quiz",
    "quizzes::quiz": "quiz",
    "discussiontopic": "discussion",
    "discussion": "discussion",
    "contextmodulesubheader": "subheader",
    "subheader": "subheader",
    "externalurl": "externalurl",
    "attachment": "attachment",
    "file": "attachment",
    "contextexternaltool": "externaltool",
    "externaltool": "externaltool",
}


def _normalise_content_type(ct: str | None) -> str:
    key = (ct or "").lower().replace(" ", "")
    return _CONTENT_TYPE_ALIASES.get(key, key)


def _activity_for_item(
    item: ModuleItem,
    sectionnumber: int,
    sectionid: int,
    pages_by_id: dict[str, PageRow],
    assigns_by_id: dict[str, AssignmentRow],
    quizzes_by_id: dict[str, QuizRow],
    discussions_by_id: dict[str, dict],
    attachments_by_id: dict[str, dict],
    ids: MoodleIdAllocator,
    referenced: set[tuple[str, str]],
    *,
    shadow_map: dict[str, tuple[str, str]],
    new_quizzes_by_id: dict[str, NewQuizRow],
) -> ActivityRef | None:
    """Translate one Canvas module_item into an ActivityRef."""
    ct = _normalise_content_type(item.content_type)
    cid = item.content_id

    if ct == "page" and cid and cid in pages_by_id:
        page = Page(pages_by_id[cid])
        referenced.add(("page", page.id))
        return _ref(
            "page", "page", page.id, page.title, sectionid, sectionnumber, ids, page.published
        )
    if ct == "assignment" and cid:
        # NQ-shadow redirect: module item references the assignment id that
        # Canvas auto-creates for a New Quiz. Emit a mod_quiz instead so the
        # quiz body lands in the slot the user expects.
        shadow = shadow_map.get(cid)
        if shadow and shadow[0] == "new_quiz":
            nq_id = shadow[1]
            nq = new_quizzes_by_id.get(nq_id)
            title = (nq.get("title") if nq else None) or item.title
            referenced.add(("new_quiz", nq_id))
            return _ref("quiz", "new_quiz", nq_id, title, sectionid, sectionnumber, ids, True)
    if ct == "assignment" and cid and cid in assigns_by_id:
        a = Assignment(assigns_by_id[cid])
        referenced.add(("assignment", a.id))
        published = assigns_by_id[cid].get("workflow_state") in ("published", "available")
        return _ref("assign", "assignment", a.id, a.title, sectionid, sectionnumber, ids, published)
    if ct == "quiz" and cid and cid in quizzes_by_id:
        q = Quiz(quizzes_by_id[cid])
        published = bool(quizzes_by_id[cid].get("published"))
        referenced.add(("quiz", q.id))
        return _ref("quiz", "quiz", q.id, q.title, sectionid, sectionnumber, ids, published)
    if ct == "discussion" and cid and cid in discussions_by_id:
        d = Discussion(discussions_by_id[cid])
        if d.is_announcement:
            return None  # already emitted under section 0
        referenced.add(("discussion", d.id))
        return _ref("forum", "discussion", d.id, d.title, sectionid, sectionnumber, ids, True)
    if ct == "subheader":
        # Preserve module structure: render as mod_label with the title in <intro>.
        canvas_id = f"subheader:{item.id}"
        return _ref(
            "label", "subheader", canvas_id, item.title, sectionid, sectionnumber, ids, True
        )
    if ct == "externalurl":
        canvas_id = f"externalurl:{item.id}"
        return _ref(
            "url", "externalurl", canvas_id, item.title, sectionid, sectionnumber, ids, True
        )
    if ct == "attachment" and cid and cid in attachments_by_id:
        att = Attachment(attachments_by_id[cid])
        referenced.add(("attachment", att.id))
        return _ref(
            "resource",
            "attachment",
            att.id,
            item.title or att.display_name,
            sectionid,
            sectionnumber,
            ids,
            True,
        )
    if ct == "externaltool":
        # No mod_lti emission in v1; surface as mod_url so the link is preserved.
        canvas_id = f"externaltool:{item.id}"
        return _ref(
            "url", "externaltool", canvas_id, item.title, sectionid, sectionnumber, ids, True
        )
    # Unrecognised content_type or content_id missing from its bundle list.
    # Stays diagnostic — the item silently disappears from the section,
    # but its underlying content (if any) may surface via the standalone pass.
    log.warning(
        "module_item %s skipped: content_type=%r content_id=%r normalised=%r%s",
        item.id,
        item.content_type,
        item.content_id,
        ct,
        "" if cid is None else " (id not found in bundle)",
    )
    return None


def _ref(
    modname: ModName,
    canvas_kind: str,
    canvas_id: str,
    title: str,
    sectionid: int,
    sectionnumber: int,
    ids: MoodleIdAllocator,
    visible: bool,
) -> ActivityRef:
    cmid = ids.cmid(modname, f"{canvas_kind}:{canvas_id}")
    return ActivityRef(
        modname=modname,
        cmid=cmid,
        instanceid=ids.instance_id(modname, f"{canvas_kind}:{canvas_id}"),
        contextid=ids.context_id("module", cmid),
        sectionid=sectionid,
        sectionnumber=sectionnumber,
        title=title,
        visible=visible,
        canvas_kind=canvas_kind,
        canvas_id=canvas_id,
    )


def _standalone_activities(
    bundle: CourseBundle,
    refs: CourseRefs,
    ids: MoodleIdAllocator,
    referenced: set[tuple[str, str]],
    sectionnumber: int,
    *,
    shadow_map: dict[str, tuple[str, str]],
    new_quizzes_by_id: dict[str, NewQuizRow],
):
    placeholder_secid = 0  # filled in by caller before append

    # Course-copy duplicates: same title appears as both a module-linked page
    # and one or more orphans. Annotate the orphans with " [duplicate]" and
    # emit them hidden so they don't clutter the restored course but stay
    # available if the instructor wants them.
    module_linked_page_titles = {
        Page(raw).title for raw in bundle.pages if ("page", str(raw["id"])) in referenced
    }

    for raw in bundle.pages:
        p = Page(raw)
        if ("page", p.id) in referenced:
            continue
        title = p.title
        visible = p.published
        if title in module_linked_page_titles:
            title = f"{title} [duplicate]"
            visible = False
        yield _ref("page", "page", p.id, title, placeholder_secid, sectionnumber, ids, visible)
    for raw in bundle.assignments:
        a = Assignment(raw)
        if ("assignment", a.id) in referenced:
            continue
        # Skip Canvas's shadow assignments — every quiz, graded discussion, and
        # New Quiz auto-creates an assignment row for gradebook integration.
        # Shared detection (FK + submission_types fallback) lives in
        # emitters.shadow. NQ shadows surface as standalone quiz activities
        # below; the rest are dropped.
        if is_shadow_assignment(raw, shadow_map):
            continue
        published = raw.get("workflow_state") in ("published", "available")
        yield _ref(
            "assign", "assignment", a.id, a.title, placeholder_secid, sectionnumber, ids, published
        )
    for raw in bundle.quizzes:
        q = Quiz(raw)
        if ("quiz", q.id) in referenced:
            continue
        yield _ref(
            "quiz",
            "quiz",
            q.id,
            q.title,
            placeholder_secid,
            sectionnumber,
            ids,
            bool(raw.get("published")),
        )
    for raw in bundle.discussions:
        d = Discussion(raw)
        if d.is_announcement:
            continue  # always referenced via section 0
        if ("discussion", d.id) in referenced:
            continue
        yield _ref(
            "forum", "discussion", d.id, d.title, placeholder_secid, sectionnumber, ids, True
        )
    # New Quizzes that aren't already surfaced via a module_item-shadow
    # redirect land in "Other Content". This catches NQs whose backing
    # assignment isn't linked from any module and (defensively) NQs whose
    # backing assignment row is missing from the bundle entirely.
    for raw_nq in bundle.new_quizzes:
        nq_id_val = raw_nq.get("id")
        if nq_id_val is None:
            continue
        nq_id = str(nq_id_val)
        if ("new_quiz", nq_id) in referenced:
            continue
        title = str(raw_nq.get("title") or f"New Quiz {nq_id}")
        yield _ref("quiz", "new_quiz", nq_id, title, placeholder_secid, sectionnumber, ids, True)
