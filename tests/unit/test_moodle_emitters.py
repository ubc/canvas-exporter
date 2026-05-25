"""Per-emitter assertions on Moodle activity XML output.

Builds a full backup with the fixture bundle, then opens the tarball
and checks each activity's XML against expected mappings.
"""

from __future__ import annotations

import copy
import tarfile
from datetime import UTC

from lxml import etree

from canvas_export.emitters.moodle import build_moodle_backup
from canvas_export.package.moodle_writer import MoodleBackupWriter


def _build(tmp_path, bundle):
    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, bundle, filename="101.mbz")
    contents: dict[str, bytes] = {}
    with tarfile.open(target, "r:gz") as tf:
        for m in tf.getmembers():
            if m.isfile():
                contents[m.name] = tf.extractfile(m).read()
    return contents


def _find_xml(contents: dict[str, bytes], suffix: str):
    for name, body in contents.items():
        if name.endswith(suffix):
            return name, etree.fromstring(body)
    raise AssertionError(f"no entry ending in {suffix!r}")


def test_page_xml_carries_canvas_body_in_content(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    welcome_path = next(
        n
        for n, b in contents.items()
        if n.endswith("/page.xml") and b"Welcome" in b and b"Hi class" in b
    )
    root = etree.fromstring(contents[welcome_path])
    assert root.tag == "activity"
    assert root.get("modulename") == "page"
    page = root.find("page")
    assert page.findtext("name") == "Welcome"
    assert "Hi class" in page.findtext("content")
    assert page.findtext("intro") == ""  # intro stays empty per design


def test_assign_xml_maps_due_date_and_points(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/assign.xml")
    assign = root.find("assign")
    assert assign.findtext("name") == "First Essay"
    # m_assign.grade is bigint; values render as integer literals (no decimals).
    assert assign.findtext("grade") == "10"
    # 2026-02-15T23:59:00Z = 1771199940
    assert int(assign.findtext("duedate")) == 1771199940


def test_assign_max_attempts_and_reopen_method_track_canvas_setting(tmp_path, fixture_bundle):
    import dataclasses

    # Canvas allowed_attempts=-1 (unlimited) → manual reopen.
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[{**fixture_bundle.assignments[0], "allowed_attempts": -1}],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/assign.xml")
    assert root.find("assign").findtext("maxattempts") == "-1"
    assert root.find("assign").findtext("attemptreopenmethod") == "manual"

    # Canvas allowed_attempts=1 → no reopen.
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[{**fixture_bundle.assignments[0], "allowed_attempts": 1}],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/assign.xml")
    assert root.find("assign").findtext("maxattempts") == "1"
    assert root.find("assign").findtext("attemptreopenmethod") == "none"


def test_assign_allowed_extensions_maps_to_filetypeslist(tmp_path, fixture_bundle):
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[
            {
                **fixture_bundle.assignments[0],
                "allowed_extensions": ["pdf", ".docx", "PNG"],
            }
        ],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/assign.xml")
    cfgs = {
        (c.findtext("plugin"), c.findtext("subtype"), c.findtext("name")): c.findtext("value")
        for c in root.find("assign").findall("plugin_configs/plugin_config")
    }
    assert cfgs[("file", "assignsubmission", "filetypeslist")] == ".pdf,.docx,.png"


def test_assign_allowed_extensions_parses_rails_yaml_dump(tmp_path, fixture_bundle):
    """Canvas CD2 stores allowed_extensions as Rails-serialized YAML in some
    cases (e.g. `"---\\n- ipynb\\n"`). The naive comma-split fallback
    emitted `.---\\n- ipynb` as the filetypeslist, which Moodle's restore
    rejects as an invalid extension."""
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[
            {
                **fixture_bundle.assignments[0],
                "allowed_extensions": "---\n- ipynb\n- py\n",
            }
        ],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/assign.xml")
    cfgs = {
        (c.findtext("plugin"), c.findtext("subtype"), c.findtext("name")): c.findtext("value")
        for c in root.find("assign").findall("plugin_configs/plugin_config")
    }
    assert cfgs[("file", "assignsubmission", "filetypeslist")] == ".ipynb,.py"


def test_assign_grade_rounds_fractional_points_to_int(tmp_path, fixture_bundle):
    """m_assign.grade is bigint in Moodle's schema; floats like 30.0 or 7.5
    must render as integer literals or Postgres rejects the INSERT."""
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[{**fixture_bundle.assignments[0], "points_possible": 7.5}],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/assign.xml")
    grade = root.find("assign").findtext("grade")
    assert grade == "8", f"expected rounded int '8', got {grade!r}"
    assert "." not in grade


def test_pass_fail_assignment_emits_scale_and_negative_grade(tmp_path, fixture_bundle):
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[{**fixture_bundle.assignments[0], "grading_type": "pass_fail"}],
    )
    contents = _build(tmp_path, bundle)

    scales = etree.fromstring(contents["scales.xml"])
    scale_nodes = scales.findall("scale")
    assert len(scale_nodes) == 1
    assert scale_nodes[0].findtext("name") == "Incomplete, Complete"
    assert scale_nodes[0].findtext("scale") == "Incomplete,Complete"
    scale_id = int(scale_nodes[0].get("id"))

    _, root = _find_xml(contents, "/assign.xml")
    assert root.find("assign").findtext("grade") == str(-scale_id)

    # Mod-type grade_items live in the activity's grades.xml sidecar
    # (Moodle rejects itemtype=mod entries in the top-level gradebook.xml).
    _, grades_root = _find_xml(contents, "/grades.xml")
    mod_items = [i for i in grades_root.findall(".//grade_item") if i.findtext("itemtype") == "mod"]
    assert len(mod_items) == 1
    assert mod_items[0].findtext("gradetype") == "2"
    assert mod_items[0].findtext("scaleid") == str(scale_id)
    assert mod_items[0].findtext("itemmodule") == "assign"


def test_not_graded_assignment_emits_text_gradetype_and_zero_grade(tmp_path, fixture_bundle):
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[{**fixture_bundle.assignments[0], "grading_type": "not_graded"}],
    )
    contents = _build(tmp_path, bundle)

    _, root = _find_xml(contents, "/assign.xml")
    assert root.find("assign").findtext("grade") == "0"

    _, grades_root = _find_xml(contents, "/grades.xml")
    item = next(i for i in grades_root.findall(".//grade_item") if i.findtext("itemtype") == "mod")
    assert item.findtext("gradetype") == "3"
    assert item.findtext("scaleid") == "$@NULL@$"

    # No scale should have been emitted since no pass_fail assignment exists.
    scales = etree.fromstring(contents["scales.xml"])
    assert scales.findall("scale") == []


def test_points_only_course_emits_no_scales(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    scales = etree.fromstring(contents["scales.xml"])
    assert scales.findall("scale") == []


def test_pass_fail_scale_id_is_deterministic(tmp_path, fixture_bundle):
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[{**fixture_bundle.assignments[0], "grading_type": "pass_fail"}],
    )
    a = _build(tmp_path / "a", bundle)
    b = _build(tmp_path / "b", bundle)
    sid_a = etree.fromstring(a["scales.xml"]).find("scale").get("id")
    sid_b = etree.fromstring(b["scales.xml"]).find("scale").get("id")
    assert sid_a == sid_b


def test_multiple_pass_fail_assignments_share_one_scale(tmp_path, fixture_bundle):
    import dataclasses

    a1 = {**fixture_bundle.assignments[0], "grading_type": "pass_fail"}
    a2 = {
        **fixture_bundle.assignments[0],
        "id": 5002,
        "title": "Second",
        "grading_type": "pass_fail",
        "position": 2,
    }
    bundle = dataclasses.replace(fixture_bundle, assignments=[a1, a2])
    contents = _build(tmp_path, bundle)
    scales = etree.fromstring(contents["scales.xml"]).findall("scale")
    assert len(scales) == 1


