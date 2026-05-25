"""Postgres-vs-MySQL hazards in Moodle ``.mbz`` output.

Companion to ``test_moodle_name_truncation.py``. Both files exist because
Postgres-backed Moodle rejects classes of input that MySQL silently accepts;
the .mbz must survive the strict side.

Covered here:

* **XML 1.0 forbidden C0 control chars** — Postgres TEXT rejects ``\\x00``
  outright ("invalid byte sequence for encoding UTF8"); XML 1.0 itself
  forbids ``\\x00-\\x08``, ``\\x0B``, ``\\x0C``, ``\\x0E-\\x1F`` regardless
  of DB. Stripped at the ``render()`` boundary so every template gets it.

* **NUMBER(precision, scale) overflow** — Moodle XMLDB ``TYPE="number"
  LENGTH=P DECIMALS=S`` maps to Postgres ``NUMERIC(P, S)``, which permits at
  most ``P - S`` integer digits. ``grade_items.grademax`` is NUMBER(10, 5)
  → max 99999.99999; Canvas allows arbitrary ``points_possible``. Clamped
  via the ``| max_number(P, S)`` filter at the render boundary.
"""

from __future__ import annotations

import copy
import tarfile

from lxml import etree

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle import build_moodle_backup
from canvas_export.emitters.moodle._render import _max_int, _max_number, render
from canvas_export.package.moodle_writer import MoodleBackupWriter

# ---------- XML 1.0 forbidden control chars ----------


def test_render_strips_null_bytes():
    out = render(
        "activities/label.xml.j2",
        act=_FakeAct(title="hello\x00world"),
        intro="body\x00ok",
    )
    assert "\x00" not in out
    # Surrounding characters survive.
    assert "helloworld" in out
    assert "bodyok" in out


def test_render_strips_other_c0_controls():
    # \x01-\x08, \x0B, \x0C, \x0E-\x1F all forbidden by XML 1.0.
    bad = "\x01\x02\x03\x04\x05\x06\x07\x08\x0b\x0c\x0e\x0f\x1f"
    out = render(
        "activities/label.xml.j2",
        act=_FakeAct(title=f"start{bad}end"),
        intro="x",
    )
    assert "startend" in out
    for ch in bad:
        assert ch not in out


def test_render_preserves_tab_lf_cr():
    # \t, \n, \r are XML 1.0 valid and must NOT be stripped.
    out = render(
        "activities/label.xml.j2",
        act=_FakeAct(title="line1\nline2\tcol\rfin"),
        intro="x",
    )
    assert "\n" in out
    assert "\t" in out
    # \r is touchier — Jinja autoescape doesn't touch it, but it MUST survive
    # the control-char filter. (Whether the .mbz consumer normalises it
    # later is not our concern.)
    assert "\r" in out


def test_render_is_lxml_parseable_after_strip():
    """If the strip works, the resulting bytes parse as XML."""
    out = render(
        "activities/label.xml.j2",
        act=_FakeAct(title="ok\x00\x01title"),
        intro="<h3>body</h3>",
    )
    # Would raise XMLSyntaxError on any unstripped \x00 / \x01.
    root = etree.fromstring(out.encode())
    assert root.tag == "activity"


def test_end_to_end_backup_with_null_bytes_in_canvas_html(tmp_path, fixture_bundle):
    """Inject \\x00 into every HTML-bearing Canvas field; restore-safe output."""
    bundle = copy.deepcopy(fixture_bundle)
    bundle.course["syllabus_body"] = "<p>read the\x00book</p>"
    for p in bundle.pages:
        p["body"] = "<p>page\x00body</p>"
    for a in bundle.assignments:
        a["description"] = "<p>write\x00500 words</p>"
    for q in bundle.quizzes:
        q["description"] = "<p>quiz\x00intro</p>"
    for d in bundle.discussions:
        d["message"] = "<p>discuss\x00please</p>"

    contents = _build(tmp_path, bundle)

    # Every XML file must be parseable AND contain no \x00.
    for name, body in contents.items():
        if not name.endswith(".xml"):
            continue
        assert b"\x00" not in body, f"{name}: \\x00 leaked through"
        etree.fromstring(body)  # would raise XMLSyntaxError on any C0 stray


# ---------- max_number filter ----------


def test_max_number_formats_small_values_exactly():
    assert _max_number(10.0, 10, 5) == "10.00000"
    assert _max_number(0, 12, 7) == "0.0000000"
    assert _max_number(1.5, 10, 5) == "1.50000"


