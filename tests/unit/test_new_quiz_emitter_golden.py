"""End-to-end golden test: NQ rows on the bundle → mod_quiz in the .mbz.

Builds a full Moodle backup from a minimal bundle that carries one
assignment row (the NQ-shadow Canvas auto-creates) plus the NQ itself
with three items. Asserts:

- a ``mod_quiz`` activity exists with the NQ title and three question
  instances,
- no ``mod_assign`` activity exists for the NQ-shadow assignment,
- ``questions.xml`` contains a "Default for <NQ title>" category with
  three questions whose qtypes match the items.
"""

from __future__ import annotations

import tarfile

from lxml import etree

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle import build_moodle_backup
from canvas_export.package.moodle_writer import MoodleBackupWriter


def _build(tmp_path, bundle):
    target = tmp_path / "186799.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, bundle, filename="186799.mbz")
    contents: dict[str, bytes] = {}
    with tarfile.open(target, "r:gz") as tf:
        for m in tf.getmembers():
            if m.isfile():
                contents[m.name] = tf.extractfile(m).read()
    return contents


def _make_bundle() -> CourseBundle:
    course = {
        "id": 186799,
        "name": "NQ Smoke Course",
        "course_code": "NQ-101",
        "syllabus_body": "",
        "default_view": "modules",
        "license": "private",
        "is_public": False,
        "public_syllabus": False,
        "allow_student_wiki_edits": False,
        "allow_student_forum_attachments": False,
        "open_enrollment": False,
        "self_enrollment": False,
        "restrict_enrollments_to_course_dates": False,
        "course_format": "on_campus",
        "grading_standard_id": None,
        "time_zone": "America/New_York",
        "locale": "en",
        "start_at": None,
        "conclude_at": None,
        "hide_final_grades": False,
        "workflow_state": "available",
    }
    nq_shadow_assignment = {
        "id": 8001,
        "title": "Practice Quiz- Requires Respondus LockDown Browser",
        "submission_types": "external_tool",
        "workflow_state": "published",
        "context_id": 186799,
        "points_possible": 10.0,
        "description": "",
    }
    nq = {
        "id": 700,
        "assignment_id": 8001,
        "title": "Practice Quiz- Requires Respondus LockDown Browser",
        "instructions": "<p>Answer truthfully.</p>",
        "points_possible": 10.0,
        "allowed_attempts": 2,
        "time_limit": 30,
        "scoring_policy": "keep_highest",
        "shuffle_answers": True,
    }
    items = [
        {
            "id": "it1",
            "quiz_id": 700,
            "position": 1,
            "points_possible": 4.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "choice",
                "stem": "<p>Best vinyl record format?</p>",
                "interaction_data": {
                    "choices": [
                        {"id": "C1", "item_body": "<p>LP</p>"},
                        {"id": "C2", "item_body": "<p>45</p>"},
                    ]
                },
                "scoring_data": {"value": "C1"},
            },
        },
        {
            "id": "it2",
            "quiz_id": 700,
            "position": 2,
            "points_possible": 3.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "true-false",
                "stem": "<p>Stylus tracking force matters.</p>",
                "interaction_data": {"true_choice": "True", "false_choice": "False"},
                "scoring_data": {"value": True},
            },
        },
        {
            "id": "it3",
            "quiz_id": 700,
            "position": 3,
            "points_possible": 3.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "essay",
                "stem": "<p>Discuss equalization curves.</p>",
                "interaction_data": {},
                "scoring_data": {},
            },
        },
    ]
    return CourseBundle(
        course=course,
        assignments=[nq_shadow_assignment],
        new_quizzes=[nq],
        new_quiz_items=items,
    )


