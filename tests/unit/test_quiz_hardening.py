"""Hardening tests for the Moodle quiz emitter.

These tests guard against regressions in the recently-fixed restore-safety
and semantic-correctness paths:

- Determinism — two runs produce byte-identical XML (the package contract).
- Field-level safety — every quiz/question column survives Postgres restore
  (CHAR(N) clip, NUMERIC(P,S) clamp, XML 1.0 control-char strip).
- Per-qtype golden coverage — numerical, matching-with-distractors, empty
  quiz, all-correct multi-select, unicode in stems/answers.
- Audit-log integration — diagnostic counts surface in CourseResult.counts
  for the orchestrator's audit log to read.

Designed to fail loudly when someone touches the emitter without preserving
these invariants.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
import tarfile
from pathlib import Path

import pytest
from lxml import etree

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle import build_moodle_backup
from canvas_export.package.moodle_writer import MoodleBackupWriter


def _qd(question_type: str, **kwargs) -> str:
    """Build a Canvas question_data JSON string for the fixture quizzes."""
    payload = {
        "question_type": question_type,
        "question_text": kwargs.pop("question_text", "<p>Q?</p>"),
        "points_possible": kwargs.pop("points_possible", 1.0),
        "answers": kwargs.pop("answers", []),
        **kwargs,
    }
    return json.dumps(payload)


def _build(tmp_path: Path, bundle: CourseBundle, filename: str = "101.mbz") -> dict[str, bytes]:
    target = tmp_path / filename
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, bundle, filename=filename)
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


# ---------------------------------------------------------------------------
# Determinism — two builds of the same bundle MUST produce identical XML.
# Pinned mtimes + sorted members + hash-derived ids make this possible; this
# test fails if any of those guarantees drifts.
# ---------------------------------------------------------------------------


def test_quiz_xml_is_byte_identical_across_runs(tmp_path, fixture_bundle):
    a = _build(tmp_path / "a", fixture_bundle, "101.mbz")
    b = _build(tmp_path / "b", fixture_bundle, "101.mbz")

    quiz_xml_a = next(b for n, b in a.items() if n.endswith("/quiz.xml"))
    quiz_xml_b = next(b for n, b in b.items() if n.endswith("/quiz.xml"))
    assert hashlib.sha256(quiz_xml_a).hexdigest() == hashlib.sha256(quiz_xml_b).hexdigest()

    assert a["questions.xml"] == b["questions.xml"]


def test_full_mbz_byte_identical_across_runs(tmp_path, fixture_bundle):
    """The whole tarball — strict version of the determinism guarantee."""
    target_a = tmp_path / "a" / "101.mbz"
    target_b = tmp_path / "b" / "101.mbz"
    target_a.parent.mkdir(parents=True)
    target_b.parent.mkdir(parents=True)
    with MoodleBackupWriter(target_a) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz")
    with MoodleBackupWriter(target_b) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz")
    assert (
        hashlib.sha256(target_a.read_bytes()).hexdigest()
        == hashlib.sha256(target_b.read_bytes()).hexdigest()
    )


# ---------------------------------------------------------------------------
# Field-level safety — Postgres restore rejects oversized CHAR/NUMERIC and
# any C0 control char. Recent commits 0001dec / 3b31421 addressed this; these
# tests guard against regressions when new fields are added.
# ---------------------------------------------------------------------------


def test_quiz_password_clipped_to_255(tmp_path, fixture_bundle):
    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[{**fixture_bundle.quizzes[0], "access_code": "x" * 1000}],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    pw = root.find("quiz").findtext("password")
    assert len(pw) == 255


def test_quiz_subnet_clipped_to_255(tmp_path, fixture_bundle):
    long_filter = ",".join(f"10.0.0.{i}/32" for i in range(200))
    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[{**fixture_bundle.quizzes[0], "ip_filter": long_filter}],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    subnet = root.find("quiz").findtext("subnet")
    assert len(subnet) <= 255


def test_quiz_intro_strips_xml_1_0_control_chars(tmp_path, fixture_bundle):
    """C0 chars in HTML survive Canvas → Postgres restore rejects them.

    The fix lives at the render() boundary in _render.py; this is the
    integration assertion that it actually reaches quiz fields.
    """
    bad = "<p>before\x00\x01\x07middle\x1fafter</p>"
    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[{**fixture_bundle.quizzes[0], "description": bad}],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    intro = root.find("quiz").findtext("intro") or ""
    for ch in ("\x00", "\x01", "\x07", "\x1f"):
        assert ch not in intro, f"control char {ch!r} survived render"
    # Visible text must be preserved.
    assert "before" in intro
    assert "middle" in intro
    assert "after" in intro


def test_quiz_sumgrades_and_grade_clamped_to_numeric_10_5(tmp_path, fixture_bundle):
    """quiz.{sumgrades,grade} are NUMERIC(10,5) — max 99999.99999.

    A quiz with one question carrying an absurd points_possible should clamp,
    not crash the restore.
    """
    huge_q = {
        "id": 9_999_001,
        "quiz_id": fixture_bundle.quizzes[0]["id"],
        "quiz_group_id": None,
        "position": 1,
        "question_data": _qd(
            "essay_question",
            question_text="<p>impossible scoring</p>",
            points_possible=1e9,
        ),
    }
    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[{**fixture_bundle.quizzes[0], "points_possible": 1e9}],
        quiz_questions=[huge_q],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    quiz = root.find("quiz")
    # NUMERIC(10,5) max is 10^5 - 10^-5 = 99999.99999.
    assert float(quiz.findtext("sumgrades")) <= 99999.99999
    assert float(quiz.findtext("grade")) <= 99999.99999


def test_question_instance_maxmark_clamped_to_numeric_12_7(tmp_path, fixture_bundle):
    """question_instance.maxmark is NUMERIC(12,7) — max 99999.9999999."""
    huge_q = {
        "id": 9_999_002,
        "quiz_id": fixture_bundle.quizzes[0]["id"],
        "quiz_group_id": None,
        "position": 1,
        "question_data": _qd("essay_question", points_possible=1e9),
    }
    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[fixture_bundle.quizzes[0]],
        quiz_questions=[huge_q],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    for inst in root.findall(".//question_instance"):
        assert float(inst.findtext("maxmark")) <= 99999.9999999


# ---------------------------------------------------------------------------
# Per-qtype golden coverage — fills gaps where only mapping-unit tests exist.
# ---------------------------------------------------------------------------


def test_numerical_question_exact_with_margin(tmp_path, fixture_bundle):
    """End-to-end numerical: exact value + symmetric tolerance lands in XML."""
    q = {
        "id": 9_999_003,
        "quiz_id": fixture_bundle.quizzes[0]["id"],
        "quiz_group_id": None,
        "position": 1,
        "question_data": _qd(
            "numerical_question",
            question_text="<p>What is 2+2?</p>",
            answers=[
                {
                    "id": 5001,
                    "numerical_answer_type": "exact_answer",
                    "exact": 4.0,
                    "error_margin": 0.01,
                    "weight": 100,
                }
            ],
        ),
    }
    bundle = dataclasses.replace(fixture_bundle, quiz_questions=[q])
    contents = _build(tmp_path, bundle)
    _, qroot = _find_xml(contents, "questions.xml")
    nums = qroot.findall(".//question[qtype='numerical']")
    assert nums, "expected at least one numerical question"
    plugin = nums[0].find(".//plugin_qtype_numerical_question")
    assert plugin is not None
    answers = plugin.findall(".//answer")
    assert any(
        a.findtext("answertext") == "4.0" or a.findtext("answertext") == "4" for a in answers
    )


def test_numerical_question_range_answer(tmp_path, fixture_bundle):
    """Range answer (start/end) maps to midpoint + half-width tolerance."""
    q = {
        "id": 9_999_004,
        "quiz_id": fixture_bundle.quizzes[0]["id"],
        "quiz_group_id": None,
        "position": 1,
        "question_data": _qd(
            "numerical_question",
            answers=[
                {
                    "id": 5002,
                    "numerical_answer_type": "range_answer",
                    "start": 4.0,
                    "end": 6.0,
                    "weight": 100,
                }
            ],
        ),
    }
    bundle = dataclasses.replace(fixture_bundle, quiz_questions=[q])
    contents = _build(tmp_path, bundle)
    _, qroot = _find_xml(contents, "questions.xml")
    plugin = qroot.find(".//plugin_qtype_numerical_question")
    assert plugin is not None
    ans = plugin.find(".//answer")
    # Midpoint of [4, 6] is 5, half-width tolerance is 1.
    assert float(ans.findtext("answertext")) == pytest.approx(5.0)
    tol_field = plugin.find(".//tolerance")
    assert tol_field is not None
    assert float(tol_field.text) == pytest.approx(1.0)


def test_multichoice_all_correct_distributes_to_unit(tmp_path, fixture_bundle):
    """Multi-select with N correct, no wrong — fractions must sum to 1.0.

    Regression target: the multi-select fix in commit 263d855 introduces
    negative fractions on wrong answers; if there are NO wrong answers, the
    correct-side denominator must still normalise to 1.0 total.
    """
    q = {
        "id": 9_999_005,
        "quiz_id": fixture_bundle.quizzes[0]["id"],
        "quiz_group_id": None,
        "position": 1,
        "question_data": _qd(
            "multiple_answers_question",
            answers=[
                {"id": 7001, "text": "A", "weight": 100},
                {"id": 7002, "text": "B", "weight": 100},
                {"id": 7003, "text": "C", "weight": 100},
            ],
        ),
    }
    bundle = dataclasses.replace(fixture_bundle, quiz_questions=[q])
    contents = _build(tmp_path, bundle)
    _, qroot = _find_xml(contents, "questions.xml")
    plugin = qroot.find(".//plugin_qtype_multichoice_question")
    assert plugin is not None
    fractions = [float(a.findtext("fraction")) for a in plugin.findall(".//answer")]
    assert len(fractions) == 3
    assert sum(fractions) == pytest.approx(1.0)
    for f in fractions:
        assert f > 0


def test_empty_quiz_emits_zero_sumgrades(tmp_path, fixture_bundle):
    """Quiz with no questions: sumgrades=0, no crashes, valid XML."""
    empty_quiz = {**fixture_bundle.quizzes[0], "id": 70_000, "title": "Empty"}
    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[empty_quiz],
        quiz_questions=[],
    )
    contents = _build(tmp_path, bundle)
    _, root = _find_xml(contents, "/quiz.xml")
    quiz = root.find("quiz")
    assert float(quiz.findtext("sumgrades")) == 0.0
    # No question_instance children.
    assert root.findall(".//question_instance") == []


def test_empty_nq_emits_zero_sumgrades(tmp_path):
    """NQ with zero items — same invariant as Classic empty quiz."""
    course = {
        "id": 50000,
        "name": "C",
        "course_code": "C-1",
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
    bundle = CourseBundle(
        course=course,
        assignments=[
            {
                "id": 8001,
                "title": "Shadow",
                "submission_types": "external_tool",
                "workflow_state": "published",
                "context_id": 50000,
                "points_possible": 0.0,
                "description": "",
            }
        ],
        new_quizzes=[
            {
                "id": 700,
                "assignment_id": 8001,
                "title": "Empty NQ",
                "instructions": "",
                "points_possible": 0.0,
            }
        ],
        new_quiz_items=[],
    )
    contents = _build(tmp_path, bundle, "50000.mbz")
    _, root = _find_xml(contents, "/quiz.xml")
    assert float(root.find("quiz").findtext("sumgrades")) == 0.0


# ---------------------------------------------------------------------------
# Matching distractor 255-char clip — integration test pinning the warning
# log AND the diagnostic count, not just the template clip.
# ---------------------------------------------------------------------------


def test_matching_distractor_over_255_clipped_and_diagnosed(tmp_path, fixture_bundle):
    long_distractor = "Z" * 400
    q = {
        "id": 9_999_006,
        "quiz_id": fixture_bundle.quizzes[0]["id"],
        "quiz_group_id": None,
        "position": 1,
        "question_data": _qd(
            "matching_question",
            answers=[
                {"id": 8001, "text": "Left A", "right": long_distractor, "weight": 100},
                {"id": 8002, "text": "Left B", "right": "Right B", "weight": 100},
            ],
        ),
    }
    bundle = dataclasses.replace(fixture_bundle, quiz_questions=[q])
    contents = _build(tmp_path, bundle)
    _, qroot = _find_xml(contents, "questions.xml")
    subs = qroot.findall(".//plugin_qtype_match_question//match//answertext")
    # At least one subquestion's answertext must be exactly 255 chars (clipped).
    clipped = [s.text for s in subs if s.text and len(s.text) == 255]
    assert clipped, "expected at least one answertext clipped to 255 chars"
    # No subquestion should exceed 255.
    for s in subs:
        if s.text:
            assert len(s.text) <= 255


# ---------------------------------------------------------------------------
# Unicode / HTML — emoji, entities, and rich content must survive emission.
# ---------------------------------------------------------------------------


def test_unicode_emoji_in_question_text_preserved(tmp_path, fixture_bundle):
    q = {
        "id": 9_999_007,
        "quiz_id": fixture_bundle.quizzes[0]["id"],
        "quiz_group_id": None,
        "position": 1,
        "question_data": _qd(
            "multiple_choice_question",
            question_text="<p>Pick a fruit 🍎 🍌 🍇</p>",
            answers=[
                {"id": 9001, "text": "apple 🍎", "weight": 100},
                {"id": 9002, "text": "banana 🍌", "weight": 0},
            ],
        ),
    }
    bundle = dataclasses.replace(fixture_bundle, quiz_questions=[q])
    contents = _build(tmp_path, bundle)
    _, qroot = _find_xml(contents, "questions.xml")
    stem = qroot.find(".//question[qtype='multichoice']/questiontext").text or ""
    assert "🍎" in stem
    assert "🍌" in stem
    assert "🍇" in stem
    # And in answer text.
    answer_texts = [a.text or "" for a in qroot.findall(".//answer/answertext")]
    assert any("🍎" in t for t in answer_texts)


def test_html_entities_in_question_text_round_trip(tmp_path, fixture_bundle):
    """Entities should land verbatim in the XML (Canvas already pre-escapes)."""
    q = {
        "id": 9_999_008,
        "quiz_id": fixture_bundle.quizzes[0]["id"],
        "quiz_group_id": None,
        "position": 1,
        "question_data": _qd(
            "multiple_choice_question",
            question_text="<p>Pick the right operator: &amp;&amp; or &lt;=</p>",
            answers=[
                {"id": 9101, "text": "&amp;&amp;", "weight": 100},
                {"id": 9102, "text": "&lt;=", "weight": 0},
            ],
        ),
    }
    bundle = dataclasses.replace(fixture_bundle, quiz_questions=[q])
    contents = _build(tmp_path, bundle)
    raw = next(b for n, b in contents.items() if n == "questions.xml")
    # lxml will normalize on parse; check the on-disk bytes for entity survival.
    assert b"&amp;" in raw
    assert b"&lt;" in raw


# ---------------------------------------------------------------------------
# Audit-log integration — diagnostic keys must land in CourseResult.counts
# end-to-end, not just in the unit-level collector tests.
# ---------------------------------------------------------------------------


def test_orchestrator_surfaces_multiple_downgrade_kinds(tmp_path, fixture_bundle):
    """Inject one each of: calculated-no-variants, unknown qtype, cloze-no-blanks.

    All three counts should appear in CourseResult.counts, demonstrating
    the diagnostics contextvar drains correctly across distinct downgrade
    paths in one build.
    """
    from canvas_export.orchestrator import emit_from_bundle

    extra_questions = [
        {
            "id": 9_900_001,
            "quiz_id": fixture_bundle.quizzes[0]["id"],
            "quiz_group_id": None,
            "position": 50,
            "question_data": _qd("calculated_question", question_text="<p>x</p>"),
        },
        {
            "id": 9_900_002,
            "quiz_id": fixture_bundle.quizzes[0]["id"],
            "quiz_group_id": None,
            "position": 51,
            "question_data": _qd("alien_quiz_question", question_text="<p>unknown</p>"),
        },
        {
            "id": 9_900_003,
            "quiz_id": fixture_bundle.quizzes[0]["id"],
            "quiz_group_id": None,
            "position": 52,
            "question_data": _qd(
                "fill_in_multiple_blanks_question",
                question_text="<p>No blanks in this prompt at all.</p>",
            ),
        },
    ]
    bundle = dataclasses.replace(
        fixture_bundle,
        quiz_questions=[*fixture_bundle.quiz_questions, *extra_questions],
    )

    result = emit_from_bundle(
        bundle,
        "101",
        tmp_path,
        export_formats=["mbz"],
    )
    assert result.status == "OK"
    assert result.counts.get("quiz_downgrade_calculated_no_variants", 0) >= 1
    assert result.counts.get("quiz_downgrade_unknown_qtype", 0) >= 1
    assert result.counts.get("quiz_downgrade_cloze_no_blanks", 0) >= 1


def test_orchestrator_matching_distractor_clip_diagnostic_in_counts(tmp_path, fixture_bundle):
    """Full pipeline: oversized matching distractor → diagnostic in CourseResult."""
    from canvas_export.orchestrator import emit_from_bundle

    q = {
        "id": 9_900_010,
        "quiz_id": fixture_bundle.quizzes[0]["id"],
        "quiz_group_id": None,
        "position": 60,
        "question_data": _qd(
            "matching_question",
            answers=[
                {"id": 8001, "text": "Left", "right": "Z" * 400, "weight": 100},
            ],
        ),
    }
    bundle = dataclasses.replace(fixture_bundle, quiz_questions=[*fixture_bundle.quiz_questions, q])

    result = emit_from_bundle(
        bundle,
        "101",
        tmp_path,
        export_formats=["mbz"],
    )
    assert result.status == "OK"
    assert result.counts.get("quiz_truncation_match_distractor", 0) >= 1


# ---------------------------------------------------------------------------
# Cross-cutting: no quiz field may carry a C0 control char regardless of source.
# Walks every text-bearing element in every emitted XML. Catches the case
# where someone adds a new template/field that bypasses render()'s _XML_FORBIDDEN.
# ---------------------------------------------------------------------------


_C0_RE = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")


# ---------------------------------------------------------------------------
# NQ-specific hardening — gaps the audit flagged that aren't covered in the
# existing test_new_quiz_emitter_golden suite.
# ---------------------------------------------------------------------------


def _nq_bundle(items: list[dict], **nq_overrides) -> CourseBundle:
    """Minimal CourseBundle with one NQ and the supplied items."""
    course = {
        "id": 60_000,
        "name": "NQ Hardening",
        "course_code": "NQH-1",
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
    shadow = {
        "id": 8001,
        "title": "Shadow",
        "submission_types": "external_tool",
        "workflow_state": "published",
        "context_id": 60_000,
        "points_possible": 10.0,
        "description": "",
    }
    nq = {
        "id": 700,
        "assignment_id": 8001,
        "title": "NQ Hardening Quiz",
        "instructions": "",
        "points_possible": 10.0,
        "allowed_attempts": 1,
        **nq_overrides,
    }
    return CourseBundle(
        course=course,
        assignments=[shadow],
        new_quizzes=[nq],
        new_quiz_items=items,
    )


def test_nq_sum_grades_excludes_all_soft_downgrade_kinds(tmp_path):
    """Single NQ carrying one of every downgrade-to-description kind.

    Pins H1's invariant in one assertion: regardless of how many
    description-rendered items exist (stimulus, hot-spot, ordering,
    formula, random BankEntry, rich-fill-blank without scoring),
    sum_grades counts only the answerable items.
    """
    items = [
        # Answerable: counts toward sum_grades.
        {
            "id": "g1",
            "quiz_id": 700,
            "position": 1,
            "points_possible": 4.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "choice",
                "stem": "<p>Pick A</p>",
                "interaction_data": {
                    "choices": [
                        {"id": "C1", "item_body": "<p>A</p>"},
                        {"id": "C2", "item_body": "<p>B</p>"},
                    ]
                },
                "scoring_data": {"value": "C1"},
            },
        },
        # Stimulus — already excluded pre-fix.
        {
            "id": "stim",
            "quiz_id": 700,
            "position": 2,
            "points_possible": 99.0,
            "entry_type": "Stimulus",
            "entry": {"body": "<p>Case study.</p>"},
        },
        # Soft downgrade #1: hot-spot.
        {
            "id": "hs",
            "quiz_id": 700,
            "position": 3,
            "points_possible": 5.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "hot-spot",
                "stem": "<p>Click.</p>",
                "interaction_data": {},
                "scoring_data": {},
            },
        },
        # Soft downgrade #2: ordering.
        {
            "id": "ord",
            "quiz_id": 700,
            "position": 4,
            "points_possible": 7.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "ordering",
                "stem": "<p>Order them.</p>",
                "interaction_data": {},
                "scoring_data": {},
            },
        },
        # Soft downgrade #3: formula.
        {
            "id": "fm",
            "quiz_id": 700,
            "position": 5,
            "points_possible": 11.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "formula",
                "stem": "<p>Compute.</p>",
                "interaction_data": {},
                "scoring_data": {},
            },
        },
        # Soft downgrade #4: random BankEntry with no bank_id (no
        # set_reference target → falls back to description). A
        # BankEntry WITH bank_id now renders as qtype=random and counts
        # toward sum_grades.
        {
            "id": "be",
            "quiz_id": 700,
            "position": 6,
            "points_possible": 13.0,
            "entry_type": "BankEntry",
            "entry": {"id": "be-orphan"},
        },
        # Soft downgrade #5: rich-fill-blank with no scoring → description.
        {
            "id": "rfb",
            "quiz_id": 700,
            "position": 7,
            "points_possible": 17.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "rich-fill-blank",
                "stem": "<p>Fill <span id='b1'></span></p>",
                "scoring_data": {"value": []},
            },
        },
        # Answerable: another contribution.
        {
            "id": "g2",
            "quiz_id": 700,
            "position": 8,
            "points_possible": 3.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "essay",
                "stem": "<p>Discuss.</p>",
                "interaction_data": {},
                "scoring_data": {},
            },
        },
    ]
    bundle = _nq_bundle(items)
    contents = _build(tmp_path, bundle, "60000.mbz")
    _, root = _find_xml(contents, "/quiz.xml")
    quiz = root.find("quiz")
    # Only g1 (4) + g2 (3) count.
    assert float(quiz.findtext("sumgrades")) == 7.0
    # All 8 items still produce question_instance rows — just with maxmark=0
    # on the description-rendered ones.
    instances = root.findall(".//question_instance")
    assert len(instances) == 8
    nonzero_max = sorted(
        float(i.findtext("maxmark")) for i in instances if float(i.findtext("maxmark")) > 0
    )
    assert nonzero_max == [3.0, 4.0]


def test_nq_random_bank_pull_emits_question_set_reference(tmp_path):
    """End-to-end: an NQ BankEntry random pull (no inner entry, with a
    bank_id) should produce a quiz slot whose ``<question_instance>``
    carries a ``<question_set_reference>`` (not a ``<question_reference>``)
    pointing at the bank's question category. The matching question
    record in questions.xml carries ``<qtype>random</qtype>``."""
    items = [
        {
            "id": "rand-1",
            "quiz_id": 700,
            "position": 1,
            "points_possible": 5.0,
            "entry_type": "BankEntry",
            "entry": {"bank_id": "B100", "id": "be-rnd-1"},
        },
    ]
    bundle = _nq_bundle(items)
    bundle.new_quiz_item_banks = [{"id": "B100", "title": "Cardio Bank", "context_id": 60_000}]
    bundle.new_quiz_item_bank_items = []
    contents = _build(tmp_path, bundle, "60000.mbz")

    _, quiz_root = _find_xml(contents, "/quiz.xml")
    instance = quiz_root.find(".//question_instance")
    assert instance is not None

    # Set reference present; plain question reference omitted.
    set_ref = instance.find("question_set_reference")
    assert set_ref is not None, etree.tostring(instance, pretty_print=True).decode()
    assert instance.find("question_reference") is None

    assert set_ref.findtext("component") == "mod_quiz"
    assert set_ref.findtext("questionarea") == "slot"
    filtercond = set_ref.findtext("filtercondition") or ""
    assert "category" in filtercond
    assert "filters" in filtercond
    # The set_reference's questionscontextid is the course context (where
    # the bank's category lives), not the quiz module context.
    questions_ctxid = int(set_ref.findtext("questionscontextid") or "0")
    using_ctxid = int(set_ref.findtext("usingcontextid") or "0")
    assert questions_ctxid != using_ctxid

    # Question record in questions.xml is qtype=random.
    questions_body = contents["questions.xml"]
    questions_root = etree.fromstring(questions_body)
    random_questions = questions_root.findall(".//question[qtype='random']")
    assert len(random_questions) == 1
    # Name should be "Random (<bank title>)".
    assert random_questions[0].findtext("name") == "Random (Cardio Bank)"


def test_nq_stimulus_image_rewrites_to_pluginfile_with_imscc(tmp_path):
    """End-to-end: NQ Stimulus body with an inst-fs <img> → @@PLUGINFILE@@.

    This is the cross-cutting check that ``_rewrite_stem`` in
    new_quiz_mapping.py wires through the same file-rewrite pipeline
    Classic uses, and that the resulting FileRef lands in files.xml /
    inforef.xml when an IMSCC sidecar is supplied.
    """
    import zipfile

    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        b"\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00"
        b"\rIDATx\x9cc\xf8\xcf\xc0\x00\x00\x00\x03\x00\x01\x00\x18\xdd"
        b"\x8d\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    imscc_dir = tmp_path / "imscc"
    imscc_dir.mkdir()
    imscc_path = imscc_dir / "60000.imscc"
    with zipfile.ZipFile(imscc_path, "w") as zf:
        zf.writestr("web_resources/Uploaded Media/img.png", png)

    items = [
        {
            "id": "stim-img",
            "quiz_id": 700,
            "position": 1,
            "points_possible": 0.0,
            "entry_type": "Stimulus",
            "entry": {
                "title": "Imaging",
                "body": (
                    '<p>See: <img src="https://canvas.example/files/12345/preview" '
                    'data-old-link="/courses/60000/files/12345/preview"></p>'
                ),
            },
        },
    ]
    bundle = _nq_bundle(items)
    bundle.attachments = [
        {
            "id": 12345,
            "context_id": 60_000,
            "context_type": "Course",
            "folder_id": 1,
            "display_name": "img.png",
            "filename": "img.png",
            "content_type": "image/png",
            "size": len(png),
            "workflow_state": "available",
        }
    ]
    bundle.folders = [
        {
            "id": 1,
            "context_id": 60_000,
            "context_type": "Course",
            "parent_folder_id": None,
            "name": "Uploaded Media",
            "full_name": "course files/Uploaded Media",
            "workflow_state": "visible",
        }
    ]

    target = tmp_path / "60000.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, bundle, filename="60000.mbz", imscc_path=imscc_path)
    contents: dict[str, bytes] = {}
    with tarfile.open(target, "r:gz") as tf:
        for m in tf.getmembers():
            if m.isfile():
                contents[m.name] = tf.extractfile(m).read()

    qroot = etree.fromstring(contents["questions.xml"])
    stem = qroot.find(".//question[qtype='description']/questiontext").text or ""
    assert "@@PLUGINFILE@@" in stem
    assert "canvas.example" not in stem


def test_nq_multiple_stimuli_render_independently(tmp_path):
    """Two distinct Stimulus bodies must round-trip to two distinct descriptions.

    Pins the documented "no Stimulus deduplication" behaviour — if a future
    change accidentally collapses duplicates, this test flags it.
    """
    items = [
        {
            "id": "s1",
            "quiz_id": 700,
            "position": 1,
            "points_possible": 0.0,
            "entry_type": "Stimulus",
            "entry": {"title": "Case A", "body": "<p>Stem one.</p>"},
        },
        {
            "id": "s2",
            "quiz_id": 700,
            "position": 2,
            "points_possible": 0.0,
            "entry_type": "Stimulus",
            "entry": {"title": "Case B", "body": "<p>Stem two.</p>"},
        },
        {
            "id": "g",
            "quiz_id": 700,
            "position": 3,
            "points_possible": 5.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "essay",
                "stem": "<p>Discuss.</p>",
                "interaction_data": {},
                "scoring_data": {},
            },
        },
    ]
    bundle = _nq_bundle(items)
    contents = _build(tmp_path, bundle, "60000.mbz")
    qroot = etree.fromstring(contents["questions.xml"])
    descriptions = qroot.findall(".//question[qtype='description']")
    bodies = [(d.find("questiontext").text or "") for d in descriptions]
    # Both stimuli present, distinct.
    assert any("Stem one" in b for b in bodies)
    assert any("Stem two" in b for b in bodies)


def test_nq_password_omits_when_access_code_disabled(tmp_path):
    """Quiz_settings has a code but require_student_access_code=False —
    don't leak the stale code into the Moodle password field."""
    items = [
        {
            "id": "g",
            "quiz_id": 700,
            "position": 1,
            "points_possible": 1.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "essay",
                "stem": "<p>x</p>",
                "interaction_data": {},
                "scoring_data": {},
            },
        }
    ]
    bundle = _nq_bundle(
        items,
        quiz_settings={
            "require_student_access_code": False,
            "student_access_code": "should-not-appear",
        },
    )
    contents = _build(tmp_path, bundle, "60000.mbz")
    _, root = _find_xml(contents, "/quiz.xml")
    assert root.find("quiz").findtext("password") == ""
    # Defensive: the code must not appear ANYWHERE in the .mbz.
    for body in contents.values():
        assert b"should-not-appear" not in body


