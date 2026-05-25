"""BackupPlan walks the bundle and produces the expected activity layout."""

from __future__ import annotations

import dataclasses

from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import build_plan
from canvas_export.emitters.moodle._refs import CourseRefs


def test_plan_section0_contains_syllabus_and_announcements(fixture_bundle):
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(fixture_bundle, refs, ids)

    section0 = plan.sections[0]
    assert section0.number == 0
    section0_acts = [a for a in plan.activities if a.sectionid == section0.sectionid]
    kinds = sorted(a.canvas_kind for a in section0_acts)
    assert kinds == ["announcement", "syllabus"]


def test_plan_module_section_in_order(fixture_bundle):
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(fixture_bundle, refs, ids)

    week1 = next(s for s in plan.sections if s.name == "Week 1")
    seq = plan.section_sequence[week1.sectionid]
    acts_in_week1 = {a.cmid: a for a in plan.activities if a.sectionid == week1.sectionid}

    # Module items: Page, Assignment, Quiz, DiscussionTopic, SubHeader (label) — in order.
    seq_modnames = [acts_in_week1[c].modname for c in seq]
    assert seq_modnames == ["page", "assign", "quiz", "forum", "label"]


def test_plan_subheader_becomes_label(fixture_bundle):
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(fixture_bundle, refs, ids)
    labels = [a for a in plan.activities if a.modname == "label"]
    assert len(labels) == 1
    assert labels[0].title == "Optional readings below"


def test_plan_unreferenced_pages_go_to_other_content(fixture_bundle):
    """Page 1002 isn't in any module — must show up in 'Other Content'."""
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(fixture_bundle, refs, ids)

    other = next((s for s in plan.sections if s.name == "Other Content"), None)
    assert other is not None
    other_acts = [a for a in plan.activities if a.sectionid == other.sectionid]
    titles = {a.title for a in other_acts}
    assert "Week 1 Reading" in titles  # the unreferenced page


def test_orphan_page_with_module_linked_title_marked_duplicate_and_hidden(fixture_bundle):
    """Course-copy duplicates: orphan pages whose title also exists as a
    module-linked page get '[duplicate]' appended and emitted with visible=0."""
    # Page 1001 ("Welcome") is module-linked. Add an orphan page with the
    # same title — Other Content should show "Welcome [duplicate]" hidden.
    pages = [
        *fixture_bundle.pages,
        {
            "id": 9999,
            "title": "Welcome",
            "body": "<p>Stale copy from a previous course.</p>",
            "url": "welcome-2",
            "workflow_state": "active",
            "editing_roles": "teachers",
            "created_at": "2026-01-15T00:00:00Z",
            "updated_at": "2026-01-15T00:00:00Z",
            "published": True,
            "front_page": False,
        },
    ]
    bundle = dataclasses.replace(fixture_bundle, pages=pages)
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle, refs, ids)

    other = next(s for s in plan.sections if s.name == "Other Content")
    other_acts = [a for a in plan.activities if a.sectionid == other.sectionid]
    duplicates = [a for a in other_acts if a.title.endswith("[duplicate]")]
    assert len(duplicates) == 1
    assert duplicates[0].title == "Welcome [duplicate]"
    assert duplicates[0].visible is False

    # An orphan with a unique title (Week 1 Reading) is still emitted plainly.
    plain = [a for a in other_acts if a.title == "Week 1 Reading"]
    assert len(plain) == 1
    assert plain[0].visible is True


def test_cd2_announcement_routes_to_section0_via_type_field(fixture_bundle):
    """CD2 discussion_topics has no is_announcement column — it uses
    type='Announcement'. The plan must still route those into section 0
    instead of letting them fall through to Other Content."""
    discs = list(fixture_bundle.discussions)
    # Add a CD2-shape announcement: no is_announcement key, type='Announcement'.
    discs.append(
        {
            "id": 6003,
            "title": "Office hours moved",
            "message": "<p>see calendar</p>",
            "discussion_type": "threaded",
            "type": "Announcement",
            "posted_at": "2026-01-20T08:00:00Z",
            "workflow_state": "active",
        }
    )
    bundle = dataclasses.replace(fixture_bundle, discussions=discs)
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle, refs, ids)

    section0 = plan.sections[0]
    assert section0.number == 0
    section0_titles = {a.title for a in plan.activities if a.sectionid == section0.sectionid}
    assert "Office hours moved" in section0_titles
    # And it must NOT also appear in Other Content.
    other = next((s for s in plan.sections if s.name == "Other Content"), None)
    if other is not None:
        other_titles = {a.title for a in plan.activities if a.sectionid == other.sectionid}
        assert "Office hours moved" not in other_titles