def test_each_assign_grades_xml_carries_one_mod_grade_item(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    # Per-assignment grade_items live in each activity's grades.xml sidecar,
    # not in the top-level gradebook.xml (Moodle restore rejects mod-type
    # entries there with unexpected_grade_item_type).
    grades_paths = [
        n for n in contents if n.startswith("activities/assign_") and n.endswith("/grades.xml")
    ]
    assert len(grades_paths) == 1  # fixture has one mod_assign assignment (5001)
    root = etree.fromstring(contents[grades_paths[0]])
    assign_items = [
        i for i in root.findall(".//grade_item") if i.findtext("itemmodule") == "assign"
    ]
    assert len(assign_items) == 1
    assert assign_items[0].findtext("itemtype") == "mod"
    assert assign_items[0].findtext("gradetype") == "1"
    assert float(assign_items[0].findtext("grademax")) == 10.0


def test_top_level_gradebook_has_no_mod_grade_items(tmp_path, fixture_bundle):
    """Moodle's restore_gradebook_structure_step rejects itemtype=mod
    rows in the top-level gradebook.xml with unexpected_grade_item_type."""
    contents = _build(tmp_path, fixture_bundle)
    gb = etree.fromstring(contents["gradebook.xml"])
    mod_items = [i for i in gb.findall(".//grade_item") if i.findtext("itemtype") == "mod"]
    assert mod_items == []


def test_assign_inforef_references_grade_item(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    inforef_paths = [
        n for n in contents if n.startswith("activities/assign_") and n.endswith("/inforef.xml")
    ]
    assert len(inforef_paths) == 1
    root = etree.fromstring(contents[inforef_paths[0]])
    grade_item_ids = root.findall(".//grade_itemref/grade_item/id")
    assert len(grade_item_ids) == 1
    assert grade_item_ids[0].text  # non-empty


def test_assign_plugin_configs_reflect_submission_types(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/assign.xml")
    assign = root.find("assign")
    cfgs = {
        (c.findtext("plugin"), c.findtext("subtype"), c.findtext("name")): c.findtext("value")
        for c in assign.findall("plugin_configs/plugin_config")
    }
    # online_text_entry → onlinetext enabled
    assert cfgs[("onlinetext", "assignsubmission", "enabled")] == "1"
    # online_upload → file submission enabled
    assert cfgs[("file", "assignsubmission", "enabled")] == "1"
    # comments feedback always on
    assert cfgs[("comments", "assignfeedback", "enabled")] == "1"


def test_announcement_renders_as_news_forum_with_force_subscribe(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    forums = [(n, etree.fromstring(b)) for n, b in contents.items() if n.endswith("/forum.xml")]
    news = [r for _, r in forums if r.find("forum").findtext("type") == "news"]
    assert len(news) == 1
    assert news[0].find("forum").findtext("forcesubscribe") == "1"
    general = [r for _, r in forums if r.find("forum").findtext("type") == "general"]
    assert len(general) == 1
    assert general[0].find("forum").findtext("forcesubscribe") == "0"


def test_forum_lock_at_maps_to_cutoffdate(tmp_path, fixture_bundle):
    import dataclasses

    discs = list(fixture_bundle.discussions)
    discs[0] = {**discs[0], "lock_at": "2026-03-15T23:59:00Z"}
    bundle = dataclasses.replace(fixture_bundle, discussions=discs)
    contents = _build(tmp_path, bundle)
    forum_path = next(
        n for n, b in contents.items() if n.endswith("/forum.xml") and b"<type>general</type>" in b
    )
    forum = etree.fromstring(contents[forum_path]).find("forum")
    # 2026-03-15T23:59:00Z = 1773619140
    assert int(forum.findtext("cutoffdate")) == 1773619140


def test_forum_not_threaded_renders_as_blog_type(tmp_path, fixture_bundle):
    import dataclasses

    discs = list(fixture_bundle.discussions)
    discs[0] = {**discs[0], "discussion_type": "not_threaded"}
    bundle = dataclasses.replace(fixture_bundle, discussions=discs)
    contents = _build(tmp_path, bundle)
    forum_paths = [n for n in contents if n.endswith("/forum.xml")]
    types = {etree.fromstring(contents[p]).find("forum").findtext("type") for p in forum_paths}
    assert "blog" in types


def test_quiz_default_review_options_match_moodle_defaults(tmp_path, fixture_bundle):
    """Fixture has show_correct_answers=true and hide_results=null →
    Moodle's standard 'show feedback after attempt' bitmasks."""
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    quiz = root.find("quiz")
    assert quiz.findtext("reviewattempt") == "69888"  # DURING|IMMEDIATE|LATER_OPEN
    assert quiz.findtext("reviewrightanswer") == "4352"  # IMMEDIATE|LATER_OPEN
    assert quiz.findtext("reviewmarks") == "4352"


def test_quiz_hide_results_always_zeros_review_options(tmp_path, fixture_bundle):
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[{**fixture_bundle.quizzes[0], "hide_results": "always"}],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    quiz = root.find("quiz")
    for field in (
        "reviewattempt",
        "reviewcorrectness",
        "reviewmarks",
        "reviewspecificfeedback",
        "reviewgeneralfeedback",
        "reviewrightanswer",
        "reviewoverallfeedback",
    ):
        assert quiz.findtext(field) == "0", f"{field} must be 0 when hide_results=always"


def test_quiz_hide_results_until_after_last_attempt_uses_after_close_only(tmp_path, fixture_bundle):
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[{**fixture_bundle.quizzes[0], "hide_results": "until_after_last_attempt"}],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    quiz = root.find("quiz")
    # 16 = AFTER_CLOSE only.
    assert quiz.findtext("reviewattempt") == "16"
    assert quiz.findtext("reviewrightanswer") == "16"


def test_quiz_show_correct_answers_false_zeros_only_right_answer(tmp_path, fixture_bundle):
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[{**fixture_bundle.quizzes[0], "show_correct_answers": False}],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    quiz = root.find("quiz")
    assert quiz.findtext("reviewrightanswer") == "0"
    # Other review fields stay at the default.
    assert quiz.findtext("reviewmarks") == "4352"
    assert quiz.findtext("reviewattempt") == "69888"


def test_quiz_access_code_maps_to_password(tmp_path, fixture_bundle):
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[{**fixture_bundle.quizzes[0], "access_code": "letmein"}],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    assert root.find("quiz").findtext("password") == "letmein"


def test_quiz_ip_filter_maps_to_subnet(tmp_path, fixture_bundle):
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[
            {**fixture_bundle.quizzes[0], "ip_filter": "10.0.0.0/8\n192.168.1.0/24"},
        ],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    # Whitespace and newlines collapse to Moodle's comma-separated format.
    assert root.find("quiz").findtext("subnet") == "10.0.0.0/8,192.168.1.0/24"


def test_quiz_subnet_empty_when_ip_filter_missing(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    assert root.find("quiz").findtext("subnet") == ""


def test_quiz_due_at_used_as_timeclose_fallback(tmp_path, fixture_bundle):
    import dataclasses
    from datetime import datetime

    due = datetime(2025, 5, 1, 23, 59, tzinfo=UTC)
    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[
            {**fixture_bundle.quizzes[0], "lock_at": None, "due_at": due},
        ],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    timeclose = int(root.find("quiz").findtext("timeclose"))
    assert timeclose == int(due.timestamp())


def test_quiz_lock_at_preferred_over_due_at(tmp_path, fixture_bundle):
    import dataclasses
    from datetime import datetime

    lock = datetime(2025, 5, 10, 0, 0, tzinfo=UTC)
    due = datetime(2025, 5, 1, 23, 59, tzinfo=UTC)
    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[
            {**fixture_bundle.quizzes[0], "lock_at": lock, "due_at": due},
        ],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    assert int(root.find("quiz").findtext("timeclose")) == int(lock.timestamp())


def test_quiz_practice_and_survey_emit_zero_grade(tmp_path, fixture_bundle):
    import dataclasses

    for quiz_type in ("practice_quiz", "survey"):
        bundle = dataclasses.replace(
            fixture_bundle,
            quizzes=[{**fixture_bundle.quizzes[0], "quiz_type": quiz_type}],
        )
        contents = _build(tmp_path, bundle)
        _, root = _find_xml(contents, "/quiz.xml")
        grade = float(root.find("quiz").findtext("grade"))
        assert grade == 0.0, f"quiz_type={quiz_type} should be ungraded"


def test_quiz_question_instances_listed_in_order_and_use_qbe(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    quiz = root.find("quiz")

    instances = quiz.findall("question_instances/question_instance")
    assert len(instances) == 4  # MC, T/F, Multi-Answer, Essay
    # Slot numbers run 1..N in order.
    assert [int(inst.findtext("slot")) for inst in instances] == [1, 2, 3, 4]
    # Every instance carries a questionbankentryid (Moodle 4.x format).
    for inst in instances:
        ref = inst.find("question_reference")
        assert ref is not None
        assert ref.findtext("questionbankentryid") not in (None, "", "0")


def test_quiz_free_nav_keeps_all_slots_on_page_one(tmp_path, fixture_bundle):
    """Default fixture: one_question_at_a_time=False, cant_go_back=False."""
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    quiz = root.find("quiz")
    assert quiz.findtext("questionsperpage") == "0"
    assert quiz.findtext("navmethod") == "free"
    instances = quiz.findall("question_instances/question_instance")
    assert len(instances) >= 2  # need ≥2 slots to make the test meaningful
    for inst in instances:
        assert inst.findtext("page") == "1"


def test_quiz_one_question_at_a_time_paginates_slots_and_locks_navigation(tmp_path, fixture_bundle):
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[
            {
                **fixture_bundle.quizzes[0],
                "one_question_at_a_time": True,
                "cant_go_back": True,
            }
        ],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    quiz = root.find("quiz")
    assert quiz.findtext("questionsperpage") == "1"
    assert quiz.findtext("navmethod") == "sequential"
    instances = quiz.findall("question_instances/question_instance")
    pages = [int(inst.findtext("page")) for inst in instances]
    slots = [int(inst.findtext("slot")) for inst in instances]
    # Each slot gets its own page in slot order — what actually paginates
    # the quiz at runtime; <questionsperpage> alone won't.
    assert pages == slots == list(range(1, len(instances) + 1))


def test_questions_xml_emits_one_category_per_quiz_with_questions_inside(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    root = etree.fromstring(contents["questions.xml"])
    categories = root.findall("question_category")
    # One synthetic "top" pseudo-category + one per fixture quiz.
    assert len(categories) == 2
    top = next(c for c in categories if c.findtext("name") == "top")
    assert top.findtext("parent") == "0"
    assert top.findall(".//question_bank_entry") == []
    cat = next(c for c in categories if c.findtext("name") == "Default for Pop Quiz")
    assert cat.findtext("parent") == top.get("id")
    assert cat.findtext("contextlevel") == "50"
    # Exactly one top-level (parent=0) per context — Moodle restore enforces this.
    top_levels = [c for c in categories if c.findtext("parent") == "0"]
    assert len(top_levels) == 1
    qbe = cat.findall(".//question_bank_entry")
    assert len(qbe) == 4
    qtypes = {q.findtext(".//qtype") for q in qbe}
    assert qtypes == {
        "multichoice",
        "truefalse",
        "essay",
    }  # mc + multiple_answers both → multichoice


def test_multichoice_single_for_single_correct_normalised_for_multi(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    root = etree.fromstring(contents["questions.xml"])
    multichoice_qs = [
        q for q in root.findall(".//question") if q.findtext("qtype") == "multichoice"
    ]
    assert len(multichoice_qs) == 2
    # one is single (mc with 1 correct), one is not (multi-answer with 3 correct)
    singles = [q for q in multichoice_qs if q.find(".//multichoice").findtext("single") == "1"]
    multis = [q for q in multichoice_qs if q.find(".//multichoice").findtext("single") == "0"]
    assert len(singles) == 1
    assert len(multis) == 1

    # Multi-answer fractions: 3 correct answers should have fraction = 1/3 each
    multi = multis[0]
    fractions = [float(a.findtext("fraction")) for a in multi.findall(".//answers/answer")]
    correct_fractions = [f for f in fractions if f > 0]
    wrong_fractions = [f for f in fractions if f <= 0]
    assert len(correct_fractions) == 3
    assert all(abs(f - 1 / 3) < 1e-6 for f in correct_fractions)
    # Single wrong answer in the fixture multi-answer question → fraction = -1.
    assert len(wrong_fractions) == 1
    assert abs(wrong_fractions[0] - (-1.0)) < 1e-6
    # And "select every option" must net <= 0 so the brute-force strategy fails.
    assert sum(fractions) <= 1e-6


def test_multi_select_select_all_strategy_fails(tmp_path, fixture_bundle):
    """Canvas distributes -100/M penalty across wrong options; we mirror that
    so a student who checks every box doesn't get full credit."""
    import json as _json

    bundle = copy.deepcopy(fixture_bundle)
    bundle.quiz_questions = [
        {
            "id": 8101,
            "quiz_id": 7001,
            "quiz_group_id": None,
            "position": 1,
            "question_data": _json.dumps(
                {
                    "question_type": "multiple_answers_question",
                    "question_text": "<p>Pick the primes.</p>",
                    "points_possible": 1.0,
                    "answers": [
                        {"id": 1, "text": "2", "weight": 100},
                        {"id": 2, "text": "3", "weight": 100},
                        {"id": 3, "text": "4", "weight": 0},
                        {"id": 4, "text": "6", "weight": 0},
                    ],
                }
            ),
        }
    ]
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    q = next(q for q in root.findall(".//question") if q.findtext("qtype") == "multichoice")
    fractions = [float(a.findtext("fraction")) for a in q.findall(".//answers/answer")]
    # 2 correct at 0.5 each, 2 wrong at -0.5 each → sum 0.0.
    assert sum(fractions) == 0.0


def test_multichoice_single_preserves_partial_credit_weights(tmp_path, fixture_bundle):
    """Canvas can score a radio MC with partial-credit weights (100/50/0).
    We normalise so the top option earns 1.0 and the middle earns 0.5."""
    import json as _json

    bundle = copy.deepcopy(fixture_bundle)
    bundle.quiz_questions = [
        {
            "id": 8102,
            "quiz_id": 7001,
            "quiz_group_id": None,
            "position": 1,
            "question_data": _json.dumps(
                {
                    "question_type": "multiple_choice_question",
                    "question_text": "<p>Best answer wins, second best gets half.</p>",
                    "points_possible": 1.0,
                    "answers": [
                        {"id": 11, "text": "Best", "weight": 100},
                        {"id": 12, "text": "Second", "weight": 50},
                        {"id": 13, "text": "Wrong", "weight": 0},
                    ],
                }
            ),
        }
    ]
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    q = next(q for q in root.findall(".//question") if q.findtext("qtype") == "multichoice")
    fractions_by_text = {
        a.findtext("answertext"): float(a.findtext("fraction"))
        for a in q.findall(".//answers/answer")
    }
    assert abs(fractions_by_text["Best"] - 1.0) < 1e-6
    assert abs(fractions_by_text["Second"] - 0.5) < 1e-6
    assert fractions_by_text["Wrong"] == 0.0


def test_matching_question_emits_distractors(tmp_path, fixture_bundle):
    """Canvas matching_answer_incorrect_matches must surface as Moodle match
    subquestions with empty <questiontext> so the dropdown gets the extra
    options the author added to make matching non-trivial."""
    import json as _json

    bundle = copy.deepcopy(fixture_bundle)
    bundle.quiz_questions = [
        {
            "id": 8103,
            "quiz_id": 7001,
            "quiz_group_id": None,
            "position": 1,
            "question_data": _json.dumps(
                {
                    "question_type": "matching_question",
                    "question_text": "<p>Match capitals.</p>",
                    "points_possible": 1.0,
                    "answers": [
                        {"id": 1, "text": "France", "right": "Paris", "weight": 100},
                        {"id": 2, "text": "Spain", "right": "Madrid", "weight": 100},
                    ],
                    "matching_answer_incorrect_matches": "Lyon\nBarcelona\nLondon",
                }
            ),
        }
    ]
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    q = next(q for q in root.findall(".//question") if q.findtext("qtype") == "match")
    subs = q.findall(".//matches/match")
    # 2 pairs + 3 distractors → 5 subquestions.
    assert len(subs) == 5
    distractors = [s for s in subs if not (s.findtext("questiontext") or "").strip()]
    distractor_texts = {s.findtext("answertext") for s in distractors}
    assert distractor_texts == {"Lyon", "Barcelona", "London"}


def test_url_activity_only_for_external_url_module_items(tmp_path, fixture_bundle):
    """Fixture has no ExternalUrl items; expect zero url.xml."""
    contents = _build(tmp_path, fixture_bundle)
    urls = [n for n in contents if n.endswith("/url.xml")]
    assert urls == []


def test_label_activity_for_subheader(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    labels = [n for n in contents if n.endswith("/label.xml")]
    assert len(labels) == 1
    root = etree.fromstring(contents[labels[0]])
    assert "Optional readings below" in root.find("label").findtext("name")


def test_grading_xml_present_for_every_assign_with_rubric(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    grading_paths = [n for n in contents if n.endswith("/grading.xml")]
    # One assign + one quiz both get grading.xml (quiz's empty since no rubric).
    assert len(grading_paths) == 2
    assign_path = next(p for p in grading_paths if p.startswith("activities/assign_"))
    root = etree.fromstring(contents[assign_path])
    # Rubric IS associated with assignment 5001 in the fixture.
    assert root.findtext(".//activemethod") == "rubric"
    crit = root.findall(".//plugin_gradingform_rubric_definition/criteria/criterion")
    assert len(crit) == 2
    descriptions = {c.findtext("description") for c in crit}
    # Criterion 0 has a long_description in the fixture; criterion 1 doesn't.
    # Short and long are concatenated so both surface in Moodle's UI.
    assert descriptions == {
        "Clarity\nHow clearly the argument is expressed.",
        "Evidence",
    }


def test_grading_rubric_preserves_canvas_long_descriptions(tmp_path, fixture_bundle):
    """Canvas rubric criteria and ratings carry a short ``description``
    (e.g. ``"Good"``) and a separate ``long_description`` with the prose
    (e.g. ``"There are no errors when the program is run"``). Moodle's
    rubric XML has only one text field per criterion / level, so both must
    be concatenated — losing the long_description is a real-world bug
    (the grader sees only the short label after restore)."""
    import copy
    import json as _json

    bundle = copy.deepcopy(fixture_bundle)
    crits = _json.loads(bundle.rubrics[0]["data"])
    crits[0]["ratings"][0]["long_description"] = "The code is very easily readable"
    bundle.rubrics = [{**bundle.rubrics[0], "data": _json.dumps(crits)}]

    contents = _build(tmp_path, bundle)
    assign_grading = next(
        n for n in contents if n.endswith("/grading.xml") and n.startswith("activities/assign_")
    )
    root = etree.fromstring(contents[assign_grading])
    # Criterion 0's first level: short "Excellent" + long appended.
    first_level = root.find(
        ".//plugin_gradingform_rubric_definition/criteria/criterion/levels/level/definition"
    )
    assert first_level is not None
    assert first_level.text == "Excellent\nThe code is very easily readable"


def test_grading_xml_options_is_json_not_php_serialized(tmp_path, fixture_bundle):
    """Moodle's gradingform_rubric_controller::get_options() calls
    json_decode() on m_grading_definitions.options. PHP-serialised data
    decodes to null and breaks every code path that reads the rubric
    (course delete, gradebook, attempts)."""
    import json as _json

    contents = _build(tmp_path, fixture_bundle)
    assign_grading = next(
        n for n in contents if n.endswith("/grading.xml") and n.startswith("activities/assign_")
    )
    root = etree.fromstring(contents[assign_grading])
    options_text = root.findtext(".//options")
    assert options_text, "options must be populated when a rubric is attached"
    # Must round-trip via json_decode — Moodle's parser path.
    parsed = _json.loads(options_text)
    assert isinstance(parsed, dict)
    # Required keys Moodle's get_options() merges into defaults.
    for key in ("alwaysshowdefinition", "lockzeropoints", "sortlevelsasc"):
        assert key in parsed
    # PHP serialize signature must NOT appear.
    assert not options_text.lstrip().startswith("a:"), (
        "options is PHP-serialised; Moodle expects JSON"
    )


def test_grading_use_for_grading_false_marks_definition_draft(tmp_path, fixture_bundle):
    """G5: when rubric_associations.use_for_grading=False, keep the rubric
    definition in the backup but mark it draft (status=10) and clear the
    active method so the grader isn't forced into rubric scoring."""
    import dataclasses

    assoc = {**fixture_bundle.rubric_associations[0], "use_for_grading": False}
    bundle = dataclasses.replace(fixture_bundle, rubric_associations=[assoc])
    contents = _build(tmp_path, bundle)
    assign_path = next(
        n for n in contents if n.endswith("/grading.xml") and n.startswith("activities/assign_")
    )
    root = etree.fromstring(contents[assign_path])
    # No active method.
    assert root.findtext(".//activemethod") == "$@NULL@$"
    # Definition still present but draft.
    defs = root.findall("./area/definitions/definition")
    assert len(defs) == 1
    assert defs[0].findtext("status") == "10"


def test_grading_hide_points_zeroes_showscorestudent(tmp_path, fixture_bundle):
    """G7: rubric_associations.hide_points=True → options.showscorestudent=0."""
    import dataclasses
    import json as _json

    assoc = {**fixture_bundle.rubric_associations[0], "hide_points": True}
    bundle = dataclasses.replace(fixture_bundle, rubric_associations=[assoc])
    contents = _build(tmp_path, bundle)
    assign_path = next(
        n for n in contents if n.endswith("/grading.xml") and n.startswith("activities/assign_")
    )
    root = etree.fromstring(contents[assign_path])
    options = _json.loads(root.findtext(".//options"))
    assert options["showscorestudent"] == 0


def test_grading_free_form_criterion_comments_uses_guide(tmp_path, fixture_bundle):
    """G6: rubrics.free_form_criterion_comments=True → gradingform_guide."""
    import dataclasses

    rubric = {**fixture_bundle.rubrics[0], "free_form_criterion_comments": True}
    bundle = dataclasses.replace(fixture_bundle, rubrics=[rubric])
    contents = _build(tmp_path, bundle)
    assign_path = next(
        n for n in contents if n.endswith("/grading.xml") and n.startswith("activities/assign_")
    )
    root = etree.fromstring(contents[assign_path])
    assert root.findtext(".//activemethod") == "guide"
    assert root.find(".//plugin_gradingform_guide_definition") is not None
    # Guide definition uses Moodle's run-together names: guidecriteria/guidecriterion.
    criteria = root.findall(".//plugin_gradingform_guide_definition/guidecriteria/guidecriterion")
    assert len(criteria) == 2


def test_grading_guide_options_match_guide_plugin_keys(tmp_path, fixture_bundle):
    """G6a: when method=guide, <options> must use guide-plugin option keys only.

    Regression for a bug where the guide definition reused the rubric
    options JSON. Moodle's guide plugin then called get_string() on keys
    like 'enableremarks' / 'lockzeropoints' / 'sortlevelsasc' /
    'showremarksstudent' / 'showdescriptionteacher' /
    'showdescriptionstudent' / 'showscoreteacher' / 'showscorestudent'
    that only exist in the rubric plugin → 8 debugging() notices per page.

    Source: grade/grading/form/guide/lib.php::get_default_options() (v4.5.11)
    returns exactly: alwaysshowdefinition=1, showmarkspercriterionstudents=1.
    """
    import dataclasses
    import json as _json

    rubric = {**fixture_bundle.rubrics[0], "free_form_criterion_comments": True}
    bundle = dataclasses.replace(fixture_bundle, rubrics=[rubric])
    contents = _build(tmp_path, bundle)
    assign_path = next(
        n for n in contents if n.endswith("/grading.xml") and n.startswith("activities/assign_")
    )
    root = etree.fromstring(contents[assign_path])
    assert root.findtext(".//activemethod") == "guide"
    options = _json.loads(root.findtext(".//options"))
    # Allow keys: only these two are valid for the guide plugin.
    assert set(options.keys()) <= {"alwaysshowdefinition", "showmarkspercriterionstudents"}
    # Forbid rubric-only keys — these are the ones that triggered the
    # PHP notices in production.
    rubric_only = {
        "enableremarks",
        "lockzeropoints",
        "sortlevelsasc",
        "showremarksstudent",
        "showdescriptionteacher",
        "showdescriptionstudent",
        "showscoreteacher",
        "showscorestudent",
    }
    assert not (rubric_only & options.keys())


def test_grading_guide_hide_points_flips_per_criterion_marks(tmp_path, fixture_bundle):
    """When association.hide_points=True on a guide-method rubric, the guide
    option ``showmarkspercriterionstudents`` flips to 0 — the closest Moodle
    equivalent of "don't show points to students" on a marking guide.
    """
    import dataclasses
    import json as _json

    rubric = {**fixture_bundle.rubrics[0], "free_form_criterion_comments": True}
    assoc = {**fixture_bundle.rubric_associations[0], "hide_points": True}
    bundle = dataclasses.replace(fixture_bundle, rubrics=[rubric], rubric_associations=[assoc])
    contents = _build(tmp_path, bundle)
    assign_path = next(
        n for n in contents if n.endswith("/grading.xml") and n.startswith("activities/assign_")
    )
    root = etree.fromstring(contents[assign_path])
    options = _json.loads(root.findtext(".//options"))
    assert options.get("showmarkspercriterionstudents") == 0


def test_grading_criterion_use_range_falls_back_to_guide(tmp_path, fixture_bundle):
    """G9: any criterion with criterion_use_range=True forces guide method."""
    import dataclasses
    import json as _json

    raw_data = _json.loads(fixture_bundle.rubrics[0]["data"])
    raw_data[0]["criterion_use_range"] = True
    rubric = {**fixture_bundle.rubrics[0], "data": _json.dumps(raw_data)}
    bundle = dataclasses.replace(fixture_bundle, rubrics=[rubric])
    contents = _build(tmp_path, bundle)
    assign_path = next(
        n for n in contents if n.endswith("/grading.xml") and n.startswith("activities/assign_")
    )
    root = etree.fromstring(contents[assign_path])
    assert root.findtext(".//activemethod") == "guide"


def test_grading_quiz_rubric_via_shadow_assignment_re_keys_to_quiz(tmp_path, fixture_bundle):
    """G8: Canvas attaches a quiz rubric to the quiz's shadow assignment.
    The shadow is suppressed by the planner; we re-key the rubric to the
    quiz so the surviving quiz's grading.xml carries the rubric."""
    import dataclasses

    # Shadow assignment for the fixture quiz (id=7001). Quiz scheme:
    # submission_types=online_quiz with assignment_id linkage.
    shadow = {
        "id": 99500,
        "title": "Pop Quiz shadow",
        "points_possible": 4.0,
        "grading_type": "points",
        "submission_types": "online_quiz",
        "assignment_group_id": 9001,
        "workflow_state": "published",
    }
    quiz = {**fixture_bundle.quizzes[0], "assignment_id": 99500}
    # Attach the rubric to the shadow assignment.
    assoc = {
        **fixture_bundle.rubric_associations[0],
        "association_id": 99500,
        "association_type": "Assignment",
    }
    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[*fixture_bundle.assignments, shadow],
        quizzes=[quiz],
        rubric_associations=[assoc],
    )
    contents = _build(tmp_path, bundle)
    # The surviving quiz directory carries the rubric in its grading.xml.
    quiz_grading = next(
        n for n in contents if n.endswith("/grading.xml") and n.startswith("activities/quiz_")
    )
    root = etree.fromstring(contents[quiz_grading])
    assert root.findtext(".//activemethod") == "rubric"
    assert len(root.findall(".//plugin_gradingform_rubric_definition/criteria/criterion")) == 2


def test_section_zero_name_is_empty_not_null_sentinel(tmp_path, fixture_bundle):
    # Section 0 carries name="" in the plan. Earlier we piped that through
    # `xnone` and got the literal string "$@NULL@$" rendered as the section
    # title in Moodle's restore preview (the sentinel is only honored for
    # NULL-typed fields, not <name>). Empty string is the right default —
    # Moodle then auto-renders the section as "General".
    contents = _build(tmp_path, fixture_bundle)
    sec_paths = [n for n in contents if n.endswith("/section.xml")]
    section0 = next(
        etree.fromstring(contents[p])
        for p in sec_paths
        if etree.fromstring(contents[p]).findtext("number") == "0"
    )
    # Section 0 ("General") has no Canvas-side name. ``course_sections.name``
    # is nullable; emit the backup-XML null sentinel so restore stores NULL
    # in the DB and the format-specific default ("General" / "Topic 0")
    # applies at display time.
    assert section0.findtext("name") == "$@NULL@$"

    backup = etree.fromstring(contents["moodle_backup.xml"])
    section0_id = section0.get("id")
    title = next(
        s.findtext("title")
        for s in backup.findall(".//contents/sections/section")
        if s.findtext("sectionid") == section0_id
    )
    # An empty <title> trips Moodle's "Section title missing" warning
    # (restore_section_task.class.php:215). Fallback to the section number
    # routes through Moodle's is_number() branch → "Include section N" label.
    assert title == "0"


def test_section_sequence_lists_cmids(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    sec_paths = [n for n in contents if n.endswith("/section.xml")]
    week1 = None
    for p in sec_paths:
        r = etree.fromstring(contents[p])
        if r.findtext("name") == "Week 1":
            week1 = r
            break
    assert week1 is not None
    seq = week1.findtext("sequence")
    cmids = seq.split(",")
    assert len(cmids) == 5  # page + assign + quiz + forum + label


def test_course_xml_summary_carries_syllabus(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    root = etree.fromstring(contents["course/course.xml"])
    assert "Read the materials" in root.findtext("summary")


def _quiz_with_question(
    fixture_bundle,
    *,
    question_type,
    question_text="prompt",
    answers=None,
    points_possible=2.0,
):
    """Replace fixture_bundle.quiz_questions with a single question of the given type."""
    import dataclasses
    import json

    qd = json.dumps(
        {
            "question_type": question_type,
            "question_text": question_text,
            "points_possible": points_possible,
            "answers": answers or [],
        }
    )
    return dataclasses.replace(
        fixture_bundle,
        quiz_questions=[
            {
                "id": 9999,
                "quiz_id": 7001,
                "quiz_group_id": None,
                "position": 1,
                "question_data": qd,
            }
        ],
    )


def test_file_upload_question_emits_essay_with_required_attachment(tmp_path, fixture_bundle):
    bundle = _quiz_with_question(
        fixture_bundle,
        question_type="file_upload_question",
        question_text="<p>Upload your lab report PDF.</p>",
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    qs = [q for q in root.findall(".//question") if q.findtext("qtype") == "essay"]
    assert len(qs) == 1
    essay = qs[0].find(".//essay")
    # Inline editor suppressed; attachment required.
    assert essay.findtext("responseformat") == "noinline"
    assert essay.findtext("responserequired") == "0"
    # Canvas file_upload_question allows multiple files; -1 = unlimited.
    assert essay.findtext("attachments") == "-1"
    assert essay.findtext("attachmentsrequired") == "1"


def test_essay_question_still_emits_plain_essay(tmp_path, fixture_bundle):
    # Regression: the fixture's essay_question (id 8004) must still produce
    # an editor-backed essay without forced attachments.
    contents = _build(tmp_path, fixture_bundle)
    root = etree.fromstring(contents["questions.xml"])
    essays = [q for q in root.findall(".//question") if q.findtext("qtype") == "essay"]
    assert len(essays) == 1
    essay = essays[0].find(".//essay")
    assert essay.findtext("responseformat") == "editor"
    assert essay.findtext("responserequired") == "1"
    assert essay.findtext("attachments") == "0"
    assert essay.findtext("attachmentsrequired") == "0"


def test_fill_in_multiple_blanks_emits_multianswer_with_shortanswer_children(
    tmp_path, fixture_bundle
):
    bundle = _quiz_with_question(
        fixture_bundle,
        question_type="fill_in_multiple_blanks_question",
        question_text="<p>Capital of [country1] is [city1].</p>",
        answers=[
            {"id": 1, "text": "France", "weight": 100, "blank_id": "country1"},
            {"id": 2, "text": "Paris", "weight": 100, "blank_id": "city1"},
        ],
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    parents = [q for q in root.findall(".//question") if q.findtext("qtype") == "multianswer"]
    assert len(parents) == 1
    parent = parents[0]
    # Parent's questiontext carries {#N} position placeholders — Moodle's
    # initialise_question_instance splits on these. Raw cloze syntax here
    # would render verbatim instead of as input widgets.
    qt = parent.findtext("questiontext")
    assert qt == "<p>Capital of {#1} is {#2}.</p>"
    # Two child shortanswer questions emitted alongside the parent, with
    # <parent> referencing the multianswer qid. The actual cloze syntax
    # lives on each child.
    parent_qid = parent.get("id")
    children = [q for q in root.findall(".//question") if q.findtext("parent") == parent_qid]
    assert len(children) == 2
    assert all(c.findtext("qtype") == "shortanswer" for c in children)
    assert all("SHORTANSWER" in c.findtext("questiontext") for c in children)


def test_multiple_dropdowns_emits_multianswer_with_multichoice_children(tmp_path, fixture_bundle):
    bundle = _quiz_with_question(
        fixture_bundle,
        question_type="multiple_dropdowns_question",
        question_text="<p>Sky is [colour].</p>",
        answers=[
            {"id": 1, "text": "Blue", "weight": 100, "blank_id": "colour"},
            {"id": 2, "text": "Green", "weight": 0, "blank_id": "colour"},
        ],
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    parents = [q for q in root.findall(".//question") if q.findtext("qtype") == "multianswer"]
    assert len(parents) == 1
    qt = parents[0].findtext("questiontext")
    assert qt == "<p>Sky is {#1}.</p>"
    parent_qid = parents[0].get("id")
    children = [q for q in root.findall(".//question") if q.findtext("parent") == parent_qid]
    assert len(children) == 1
    assert children[0].findtext("qtype") == "multichoice"
    # Cloze fragment (with correct answer marker and distractor) lives on
    # the child, not the parent.
    child_qt = children[0].findtext("questiontext")
    assert "MULTICHOICE" in child_qt
    assert "=Blue" in child_qt
    assert "Green" in child_qt


def test_cloze_children_get_own_bank_entry(tmp_path, fixture_bundle):
    # Regression: Moodle's restore expects 1:1 between <question_bank_entry>
    # and <question>. Nesting cloze children inside the parent's bank_entry
    # makes qbank_helper::get_question_structure() fan out (multiple
    # question_versions rows per bank_entry) → "Duplicate value 'N' in
    # column 'slot'" debug warning + broken quiz preview / attempts.
    bundle = _quiz_with_question(
        fixture_bundle,
        question_type="fill_in_multiple_blanks_question",
        question_text="<p>The [a] and [b].</p>",
        answers=[
            {"id": 1, "text": "x", "weight": 100, "blank_id": "a"},
            {"id": 2, "text": "y", "weight": 100, "blank_id": "b"},
        ],
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    # Each <question> sits inside its own <question_bank_entry>, AND
    # each bank_entry contains exactly one question-row. Use the exact
    # path so the multianswer's <multianswer><question> self-reference
    # (which is not a question row) doesn't get counted.
    bank_entries = root.findall(".//question_bank_entry")
    questions_in_entries = [
        bank_entry.findall("./question_version/question_versions/questions/question")
        for bank_entry in bank_entries
    ]
    assert all(len(q_list) == 1 for q_list in questions_in_entries), (
        "expected exactly one <question> per <question_bank_entry>, got "
        f"{[len(q) for q in questions_in_entries]}"
    )
    # The cloze parent and its children all show up as siblings, each with
    # their own bank_entry + question_versions row.
    parents = [q for q in root.findall(".//question") if q.findtext("qtype") == "multianswer"]
    children = [
        q for q in root.findall(".//question") if q.findtext("parent") == parents[0].get("id")
    ]
    assert len(parents) == 1
    assert len(children) == 2
    # And each bank_entry / question_versions has a unique id.
    bank_entry_ids = [e.get("id") for e in bank_entries]
    assert len(set(bank_entry_ids)) == len(bank_entry_ids)


def test_multianswer_cloze_weights_are_integer_only(tmp_path, fixture_bundle):
    # Regression for the multi-dropdown screenshot bug: Moodle's CLOZE parser
    # regex is \{([0-9]*):(TYPE):... — decimal or negative weights break
    # parsing and render the question text as raw cloze syntax to students.
    # A 0.5-point question with 3 blanks used to produce {0.2:...} × 2 plus
    # {0.1:...}; we now emit {1:...} per blank and rely on the quiz slot's
    # <maxmark> to scale the earned score. Weights live on the children
    # (parent's questiontext holds only {#N} placeholders).
    import re

    bundle = _quiz_with_question(
        fixture_bundle,
        question_type="multiple_dropdowns_question",
        question_text="<p>Pick [a], [b], and [c].</p>",
        points_possible=0.5,
        answers=[
            {"id": 1, "text": "alpha", "weight": 100, "blank_id": "a"},
            {"id": 2, "text": "wrong-a", "weight": 0, "blank_id": "a"},
            {"id": 3, "text": "beta", "weight": 100, "blank_id": "b"},
            {"id": 4, "text": "wrong-b", "weight": 0, "blank_id": "b"},
            {"id": 5, "text": "gamma", "weight": 100, "blank_id": "c"},
            {"id": 6, "text": "wrong-c", "weight": 0, "blank_id": "c"},
        ],
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])

    parents = [q for q in root.findall(".//question") if q.findtext("qtype") == "multianswer"]
    assert len(parents) == 1
    parent_qid = parents[0].get("id")
    children = [q for q in root.findall(".//question") if q.findtext("parent") == parent_qid]
    assert len(children) == 3

    moodle_block_re = re.compile(r"\{([0-9]+):(SHORTANSWER|MULTICHOICE):")
    for child in children:
        child_qt = child.findtext("questiontext")
        assert child_qt is not None
        matches = moodle_block_re.findall(child_qt)
        # Exactly one cloze block per child, integer weight 1.
        assert len(matches) == 1
        assert matches[0][0] == "1"
        # Belt-and-braces: nothing that looks like a broken cloze block.
        assert "{-" not in child_qt
        assert not re.search(r"\{\d+\.\d", child_qt)

    # Parent <defaultmark> carries Canvas's points_possible. Each child carries
    # 1.0 (the cloze block weight); Moodle's compute_final_grade reads this as
    # the subquestion weight.
    assert parents[0].findtext("defaultmark") == "0.5000000"
    assert all(c.findtext("defaultmark") == "1.0000000" for c in children)


def test_multianswer_parent_uses_position_placeholders(tmp_path, fixture_bundle):
    # Regression for the "raw cloze rendered as text" bug: Moodle stores the
    # parent's questiontext with {#1}, {#2}, ... placeholders, NOT the raw
    # cloze blocks. qtype_multianswer::initialise_question_instance splits on
    # /\{#(\d+)\}/ to build textfragments/places; the renderer substitutes
    # each slot with a subquestion widget. Emitting raw cloze in the parent
    # leaves Moodle with zero matches → no places → raw text displayed.
    bundle = _quiz_with_question(
        fixture_bundle,
        question_type="multiple_dropdowns_question",
        question_text="<p>Pick [a], [b], and [c].</p>",
        answers=[
            {"id": 1, "text": "alpha", "weight": 100, "blank_id": "a"},
            {"id": 2, "text": "alpha-wrong", "weight": 0, "blank_id": "a"},
            {"id": 3, "text": "beta", "weight": 100, "blank_id": "b"},
            {"id": 4, "text": "beta-wrong", "weight": 0, "blank_id": "b"},
            {"id": 5, "text": "gamma", "weight": 100, "blank_id": "c"},
            {"id": 6, "text": "gamma-wrong", "weight": 0, "blank_id": "c"},
        ],
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])

    parent = next(q for q in root.findall(".//question") if q.findtext("qtype") == "multianswer")
    qt = parent.findtext("questiontext")
    assert qt == "<p>Pick {#1}, {#2}, and {#3}.</p>"
    # Sanity: no raw cloze syntax leaked into the parent.
    assert "MULTICHOICE" not in qt
    assert "SHORTANSWER" not in qt

    # <sequence> must list child ids in text-appearance order; child N's
    # questiontext is the cloze block for blank N (a, b, c).
    sequence = parent.find(".//multianswer/sequence").text.split(",")
    assert len(sequence) == 3
    children_by_id = {q.get("id"): q for q in root.findall(".//question")}
    expected_correct = ["=alpha", "=beta", "=gamma"]
    for child_id, expected in zip(sequence, expected_correct, strict=True):
        assert expected in children_by_id[child_id].findtext("questiontext")


def test_multianswer_children_ordered_by_text_appearance(tmp_path, fixture_bundle):
    # If Canvas returns answer rows in a different order than blanks appear in
    # the text — or if two blank_ids differ in length — the sequence MUST follow
    # text order so {#1} lines up with the first child id, {#2} with the second,
    # etc. Order mismatch silently swaps dropdowns at attempt time.
    bundle = _quiz_with_question(
        fixture_bundle,
        question_type="multiple_dropdowns_question",
        question_text="<p>[c_long] then [a] then [bb].</p>",
        answers=[
            # Answers intentionally NOT in text order, and blank_ids differ
            # in length to defeat any "sort by length" heuristic.
            {"id": 1, "text": "a-correct", "weight": 100, "blank_id": "a"},
            {"id": 2, "text": "a-wrong", "weight": 0, "blank_id": "a"},
            {"id": 3, "text": "bb-correct", "weight": 100, "blank_id": "bb"},
            {"id": 4, "text": "bb-wrong", "weight": 0, "blank_id": "bb"},
            {"id": 5, "text": "c-long-correct", "weight": 100, "blank_id": "c_long"},
            {"id": 6, "text": "c-long-wrong", "weight": 0, "blank_id": "c_long"},
        ],
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])

    parent = next(q for q in root.findall(".//question") if q.findtext("qtype") == "multianswer")
    assert parent.findtext("questiontext") == "<p>{#1} then {#2} then {#3}.</p>"

    sequence = parent.find(".//multianswer/sequence").text.split(",")
    children_by_id = {q.get("id"): q for q in root.findall(".//question")}
    # Sequence order must match text order: c_long, a, bb.
    expected_correct = ["=c-long-correct", "=a-correct", "=bb-correct"]
    for child_id, expected in zip(sequence, expected_correct, strict=True):
        assert expected in children_by_id[child_id].findtext("questiontext")


def test_fill_in_blanks_without_placeholders_falls_back_to_description(tmp_path, fixture_bundle):
    # Canvas question_text edited so the [blank_id] token is gone, but the
    # answers still carry blank_id values. We should fall back to description
    # rather than emit a meaningless multianswer with no sub-questions.
    bundle = _quiz_with_question(
        fixture_bundle,
        question_type="fill_in_multiple_blanks_question",
        question_text="<p>Prompt with no blanks anywhere.</p>",
        answers=[{"id": 1, "text": "x", "weight": 100, "blank_id": "ghost"}],
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    descriptions = [q for q in root.findall(".//question") if q.findtext("qtype") == "description"]
    assert len(descriptions) == 1
    assert "Prompt with no blanks" in descriptions[0].findtext("questiontext")


# ---------------------------------------------------------------------------
# Question banks
# ---------------------------------------------------------------------------


def _bundle_with_bank(fixture_bundle):
    import dataclasses
    import json

    return dataclasses.replace(
        fixture_bundle,
        assessment_question_banks=[{"id": 51, "title": "Algebra Bank", "workflow_state": "active"}],
        assessment_questions=[
            {
                "id": 511,
                "assessment_question_bank_id": 51,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "essay_question",
                        "question_text": "<p>Bank-sourced essay.</p>",
                        "points_possible": 1.0,
                        "answers": [],
                    }
                ),
            }
        ],
    )


def test_banks_container_and_per_bank_categories_emitted(tmp_path, fixture_bundle):
    bundle = _bundle_with_bank(fixture_bundle)
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    names = {c.findtext("name") for c in root.findall("question_category")}
    assert "Question Banks" in names
    assert "Algebra Bank" in names


def test_no_question_banks_container_when_no_banks(tmp_path, fixture_bundle):
    contents = _build(tmp_path, fixture_bundle)
    root = etree.fromstring(contents["questions.xml"])
    names = {c.findtext("name") for c in root.findall("question_category")}
    assert "Question Banks" not in names


def test_bank_question_rendered_in_bank_category(tmp_path, fixture_bundle):
    bundle = _bundle_with_bank(fixture_bundle)
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    bank_cat = next(
        c for c in root.findall("question_category") if c.findtext("name") == "Algebra Bank"
    )
    qs = bank_cat.findall(".//question")
    assert len(qs) >= 1
    assert any("Bank-sourced essay" in (q.findtext("questiontext") or "") for q in qs)


def test_quiz_question_referencing_bank_uses_bank_qbe_in_quiz_xml(tmp_path, fixture_bundle):
    import dataclasses
    import json

    bank_aq_id = 511
    bundle = _bundle_with_bank(fixture_bundle)
    bundle = dataclasses.replace(
        bundle,
        quiz_questions=[
            {
                "id": 8888,
                "quiz_id": 7001,
                "position": 1,
                "assessment_question_id": bank_aq_id,
                "question_data": json.dumps(
                    {
                        "question_type": "essay_question",
                        "question_text": "<p>Quiz copy.</p>",
                        "points_possible": 2.0,
                        "answers": [],
                    }
                ),
            }
        ],
    )
    contents = _build(tmp_path, bundle)
    quiz_path = next(n for n in contents if n.endswith("/quiz.xml"))
    quiz_root = etree.fromstring(contents[quiz_path])
    questions_root = etree.fromstring(contents["questions.xml"])

    # The bank category emits the aq:511 question with a stable qbe_id.
    bank_cat = next(
        c
        for c in questions_root.findall("question_category")
        if c.findtext("name") == "Algebra Bank"
    )
    bank_qbe_ids = {qbe.get("id") for qbe in bank_cat.findall(".//question_bank_entry")}
    assert len(bank_qbe_ids) == 1
    bank_qbe_id = next(iter(bank_qbe_ids))

    # Quiz's question_reference must point at the bank's qbe.
    instances = quiz_root.findall(".//question_instance")
    assert len(instances) == 1
    referenced = instances[0].find("question_reference").findtext("questionbankentryid")
    assert referenced == bank_qbe_id


def test_quiz_question_with_bank_not_duplicated_in_quiz_category(tmp_path, fixture_bundle):
    import dataclasses
    import json

    bundle = _bundle_with_bank(fixture_bundle)
    bundle = dataclasses.replace(
        bundle,
        quiz_questions=[
            {
                "id": 8888,
                "quiz_id": 7001,
                "position": 1,
                "assessment_question_id": 511,
                "question_data": json.dumps(
                    {
                        "question_type": "essay_question",
                        "question_text": "<p>Quiz copy.</p>",
                        "points_possible": 1.0,
                        "answers": [],
                    }
                ),
            }
        ],
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    quiz_cat = next(
        c for c in root.findall("question_category") if c.findtext("name") == "Default for Pop Quiz"
    )
    # Bank-sourced question lives in the bank category, NOT here.
    assert quiz_cat.findall(".//question_bank_entry") == []


def test_quiz_xml_drops_empty_question_set_reference(tmp_path, fixture_bundle):
    """Moodle's restore decodes <question_set_reference>'s filtercondition JSON
    and crashes on the empty case (no random-question slots emitted). Drop
    the element entirely — every slot should have only <question_reference>."""
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    assert root.findall(".//question_set_reference") == []
    # And every slot still has a question_reference.
    instances = root.findall(".//question_instance")
    assert len(instances) > 0
    for inst in instances:
        assert inst.find("question_reference") is not None


def test_quiz_xml_uses_allocated_section_id(tmp_path, fixture_bundle):
    """Section ids must come from the allocator, not the literal '1' that
    would collide if multiple sections were ever emitted."""
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    section_ids = [s.get("id") for s in root.findall(".//section")]
    assert section_ids
    # Allocator-derived ids are large positive ints, not literal "1".
    for sid in section_ids:
        assert int(sid) > 100


def test_quiz_xml_falls_back_to_embedded_question_data_when_aq_missing(tmp_path, fixture_bundle):
    """When a quiz_question references an assessment_question that is missing
    from the bundle (e.g. the bank wasn't pulled into this course), we still
    have the question content on ``quiz_questions.question_data`` itself.
    Fall back to that embedded copy and emit the slot as an inline qbank
    entry under the quiz's own category, instead of silently dropping it."""
    import dataclasses
    import json

    bundle = dataclasses.replace(
        fixture_bundle,
        assessment_question_banks=[
            {"id": 700, "title": "Bank", "context_id": 101, "context_type": "Course"}
        ],
        assessment_questions=[
            # Only id 901 is in the bank; 902 is referenced by the quiz but absent.
            {
                "id": 901,
                "assessment_question_bank_id": 700,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "essay_question",
                        "question_text": "<p>Existing bank q.</p>",
                        "points_possible": 1.0,
                        "answers": [],
                    }
                ),
            }
        ],
        quiz_questions=[
            {
                "id": 8801,
                "quiz_id": 7001,
                "position": 1,
                "assessment_question_id": 901,
                "question_data": "{}",
            },
            {
                "id": 8802,
                "quiz_id": 7001,
                "position": 2,
                "assessment_question_id": 902,  # missing from bundle
                "question_data": json.dumps(
                    {
                        "question_type": "essay_question",
                        "question_text": "<p>Orphaned but embedded.</p>",
                        "points_possible": 2.0,
                        "answers": [],
                    }
                ),
            },
        ],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    # Both slots survive — the orphan falls back to its embedded question_data.
    instances = root.findall(".//question_instance")
    assert len(instances) == 2

    # The orphan's question content survives in questions.xml — keyed off the
    # quiz_question id rather than aq:902 (which doesn't exist in the bundle).
    _, q_root = _find_xml(contents, "questions.xml")
    questiontexts = {
        (q.findtext("questiontext") or "").strip() for q in q_root.findall(".//question")
    }
    assert "<p>Orphaned but embedded.</p>" in questiontexts
    assert "<p>Existing bank q.</p>" in questiontexts


def test_quiz_xml_drops_slots_with_missing_aq_and_no_embedded_data(tmp_path, fixture_bundle):
    """When both the assessment_question and the quiz_question's own
    question_data are absent there's nothing to render — drop the slot with
    a warning rather than emit a dangling question_bank_entry reference."""
    import dataclasses
    import json

    bundle = dataclasses.replace(
        fixture_bundle,
        assessment_question_banks=[
            {"id": 700, "title": "Bank", "context_id": 101, "context_type": "Course"}
        ],
        assessment_questions=[
            {
                "id": 901,
                "assessment_question_bank_id": 700,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "essay_question",
                        "question_text": "<p>Existing bank q.</p>",
                        "points_possible": 1.0,
                        "answers": [],
                    }
                ),
            }
        ],
        quiz_questions=[
            {
                "id": 8801,
                "quiz_id": 7001,
                "position": 1,
                "assessment_question_id": 901,
                "question_data": "{}",
            },
            {
                "id": 8802,
                "quiz_id": 7001,
                "position": 2,
                "assessment_question_id": 902,
                "question_data": None,  # no fallback content
            },
        ],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    instances = root.findall(".//question_instance")
    assert len(instances) == 1


def test_quiz_xml_emits_feedbacks_for_nq_with_score_bands(tmp_path, fixture_bundle):
    """NQ payloads can carry score-band feedback at raw_nq['feedback']. We
    emit one <feedback> row per band into <feedbacks>. Classic Canvas
    quizzes have no per-score-band feedback and stay empty."""
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        new_quizzes=[
            {
                "id": 80001,
                "title": "NQ with feedback",
                "points_possible": 10.0,
                "instructions": "<p>Instructions</p>",
                "feedback": [
                    {"min": 0.9, "max": 1.0, "text": "Great!"},
                    {"min": 0.0, "max": 0.5, "text": "Try again"},
                ],
            }
        ],
    )
    contents = _build(tmp_path, bundle)
    nq_path = None
    for path, body in contents.items():
        if not path.endswith("/quiz.xml"):
            continue
        root = etree.fromstring(body)
        if (root.findtext(".//name") or "").strip() == "NQ with feedback":
            nq_path = path
            break
    assert nq_path is not None, "NQ quiz.xml not emitted"
    root = etree.fromstring(contents[nq_path])
    fbs = root.findall(".//feedbacks/feedback")
    assert len(fbs) == 2
    texts = {f.findtext("feedbacktext") for f in fbs}
    assert texts == {"Great!", "Try again"}


def test_quiz_xml_feedbacks_empty_when_no_nq_feedback(tmp_path, fixture_bundle):
    """Classic Canvas quizzes don't carry per-band feedback — <feedbacks> stays empty."""
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    assert root.findall(".//feedbacks/feedback") == []


def test_gradebook_xml_has_category_per_group(tmp_path, fixture_bundle):
    """G1 end-to-end: gradebook.xml carries one grade_category per Canvas
    assignment_group, nested under a root."""
    contents = _build(tmp_path, fixture_bundle)
    root = etree.fromstring(contents["gradebook.xml"])
    cats = root.findall("./grade_categories/grade_category")
    # Root + Homework + Exams = 3.
    assert len(cats) == 3
    names = {c.findtext("fullname") for c in cats}
    assert "Homework" in names
    assert "Exams" in names


def test_gradebook_xml_emits_grade_letters(tmp_path, fixture_bundle):
    """G2 end-to-end: gradebook.xml carries the grading_standard's letters."""
    contents = _build(tmp_path, fixture_bundle)
    root = etree.fromstring(contents["gradebook.xml"])
    letters = root.findall("./grade_letters/grade_letter")
    assert len(letters) >= 5
    letter_values = {gl.findtext("letter") for gl in letters}
    assert "A" in letter_values
    assert "F" in letter_values


def test_text_only_question_contributes_zero_to_sumgrades(tmp_path, fixture_bundle):
    """Canvas text_only_question is a divider (points_possible=0) that maps
    to Moodle's `description` qtype — non-gradable by design. The slot's
    <maxmark> must be 0 so <sumgrades> matches the quiz's <grade> cap;
    otherwise Moodle shows "Total of marks: N+1 / Maximum grade: N"."""
    import dataclasses
    import json as _json

    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[{**fixture_bundle.quizzes[0], "points_possible": 1.0}],
        quiz_questions=[
            {
                "id": 9001,
                "quiz_id": fixture_bundle.quizzes[0]["id"],
                "quiz_group_id": None,
                "position": 1,
                "question_data": _json.dumps(
                    {
                        "question_type": "text_only_question",
                        "question_text": "<p>Section header</p>",
                        "points_possible": 0.0,
                        "answers": [],
                    }
                ),
            },
            {
                "id": 9002,
                "quiz_id": fixture_bundle.quizzes[0]["id"],
                "quiz_group_id": None,
                "position": 2,
                "question_data": _json.dumps(
                    {
                        "question_type": "true_false_question",
                        "question_text": "<p>Sky blue?</p>",
                        "points_possible": 1.0,
                        "answers": [
                            {"id": 1, "text": "True", "weight": 100},
                            {"id": 2, "text": "False", "weight": 0},
                        ],
                    }
                ),
            },
        ],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    maxmarks = [float(m.text) for m in root.findall(".//question_instance/maxmark")]
    assert maxmarks == [0.0, 1.0]
    assert float(root.findtext(".//quiz/sumgrades")) == 1.0
    assert float(root.findtext(".//quiz/grade")) == 1.0


def test_truefalse_emits_showstandardinstruction(tmp_path, fixture_bundle):
    """Backup spec (docs/moodle_schema/backup/qtype_truefalse.md) requires
    <showstandardinstruction> inside <truefalse>. Omitting it leaves the
    "Select one:" prompt undefined on restore."""
    contents = _build(tmp_path, fixture_bundle)
    root = etree.fromstring(contents["questions.xml"])
    tf = root.find(".//plugin_qtype_truefalse_question/truefalse")
    assert tf is not None, "fixture must include a truefalse question (id 8002)"
    assert tf.findtext("showstandardinstruction") == "0"


def test_match_xml_omits_undocumented_code_element(tmp_path, fixture_bundle):
    """Backup spec (docs/moodle_schema/backup/qtype_match.md) defines only
    <questiontext>, <questiontextformat>, <answertext> per <match>. The
    <code> element we used to emit was silently dropped on restore."""
    bundle = _quiz_with_question(
        fixture_bundle,
        question_type="matching_question",
        question_text="<p>Match capitals.</p>",
        answers=[
            {"id": 1, "text": "France", "right": "Paris", "weight": 100},
            {"id": 2, "text": "Spain", "right": "Madrid", "weight": 100},
        ],
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    matches = root.findall(".//plugin_qtype_match_question/matches/match")
    assert matches, "expected at least one <match> row"
    for m in matches:
        assert m.find("code") is None, "<code> is not in the backup spec"


def test_multianswer_emits_answers_block_and_question_self_reference(tmp_path, fixture_bundle):
    """Backup spec (docs/moodle_schema/backup/qtype_multianswer.md) requires
    an <answers> block (from the parent qtype helper) and a <question>
    self-reference inside <multianswer>. Without the self-reference the
    parent multianswer fails to link to its child sub-questions on restore."""
    bundle = _quiz_with_question(
        fixture_bundle,
        question_type="fill_in_multiple_blanks_question",
        question_text="<p>Capital of [country1] is [city1].</p>",
        answers=[
            {"id": 1, "text": "France", "weight": 100, "blank_id": "country1"},
            {"id": 2, "text": "Paris", "weight": 100, "blank_id": "city1"},
        ],
    )
    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    parents = [q for q in root.findall(".//question") if q.findtext("qtype") == "multianswer"]
    assert len(parents) == 1
    parent_qid = parents[0].get("id")
    plugin = parents[0].find("plugin_qtype_multianswer_question")
    assert plugin is not None
    # <answers> block is present (empty — multianswer parent row has no answers).
    assert plugin.find("answers") is not None
    # <multianswer><question> self-references the parent question id.
    ma = plugin.find("multianswer")
    assert ma is not None
    assert ma.findtext("question") == parent_qid
    assert ma.findtext("sequence")  # not empty


def test_quiz_xml_emits_reviewmaxmarks(tmp_path, fixture_bundle):
    """Backup spec (docs/moodle_schema/backup/mod_quiz.md) lists
    <reviewmaxmarks> between <reviewcorrectness> and <reviewmarks>. The
    column was added by a Moodle 4.x point release and is required at
    v4.5.11 (install.xml NOT NULL)."""
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    assert root.find(".//quiz/reviewmaxmarks") is not None


def test_quiz_xml_emits_empty_quizaccess_subplugin_wrappers(tmp_path, fixture_bundle):
    """Upstream `add_subplugin_structure('quizaccess', $quiz, true)` hangs an
    empty wrapper under <quiz> for each access rule. Eight of the nine
    rules carry no data of their own (they read existing <quiz> columns
    like password / subnet / timelimit), but the wrappers signal "plugin
    present" to restore."""
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    expected = {
        "delaybetweenattempts",
        "ipaddress",
        "numattempts",
        "offlineattempts",
        "openclosedate",
        "password",
        "securewindow",
        "seb",
        "timelimit",
    }
    found = {
        el.tag.removeprefix("plugin_quizaccess_").removesuffix("_quiz")
        for el in root.iter()
        if el.tag.startswith("plugin_quizaccess_") and el.tag.endswith("_quiz")
    }
    assert expected <= found, f"missing wrappers: {expected - found}"


def test_quiz_question_instance_includes_quizid(tmp_path, fixture_bundle):
    """Upstream emits `quizid` as a column of `quiz_slots` inside each
    <question_instance>. Restore re-derives parent linkage from this
    field."""
    contents = _build(tmp_path, fixture_bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    instances = root.findall(".//question_instances/question_instance")
    assert instances, "expected at least one question_instance"
    quiz_id = root.find(".//quiz").get("id")
    for inst in instances:
        assert inst.findtext("quizid") == quiz_id


def test_course_xml_emits_pdfexportfont_and_completionstartonenrol(tmp_path, fixture_bundle):
    """Both fields are part of the <course> row in Moodle 4.5.11
    (backup_stepslib.php :481-482). Restore tolerates omission but
    spec-compliance keeps our backups round-trippable."""
    contents = _build(tmp_path, fixture_bundle)
    root = etree.fromstring(contents["course/course.xml"])
    assert root.find("pdfexportfont") is not None
    assert root.findtext("completionstartonenrol") == "0"


def test_assign_xml_grading_due_date_from_peer_reviews_due_at(tmp_path, fixture_bundle):
    """G13: peer_reviews_due_at maps to assign.xml's <gradingduedate>."""
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        assignments=[
            {
                **fixture_bundle.assignments[0],
                "peer_reviews_due_at": "2026-03-01T23:59:00Z",
            }
        ],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/assign.xml")
    gdd = root.findtext(".//gradingduedate")
    assert gdd != "0", "gradingduedate should reflect peer_reviews_due_at"
    assert int(gdd) > 0