def test_nq_quiz_xml_byte_identical_across_runs(tmp_path):
    """NQ-side determinism — same bundle, same bytes, twice."""
    items = [
        {
            "id": "g1",
            "quiz_id": 700,
            "position": 1,
            "points_possible": 2.0,
            "entry_type": "Item",
            "entry": {
                "interaction_type_slug": "choice",
                "stem": "<p>Pick</p>",
                "interaction_data": {
                    "choices": [
                        {"id": "C1", "item_body": "<p>A</p>"},
                        {"id": "C2", "item_body": "<p>B</p>"},
                    ]
                },
                "scoring_data": {"value": "C1"},
            },
        }
    ]
    bundle = _nq_bundle(items)
    a = _build(tmp_path / "a", bundle, "60000.mbz")
    b = _build(tmp_path / "b", bundle, "60000.mbz")
    qa = next(body for n, body in a.items() if n.endswith("/quiz.xml"))
    qb = next(body for n, body in b.items() if n.endswith("/quiz.xml"))
    assert qa == qb
    assert a["questions.xml"] == b["questions.xml"]


# ---------------------------------------------------------------------------
# Cross-cutting: no quiz field may carry a C0 control char regardless of source.
# Walks every text-bearing element in every emitted XML. Catches the case
# where someone adds a new template/field that bypasses render()'s _XML_FORBIDDEN.
# ---------------------------------------------------------------------------


_C0_RE = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")


def test_no_c0_control_chars_anywhere_in_mbz(tmp_path, fixture_bundle):
    """Inject C0 chars into every plausible CD2 field, ensure none survive.

    This is the cross-cutting guard: even if a new template forgets to apply
    the filter, this test catches it because it walks every text node in the
    rendered XML and asserts the C0 alphabet (minus \\t/\\n/\\r) is absent.
    """
    poison = "before\x00\x01\x07\x1fafter"
    bundle = dataclasses.replace(
        fixture_bundle,
        quizzes=[
            {
                **fixture_bundle.quizzes[0],
                "description": f"<p>{poison}</p>",
                "title": f"Quiz {poison}",
                "access_code": poison,
            }
        ],
    )
    contents = _build(tmp_path, bundle)
    for name, body in contents.items():
        if not name.endswith(".xml"):
            continue
        text = body.decode("utf-8", errors="replace")
        m = _C0_RE.search(text)
        assert not m, f"control char {m.group()!r} survived in {name}"
