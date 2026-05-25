"""Bound every Moodle XML field backed by a Postgres ``CHAR(<=255)`` column.

Moodle on Postgres rejects oversize inserts hard ("value too long for type
character varying(255)" at ``pgsql_native_moodle_database.php:1148``); MySQL
silently truncates. The fix is the ``max_chars`` Jinja filter, applied at the
template render boundary so plan-time values still carry the full original
text for use in TEXT-typed fields (e.g., ``mod_label``'s ``<intro>``).

Tests come in two layers:

* Filter unit tests — exercise ``_max_chars`` directly.
* End-to-end — mutate the fixture to inject 300-char Canvas titles for every
  activity type and section, build a full ``.mbz``, walk every ``<name>`` and
  ``<itemname>`` and assert ``len <= 255``.
"""

from __future__ import annotations

import copy
import logging
import tarfile
from types import SimpleNamespace

from lxml import etree

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle import build_moodle_backup
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._render import _max_chars, render
from canvas_export.emitters.moodle.qbank.mapping import _render_match
from canvas_export.model.question_data import Answer, QuestionData
from canvas_export.package.moodle_writer import MoodleBackupWriter

# ---------- _max_chars filter ----------


def test_max_chars_passes_short_strings_unchanged():
    assert _max_chars("hello") == "hello"


def test_max_chars_passes_exactly_n_unchanged():
    s = "x" * 255
    assert _max_chars(s) == s
    assert len(_max_chars(s)) == 255


def test_max_chars_truncates_over_n():
    s = "x" * 400
    out = _max_chars(s)
    assert len(out) == 255
    assert out == "x" * 255


def test_max_chars_respects_custom_n():
    assert len(_max_chars("x" * 200, 80)) == 80


def test_max_chars_handles_none():
    assert _max_chars(None) == ""


def test_max_chars_coerces_non_strings():
    assert _max_chars(12345) == "12345"


def test_max_chars_counts_characters_not_bytes():
    # Moodle VARCHAR(255) limits characters, not bytes — multibyte must
    # not double-count or we'd truncate prematurely.
    s = "é" * 255
    assert _max_chars(s) == s
    assert len(_max_chars(s)) == 255


# ---------- Template-level wiring: filter is registered ----------


def test_filter_is_registered_in_jinja_env():
    rendered = render(
        "activities/label.xml.j2",
        act=_FakeAct(title="x" * 400),
        intro="<h3>full intro</h3>",
    )
    name = etree.fromstring(rendered.encode()).find(".//name").text
    assert len(name) == 255


# ---------- End-to-end: build the .mbz and walk every name ----------


def test_no_name_or_itemname_exceeds_255_in_full_backup(tmp_path, fixture_bundle):
    """Inject 300-char titles into every Canvas object the planner sees,
    build the backup, and check every Moodle XML name field is bounded."""

    long_title = "A" * 300

    bundle = _bundle_with_long_titles(fixture_bundle, long_title)

    contents = _build(tmp_path, bundle)

    # All activity <name> elements (page, assign, quiz, forum, url, resource, label).
    activity_xmls = [
        (path, body)
        for path, body in contents.items()
        if path.startswith("activities/") and path.endswith(".xml")
        and not path.endswith(("/inforef.xml", "/module.xml", "/grades.xml",
                               "/grading.xml", "/roles.xml", "/comments.xml",
                               "/calendar.xml", "/completion.xml", "/filters.xml"))
    ]
    assert activity_xmls, "no activity XML found in the backup"

    for path, body in activity_xmls:
        root = etree.fromstring(body)
        name = root.find(".//name")
        if name is None or name.text is None:
            continue
        assert len(name.text) <= 255, f"{path}: <name> is {len(name.text)} chars"

    # mod_label specifically: <intro> keeps the FULL text — only <name> shrinks.
    label_path, label_body = next(
        (p, b) for p, b in contents.items() if p.endswith("/label.xml")
    )
    label = etree.fromstring(label_body).find("label")
    assert len(label.findtext("name")) == 255
    assert long_title in label.findtext("intro"), (
        f"{label_path}: full subheader title must survive in <intro>"
    )

    # course_sections.name
    for path, body in contents.items():
        if not path.endswith("/section.xml"):
            continue
        root = etree.fromstring(body)
        name = root.findtext("name") or ""
        assert len(name) <= 255, f"{path}: section <name> is {len(name)} chars"

    # grade_items.itemname
    for path, body in contents.items():
        if not path.endswith("/grades.xml"):
            continue
        for itemname in etree.fromstring(body).iter("itemname"):
            text = itemname.text or ""
            assert len(text) <= 255, f"{path}: <itemname> is {len(text)} chars"

    # question_categories.name
    if "questions.xml" in contents:
        root = etree.fromstring(contents["questions.xml"])
        for cat_name in root.iter("name"):
            # Only the question_category <name> children of <question_category>
            # are subject to 255 — question <name> (parent = <question>) is
            # capped at 80 by _question_name(). Both <=255, so a single check works.
            text = cat_name.text or ""
            assert len(text) <= 255, f"questions.xml: <name>={len(text)} chars"


def test_question_name_still_capped_at_80(tmp_path, fixture_bundle):
    """Regression guard: ``_question_name()``'s 80-char cap is unchanged."""

    long_qt = "Q" * 500
    bundle = copy.deepcopy(fixture_bundle)
    # Patch every quiz question to have an over-long question_text.
    import json
    for q in bundle.quiz_questions:
        qd = json.loads(q["question_data"])
        qd["question_text"] = f"<p>{long_qt}</p>"
        q["question_data"] = json.dumps(qd)

    contents = _build(tmp_path, bundle)
    root = etree.fromstring(contents["questions.xml"])
    question_names = [
        q.findtext("name")
        for q in root.iter("question")
        if q.findtext("name") is not None
    ]
    assert question_names, "fixture should produce at least one question"
    for name in question_names:
        assert len(name) <= 80, f"question <name> is {len(name)} chars; cap is 80"


