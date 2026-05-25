"""Stable, collision-free integer IDs."""

from __future__ import annotations

from canvas_export.emitters.moodle._ids import MoodleIdAllocator


def test_cmid_collision_free_across_modnames():
    ids = MoodleIdAllocator()
    canvas_id = "page:1001"
    page_cmid = ids.cmid("page", canvas_id)
    assign_cmid = ids.cmid("assign", canvas_id)
    forum_cmid = ids.cmid("forum", canvas_id)
    assert page_cmid != assign_cmid != forum_cmid != page_cmid


def test_ids_deterministic_across_runs():
    a = MoodleIdAllocator().cmid("page", "page:1001")
    b = MoodleIdAllocator().cmid("page", "page:1001")
    assert a == b


def test_ids_never_zero():
    ids = MoodleIdAllocator()
    for cid in range(20):
        assert ids.cmid("page", cid) != 0
        assert ids.instance_id("page", cid) != 0
        assert ids.context_id("course", cid) != 0
        assert ids.context_id("module", cid) != 0


def test_section_id_distinct_per_module():
    ids = MoodleIdAllocator()
    assert ids.section_id("4001") != ids.section_id("4002")