def test_new_quiz_emits_mod_quiz_not_mod_assign(tmp_path):
    bundle = _make_bundle()
    contents = _build(tmp_path, bundle)

    # mod_quiz activity exists and carries the NQ title.
    quiz_paths = [n for n in contents if n.endswith("/quiz.xml")]
    assert len(quiz_paths) == 1
    quiz_root = etree.fromstring(contents[quiz_paths[0]])
    assert quiz_root.get("modulename") == "quiz"
    assert "Practice Quiz" in quiz_root.find("quiz").findtext("name")

    # No mod_assign emitted for the NQ-shadow assignment.
    assign_paths = [n for n in contents if n.endswith("/assign.xml")]
    assert assign_paths == []


def test_new_quiz_has_three_question_instances(tmp_path):
    contents = _build(tmp_path, _make_bundle())
    quiz_path = next(n for n in contents if n.endswith("/quiz.xml"))
    root = etree.fromstring(contents[quiz_path])
    question_instances = root.findall(".//question_instance")
    assert len(question_instances) == 3


def test_questions_xml_has_nq_category_with_three_questions(tmp_path):
    contents = _make_bundle_and_open(tmp_path)
    root = etree.fromstring(contents["questions.xml"])
    nq_cat = next(
        (
            c
            for c in root.findall(".//question_category")
            if "Practice Quiz" in (c.findtext("name") or "")
        ),
        None,
    )
    assert nq_cat is not None, "expected a 'Default for Practice Quiz...' category"
    qs = nq_cat.findall(".//question")
    assert len(qs) == 3
    qtypes = sorted(q.findtext("qtype") for q in qs)
    assert qtypes == ["essay", "multichoice", "truefalse"]


def _make_bundle_and_open(tmp_path):
    return _build(tmp_path, _make_bundle())


def test_moodle_backup_xml_lists_quiz_module(tmp_path):
    contents = _make_bundle_and_open(tmp_path)
    backup = etree.fromstring(contents["moodle_backup.xml"])
    activity = next(
        (
            a
            for a in backup.findall(".//activity")
            if "Practice Quiz" in (a.findtext("title") or "")
        ),
        None,
    )
    assert activity is not None, "expected an activity entry referencing the NQ title"
    assert activity.findtext("modulename") == "quiz"


def _make_bundle_with_unsupported_item() -> CourseBundle:
    """Same as _make_bundle but adds a 4-point hot-spot item.

    Hot-spot has no Moodle equivalent — it downgrades to a `description`
    qtype that students can't answer. The slot must therefore contribute
    0 to <sumgrades>, otherwise the quiz's max grade is unreachable.
    """
    bundle = _make_bundle()
    bundle.new_quiz_items.append(
        {
            "id": "it4-hotspot",
            "quiz_id": 700,
            "position": 4,
            "points_possible": 4.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "hot-spot",
                "stem": "<p>Click the heart.</p>",
                "interaction_data": {},
                "scoring_data": {},
            },
        }
    )
    return bundle


def test_sumgrades_excludes_unsupported_interaction_downgrades(tmp_path):
    bundle = _make_bundle_with_unsupported_item()
    contents = _build(tmp_path, bundle)
    quiz_path = next(n for n in contents if n.endswith("/quiz.xml"))
    quiz_root = etree.fromstring(contents[quiz_path])
    quiz = quiz_root.find("quiz")

    # 4 + 3 + 3 (graded) + 0 (hot-spot downgrade) = 10.0
    assert float(quiz.findtext("sumgrades")) == 10.0

    # The hot-spot slot still emits a question_instance — just with maxmark=0.
    instances = quiz_root.findall(".//question_instance")
    assert len(instances) == 4
    max_marks = sorted(float(i.findtext("maxmark")) for i in instances)
    assert max_marks == [0.0, 3.0, 3.0, 4.0]