def test_cd2_shadow_quiz_assignment_filtered_from_other_content(fixture_bundle):
    """Canvas Data 2 returns submission_types as a Postgres array literal
    string ('{online_quiz}'). The shadow-assignment filter must still match
    or every quiz duplicates as an orphan assignment in Other Content."""
    assigns = list(fixture_bundle.assignments)
    assigns.append(
        {
            "id": 5099,
            "title": "Pop Quiz",  # same title as the fixture quiz — it's the shadow
            "description": "",
            "points_possible": 4.0,
            "submission_types": "{online_quiz}",
            "grading_type": "points",
            "workflow_state": "published",
        }
    )
    bundle = dataclasses.replace(fixture_bundle, assignments=assigns)
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle, refs, ids)

    # The shadow assignment (id=5099) must NOT appear as a mod_assign activity.
    assign_canvas_ids = {a.canvas_id for a in plan.activities if a.modname == "assign"}
    assert "5099" not in assign_canvas_ids


def test_plan_announcement_not_double_emitted(fixture_bundle):
    """A discussion that's an announcement should only appear in section 0."""
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(fixture_bundle, refs, ids)
    announcement_acts = [a for a in plan.activities if a.canvas_kind == "announcement"]
    assert len(announcement_acts) == 1


def test_plan_cmids_unique(fixture_bundle):
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(fixture_bundle, refs, ids)
    cmids = [a.cmid for a in plan.activities]
    assert len(cmids) == len(set(cmids)), "cmids must be unique within a course"


def test_plan_normalises_canvas_data_content_types(fixture_bundle):
    """Canvas Data 2 returns content_type values like 'WikiPage',
    'Quizzes::Quiz', 'ContextModuleSubHeader' — module_items using those
    must still attach to their module section, not fall through to
    'Other Content'."""
    raw_items = [
        # Page linked from Week 1 module via Canvas's actual CD2 spelling.
        {
            **fixture_bundle.module_items[0],
            "id": 9001,
            "content_type": "WikiPage",
            "content_id": 1001,
        },
        # Quiz with the namespaced spelling.
        {
            **fixture_bundle.module_items[2],
            "id": 9002,
            "content_type": "Quizzes::Quiz",
            "content_id": 7001,
        },
        # Subheader with the full Canvas class name.
        {
            **fixture_bundle.module_items[4],
            "id": 9003,
            "content_type": "ContextModuleSubHeader",
            "content_id": None,
        },
    ]
    bundle = dataclasses.replace(fixture_bundle, module_items=raw_items)

    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle, refs, ids)

    week1 = next(s for s in plan.sections if s.name == "Week 1")
    week1_acts = [a for a in plan.activities if a.sectionid == week1.sectionid]
    kinds = sorted(a.canvas_kind for a in week1_acts)
    assert kinds == ["page", "quiz", "subheader"], (
        "module_items with CD2-shaped content_types must land in the module section"
    )
    # The specific linked page (id=1001) and quiz (id=7001) must NOT also
    # appear under Other Content — they were referenced via WikiPage/Quizzes::Quiz.
    other = next((s for s in plan.sections if s.name == "Other Content"), None)
    if other:
        other_canvas_ids = {
            (a.canvas_kind, a.canvas_id) for a in plan.activities if a.sectionid == other.sectionid
        }
        assert ("page", "1001") not in other_canvas_ids
        assert ("quiz", "7001") not in other_canvas_ids


def test_plan_skips_quiz_and_discussion_shadow_assignments(fixture_bundle):
    """Canvas auto-creates an assignment row for every quiz and graded
    discussion (gradebook integration). Those shadow rows must not show
    up as their own activities — the real quiz/forum is already emitted."""
    quiz_shadow = {
        "id": 80001,
        "title": "Quiz 11",
        "description": "",
        "points_possible": 10.0,
        "submission_types": "online_quiz",
        "workflow_state": "published",
    }
    disc_shadow = {
        "id": 80002,
        "title": "Graded Forum",
        "description": "",
        "points_possible": 5.0,
        "submission_types": "discussion_topic",
        "workflow_state": "published",
    }
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=list(fixture_bundle.assignments) + [quiz_shadow, disc_shadow],
    )
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle, refs, ids)

    titles = {a.title for a in plan.activities if a.modname == "assign"}
    assert "Quiz 11" not in titles
    assert "Graded Forum" not in titles