# ---------- helpers ----------


class _FakeAct:
    """Stand-in for ``ActivityRef`` — labels.xml.j2 only reads ``.title``."""

    def __init__(self, title: str):
        self.title = title
        self.instanceid = 1
        self.cmid = 1
        self.contextid = 1


# ---------- course/course.xml.j2: shortname, fullname, idnumber ----------


def _render_course(*, shortname: str, fullname: str, idnumber: str) -> bytes:
    """Render ``course/course.xml.j2`` with the minimum context."""
    return render(
        "course/course.xml.j2",
        refs=SimpleNamespace(courseid=1, course_ctxid=1),
        shortname=shortname,
        fullname=fullname,
        idnumber=idnumber,
        summary="",
        startdate=0,
        enddate=0,
        numsections=0,
    ).encode()


def test_course_xml_clips_shortname_to_255():
    body = _render_course(shortname="x" * 400, fullname="y", idnumber="z")
    shortname = etree.fromstring(body).findtext("shortname") or ""
    assert len(shortname) == 255


def test_course_xml_clips_fullname_to_254():
    # Note 254, not 255 — course.fullname is the one off-by-one in Moodle core.
    body = _render_course(shortname="x", fullname="y" * 400, idnumber="z")
    fullname = etree.fromstring(body).findtext("fullname") or ""
    assert len(fullname) == 254


def test_course_xml_clips_idnumber_to_100():
    # course.idnumber is CHAR(100) — tightest cap. Canvas sis_source_id is
    # institution-controlled and can be a long composite key.
    body = _render_course(shortname="x", fullname="y", idnumber="z" * 400)
    idnumber = etree.fromstring(body).findtext("idnumber") or ""
    assert len(idnumber) == 100


def test_course_xml_passes_short_values_through_untouched():
    body = _render_course(shortname="CS-101", fullname="Intro to CS", idnumber="SIS-42")
    root = etree.fromstring(body)
    assert root.findtext("shortname") == "CS-101"
    assert root.findtext("fullname") == "Intro to CS"
    assert root.findtext("idnumber") == "SIS-42"


# ---------- qbank/match.xml.j2: subquestion answertext ----------


def test_match_subquestion_answertext_clipped_to_255():
    body = render(
        "qbank/match.xml.j2",
        instance_id=1,
        subquestions=[
            {"id": 1, "question_text": "left", "answer_text": "x" * 400},
        ],
        correct_feedback="",
        partially_correct_feedback="",
        incorrect_feedback="",
    ).encode()
    answertext = etree.fromstring(body).findtext(".//answertext") or ""
    assert len(answertext) == 255


# ---------- _render_match: clip-and-warn ----------


def _qd_with_match_answer(right_text: str) -> QuestionData:
    return QuestionData(
        question_type="matching_question",
        question_text="",
        points_possible=1.0,
        answers=[Answer(id="a1", text="left side", right=right_text, weight=100.0)],
    )


def test_render_match_warns_when_subanswer_too_long(caplog):
    qd = _qd_with_match_answer("x" * 400)
    with caplog.at_level(logging.WARNING, logger="canvas_export.emitters.moodle.qbank.mapping"):
        _render_match(qd, instance_id=1, ids=MoodleIdAllocator(), qid="Q-7")
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings, "expected a warning for over-255 match subanswer"
    msg = warnings[0].getMessage()
    assert "Q-7" in msg
    assert "255" in msg
    assert "400" in msg


def test_render_match_no_warning_for_short_subanswer(caplog):
    qd = _qd_with_match_answer("short")
    with caplog.at_level(logging.WARNING, logger="canvas_export.emitters.moodle.qbank.mapping"):
        _render_match(qd, instance_id=1, ids=MoodleIdAllocator(), qid="Q-7")
    assert not [r for r in caplog.records if r.levelno == logging.WARNING]


# ---------- questions.xml.j2: defense-in-depth on <question><name> ----------


def test_question_name_template_clips_to_255():
    """``_question_name()`` already clips to 80 — this guards the template
    independently so a future refactor can't silently regress."""
    body = render(
        "questions.xml.j2",
        categories=[
            {
                "id": 1,
                "name": "Cat",
                "contextid": 1,
                "contextlevel": 50,
                "contextinstanceid": 1,
                "info": "",
                "parent": 0,
                "questions": [
                    {
                        "qbe_id": 1,
                        "version_id": 1,
                        "qid": 1,
                        "parent": 0,
                        "name": "x" * 400,
                        "questiontext": "",
                        "default_mark": 1,
                        "qtype": "description",
                        "plugin_xml": "",
                    },
                ],
            },
        ],
    ).encode()
    # The first <name> is the category; the second is the question — that's
    # the one we care about. Use an XPath to grab it directly.
    root = etree.fromstring(body)
    question_name = root.find(".//question/name").text or ""
    assert len(question_name) == 255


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


def _bundle_with_long_titles(bundle: CourseBundle, long: str) -> CourseBundle:
    """Deep-copy the fixture and overwrite every title-bearing field."""
    b = copy.deepcopy(bundle)
    for p in b.pages:
        p["title"] = long
    for a in b.assignments:
        a["title"] = long
    for q in b.quizzes:
        q["title"] = long
    for d in b.discussions:
        d["title"] = long
    for m in b.modules:
        m["name"] = long
    for mi in b.module_items:
        mi["title"] = long
    return b