def test_max_number_clamps_at_pg_numeric_boundary():
    # NUMERIC(10, 5): max 99999.99999.
    assert _max_number(100000.0, 10, 5) == "99999.99999"
    assert _max_number(1_000_000.0, 10, 5) == "99999.99999"


def test_max_number_clamps_negative_overflow():
    assert _max_number(-100000.0, 10, 5) == "-99999.99999"


def test_max_number_handles_none():
    assert _max_number(None, 10, 5) == "0.00000"


def test_max_number_handles_string_input():
    assert _max_number("42.5", 10, 5) == "42.50000"


def test_max_number_respects_different_scales():
    # NUMBER(12, 7) used for question.defaultmark, quiz_slots.maxmark.
    assert _max_number(100000.0, 12, 7) == "99999.9999999"


def test_grademax_clamped_in_gradebook_xml(tmp_path, fixture_bundle):
    """End-to-end: a Canvas assignment with points_possible > 99999.99999
    must produce a grademax that fits NUMERIC(10, 5)."""
    bundle = copy.deepcopy(fixture_bundle)
    for a in bundle.assignments:
        a["points_possible"] = 1_000_000.0

    contents = _build(tmp_path, bundle)

    # Every assignment grades.xml must have a clamped grademax.
    grades_paths = [n for n in contents if n.endswith("/grades.xml")]
    assert grades_paths, "expected at least one grades.xml"
    for path in grades_paths:
        root = etree.fromstring(contents[path])
        for grademax in root.iter("grademax"):
            assert float(grademax.text) <= 99999.99999, (
                f"{path}: <grademax>={grademax.text} would overflow NUMERIC(10,5)"
            )


# ---------- max_int filter ----------


def test_max_int_rounds_floats_to_nearest_integer():
    assert _max_int(1.0, 10) == 1
    assert _max_int(1.4, 10) == 1
    assert _max_int(1.6, 10) == 2
    assert _max_int(0.5, 10) == 0  # banker's rounding (Python round)


def test_max_int_clamps_to_moodle_length_digits():
    # LENGTH=10 → max 9_999_999_999
    assert _max_int(10**10, 10) == 9_999_999_999
    assert _max_int(-(10**10), 10) == -9_999_999_999


def test_max_int_handles_none_and_empty():
    assert _max_int(None, 10) == 0
    assert _max_int("", 10) == 0


def test_max_int_accepts_string_and_decimal():
    from decimal import Decimal

    assert _max_int("42.0", 10) == 42
    assert _max_int(Decimal("1.00000"), 10) == 1


def test_forum_grade_forum_renders_as_plain_integer(tmp_path, fixture_bundle):
    """mod_forum.grade_forum is INT(10); rendering '1.00000' breaks Postgres
    restore. Regression for the bug we hit on course 184917."""
    contents = _build(tmp_path, fixture_bundle)
    forum_paths = [n for n in contents if n.endswith("/forum.xml")]
    assert forum_paths, "expected at least one forum.xml"
    for path in forum_paths:
        root = etree.fromstring(contents[path])
        grade_forum = root.find("forum").findtext("grade_forum")
        assert grade_forum is not None
        # Must be parseable as int (no decimal point).
        assert "." not in grade_forum, (
            f"{path}: <grade_forum>={grade_forum!r} would fail bigint cast"
        )
        int(grade_forum)


def test_quiz_grade_and_sumgrades_clamped(tmp_path, fixture_bundle):
    bundle = copy.deepcopy(fixture_bundle)
    for q in bundle.quizzes:
        q["points_possible"] = 500_000.0

    contents = _build(tmp_path, bundle)

    quiz_paths = [n for n in contents if n.endswith("/quiz.xml")]
    assert quiz_paths
    for path in quiz_paths:
        root = etree.fromstring(contents[path])
        quiz = root.find("quiz")
        assert float(quiz.findtext("grade")) <= 99999.99999
        assert float(quiz.findtext("sumgrades")) <= 99999.99999


# ---------- helpers ----------


class _FakeAct:
    def __init__(self, title: str):
        self.title = title
        self.instanceid = 1
        self.cmid = 1
        self.contextid = 1


def _build(tmp_path, bundle: CourseBundle) -> dict[str, bytes]:
    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, bundle, filename="101.mbz")
    out: dict[str, bytes] = {}
    with tarfile.open(target, "r:gz") as tf:
        for m in tf.getmembers():
            if m.isfile():
                out[m.name] = tf.extractfile(m).read()
    return out