def test_one_at_a_time_type_none_does_not_paginate(tmp_path):
    # `one_at_a_time_type` is a string enum ("none" | "question"). The old
    # code did `bool(value)` which treated "none" as truthy and emitted
    # `<questionsperpage>1</questionsperpage>` against the author's intent.
    bundle = _make_bundle()
    bundle.new_quizzes[0]["one_at_a_time_type"] = "none"
    contents = _build(tmp_path, bundle)
    quiz_path = next(n for n in contents if n.endswith("/quiz.xml"))
    quiz = etree.fromstring(contents[quiz_path]).find("quiz")
    assert quiz.findtext("questionsperpage") == "0"
    assert quiz.findtext("navmethod") == "free"


def test_one_at_a_time_question_paginates(tmp_path):
    bundle = _make_bundle()
    bundle.new_quizzes[0]["one_at_a_time_type"] = "question"
    contents = _build(tmp_path, bundle)
    quiz = etree.fromstring(contents[next(n for n in contents if n.endswith("/quiz.xml"))]).find(
        "quiz"
    )
    assert quiz.findtext("questionsperpage") == "1"


def test_nq_password_pulled_from_quiz_settings(tmp_path):
    bundle = _make_bundle()
    bundle.new_quizzes[0]["quiz_settings"] = {
        "require_student_access_code": True,
        "student_access_code": "letmein",
    }
    contents = _build(tmp_path, bundle)
    quiz = etree.fromstring(contents[next(n for n in contents if n.endswith("/quiz.xml"))]).find(
        "quiz"
    )
    assert quiz.findtext("password") == "letmein"


def test_nq_password_blank_when_access_code_not_required(tmp_path):
    # Defensive: an access code might be carried on the row even when the
    # toggle is off — only emit it when require_student_access_code is true.
    bundle = _make_bundle()
    bundle.new_quizzes[0]["quiz_settings"] = {
        "require_student_access_code": False,
        "student_access_code": "stale-code",
    }
    contents = _build(tmp_path, bundle)
    quiz = etree.fromstring(contents[next(n for n in contents if n.endswith("/quiz.xml"))]).find(
        "quiz"
    )
    assert quiz.findtext("password") == ""


def test_nq_cant_go_back_set_when_backtracking_disabled(tmp_path):
    bundle = _make_bundle()
    bundle.new_quizzes[0]["one_at_a_time_type"] = "question"
    bundle.new_quizzes[0]["quiz_settings"] = {"allow_backtracking": False}
    contents = _build(tmp_path, bundle)
    quiz = etree.fromstring(contents[next(n for n in contents if n.endswith("/quiz.xml"))]).find(
        "quiz"
    )
    assert quiz.findtext("navmethod") == "sequential"


def test_nq_navmethod_free_when_not_paginated(tmp_path):
    # allow_backtracking=False is meaningless without one_at_a_time — don't
    # accidentally lock down quizzes that were never paginated in Canvas.
    bundle = _make_bundle()
    bundle.new_quizzes[0]["one_at_a_time_type"] = "none"
    bundle.new_quizzes[0]["quiz_settings"] = {"allow_backtracking": False}
    contents = _build(tmp_path, bundle)
    quiz = etree.fromstring(contents[next(n for n in contents if n.endswith("/quiz.xml"))]).find(
        "quiz"
    )
    assert quiz.findtext("navmethod") == "free"


def test_sumgrades_excludes_stimulus_alongside_unsupported(tmp_path):
    # Defensive: Stimulus already excluded pre-fix; adding an unsupported
    # interaction in the same quiz must not break the stimulus accounting.
    bundle = _make_bundle_with_unsupported_item()
    bundle.new_quiz_items.append(
        {
            "id": "it5-stim",
            "quiz_id": 700,
            "position": 5,
            "points_possible": 99.0,  # would inflate grade if accidentally counted
            "entry_type": "Stimulus",
            "entry": {"title": "Case A", "body": "<p>Passage.</p>"},
        }
    )
    contents = _build(tmp_path, bundle)
    quiz_path = next(n for n in contents if n.endswith("/quiz.xml"))
    quiz = etree.fromstring(contents[quiz_path]).find("quiz")
    assert float(quiz.findtext("sumgrades")) == 10.0