def test_plan_assignment_linked_from_two_modules_emitted_once(fixture_bundle):
    """Canvas allows the same assignment as a module_item in multiple modules.
    The plan must keep the first occurrence only — Moodle cmids belong to one section.
    """
    extra_module = {
        "id": 4002,
        "name": "Week 2",
        "position": 2,
        "unlock_at": None,
        "require_sequential_progress": False,
        "prerequisite_module_ids": "[]",
        "workflow_state": "active",
        "completion_requirements": "[]",
    }
    duplicate_item = {
        "id": 3099,
        "context_module_id": 4002,
        "content_type": "Assignment",
        "content_id": 5001,  # same assignment as module_item 3002 in Week 1
        "title": "First Essay",
        "position": 1,
        "indent": 0,
        "url": None,
        "new_tab": False,
        "workflow_state": "active",
        "completion_requirement": None,
    }
    bundle = dataclasses.replace(
        fixture_bundle,
        modules=list(fixture_bundle.modules) + [extra_module],
        module_items=list(fixture_bundle.module_items) + [duplicate_item],
    )

    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle, refs, ids)

    assigns = [a for a in plan.activities if a.canvas_kind == "assignment"]
    assert len(assigns) == 1, "duplicate module_item must not produce a second assign"
    week1 = next(s for s in plan.sections if s.name == "Week 1")
    week2 = next(s for s in plan.sections if s.name == "Week 2")
    assert assigns[0].sectionid == week1.sectionid
    assert assigns[0].cmid not in plan.section_sequence[week2.sectionid]


# --------------------------------------------------------------------------- #
# LinkTargets — cross-content cmid lookup populated at end of build_plan.     #
# --------------------------------------------------------------------------- #


def test_link_targets_maps_page_slug_and_id_to_page_cmid(fixture_bundle):
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(fixture_bundle, refs, ids)

    lt = plan.link_targets
    assert lt is not None
    assert lt.canvas_course_id == "101"

    # Page "welcome" (id=1001) — referenced by both wiki_pages.url slug and id.
    page_act = next(a for a in plan.activities if a.canvas_kind == "page" and a.canvas_id == "1001")
    assert lt.pages["welcome"] == ("page", page_act.cmid)
    assert lt.pages["1001"] == ("page", page_act.cmid)


def test_link_targets_maps_assignment_quiz_and_discussion_ids(fixture_bundle):
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(fixture_bundle, refs, ids)

    lt = plan.link_targets
    assert lt is not None

    assign_act = next(
        a for a in plan.activities if a.canvas_kind == "assignment" and a.canvas_id == "5001"
    )
    quiz_act = next(a for a in plan.activities if a.canvas_kind == "quiz" and a.canvas_id == "7001")
    disc_act = next(
        a for a in plan.activities if a.canvas_kind == "discussion" and a.canvas_id == "6001"
    )

    assert lt.assignments["5001"] == ("assign", assign_act.cmid)
    assert lt.quizzes["7001"] == ("quiz", quiz_act.cmid)
    assert lt.discussions["6001"] == ("forum", disc_act.cmid)


def test_link_targets_shadow_assignment_routes_to_quiz_cmid(fixture_bundle):
    """An assignment row that's the gradebook shadow for a quiz must resolve to the quiz cmid."""
    import dataclasses

    # Wire up the shadow: give the existing quiz an assignment_id, and add the
    # matching shadow-assignment row to bundle.assignments.
    quizzes = [dict(q) for q in fixture_bundle.quizzes]
    quizzes[0]["assignment_id"] = 8001
    shadow_row = {
        "id": 8001,
        "title": "Pop Quiz (shadow)",
        "description": "",
        "points_possible": 4.0,
        "submission_types": "external_tool",
        "grading_type": "points",
        "assignment_group_id": 9001,
        "position": 99,
        "workflow_state": "published",
        "created_at": "2026-01-15T00:00:00Z",
        "updated_at": "2026-01-15T00:00:00Z",
    }
    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=quizzes,
        assignments=list(fixture_bundle.assignments) + [shadow_row],
    )

    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle, refs, ids)

    lt = plan.link_targets
    assert lt is not None
    quiz_act = next(a for a in plan.activities if a.canvas_kind == "quiz" and a.canvas_id == "7001")

    # The shadow assignment id must redirect to the quiz cmid, not a mod_assign one.
    assert lt.assignments["8001"] == ("quiz", quiz_act.cmid)
