from __future__ import annotations

from datetime import UTC

from lxml import etree

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.wxr import build_wxr

_WP = "http://wordpress.org/export/1.2/"
_CONTENT = "http://purl.org/rss/1.0/modules/content/"
_EXCERPT = "http://wordpress.org/export/1.2/excerpt/"
_DC = "http://purl.org/dc/elements/1.1/"


def _parse(xml: str) -> etree._Element:
    return etree.fromstring(xml.encode("utf-8"))


def _items(root: etree._Element) -> list[etree._Element]:
    return root.findall("channel/item")


def _wp_text(el: etree._Element, local: str) -> str | None:
    child = el.find(f"{{{_WP}}}{local}")
    return child.text if child is not None else None


# ---------------------------------------------------------------------------
# Well-formed XML and WXR envelope
# ---------------------------------------------------------------------------


def test_wxr_is_valid_xml(fixture_bundle):
    xml = build_wxr(fixture_bundle)
    # lxml parse raises if malformed
    _parse(xml)


def test_wxr_declaration(fixture_bundle):
    xml = build_wxr(fixture_bundle)
    assert xml.startswith("<?xml")
    assert "UTF-8" in xml


def test_wxr_rss_root(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    assert root.tag == "rss"
    assert root.get("version") == "2.0"


def test_wxr_version_element(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    ver = root.find(f"channel/{{{_WP}}}wxr_version")
    assert ver is not None and ver.text == "1.2"


def test_channel_title_is_course_name(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    title = root.find("channel/title")
    assert title is not None and title.text == "Intro to Whatever"


# ---------------------------------------------------------------------------
# Channel-level categories
# ---------------------------------------------------------------------------


def test_type_categories_present(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    cats = root.findall(f"channel/{{{_WP}}}category")
    nicenames = [c.findtext(f"{{{_WP}}}category_nicename") for c in cats]
    assert "canvas-pages" in nicenames
    assert "canvas-assignments" in nicenames
    assert "canvas-discussions" in nicenames
    assert "canvas-announcements" in nicenames
    assert "canvas-quizzes" in nicenames


def test_module_category_present(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    cats = root.findall(f"channel/{{{_WP}}}category")
    names = [c.findtext(f"{{{_WP}}}cat_name") for c in cats]
    assert "Week 1" in names


# ---------------------------------------------------------------------------
# Item counts and presence
# ---------------------------------------------------------------------------


def test_syllabus_item_present(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    slugs = [_wp_text(it, "post_name") for it in _items(root)]
    assert "syllabus" in slugs


def test_no_syllabus_item_when_empty():
    bundle = CourseBundle(course={"id": 1, "name": "C", "syllabus_body": ""})
    root = _parse(build_wxr(bundle))
    slugs = [_wp_text(it, "post_name") for it in _items(root)]
    assert "syllabus" not in slugs


def test_pages_become_items(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    items = _items(root)
    titles = [it.findtext("title") for it in items]
    assert "Welcome" in titles
    assert "Week 1 Reading" in titles


def test_assignments_become_items(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    titles = [it.findtext("title") for it in _items(root)]
    assert "First Essay" in titles


def test_discussions_become_items(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    titles = [it.findtext("title") for it in _items(root)]
    assert "Week 1 Discussion" in titles
    assert "Welcome announcement" in titles


def test_quizzes_become_items(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    titles = [it.findtext("title") for it in _items(root)]
    assert "Pop Quiz" in titles


# ---------------------------------------------------------------------------
# Post type classification
# ---------------------------------------------------------------------------


def test_pages_have_page_post_type(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        title = item.findtext("title") or ""
        if title == "Welcome":
            assert _wp_text(item, "post_type") == "page"


def test_assignments_have_post_type(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        if item.findtext("title") == "First Essay":
            assert _wp_text(item, "post_type") == "post"


def test_syllabus_has_page_post_type(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        if _wp_text(item, "post_name") == "syllabus":
            assert _wp_text(item, "post_type") == "page"


# ---------------------------------------------------------------------------
# Content and categories
# ---------------------------------------------------------------------------


def test_page_body_in_content_encoded(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        if item.findtext("title") == "Welcome":
            content = item.findtext(f"{{{_CONTENT}}}encoded")
            assert content is not None and "<p>Hi class!</p>" in content


def test_assignment_description_in_content(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        if item.findtext("title") == "First Essay":
            content = item.findtext(f"{{{_CONTENT}}}encoded")
            assert content is not None and "500 words" in content


def test_assignment_type_category(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        if item.findtext("title") == "First Essay":
            nicenames = [c.get("nicename") for c in item.findall("category")]
            assert "canvas-assignments" in nicenames


def test_announcement_type_category(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        if item.findtext("title") == "Welcome announcement":
            nicenames = [c.get("nicename") for c in item.findall("category")]
            assert "canvas-announcements" in nicenames


def test_module_category_on_item(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        if item.findtext("title") == "Welcome":
            nicenames = [c.get("nicename") for c in item.findall("category")]
            assert any("canvas-module" in n for n in nicenames)


# ---------------------------------------------------------------------------
# WXR metadata fields
# ---------------------------------------------------------------------------


def test_post_ids_are_unique(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    ids = [_wp_text(it, "post_id") for it in _items(root)]
    assert len(ids) == len(set(ids))


def test_status_is_publish(fixture_bundle):
    # Quiz answer-key companion posts are intentionally `private`; only the
    # student-facing posts are `publish`.
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        title = item.findtext("title") or ""
        if title.endswith("— Answer Key"):
            assert _wp_text(item, "status") == "private"
        else:
            assert _wp_text(item, "status") == "publish"


def test_comment_status_closed(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        assert _wp_text(item, "comment_status") == "closed"


def test_date_parsed_from_created_at(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        if item.findtext("title") == "Welcome":
            post_date = _wp_text(item, "post_date")
            assert post_date == "2026-01-15 00:00:00"


def test_date_parsed_from_datetime_object():
    from datetime import datetime

    bundle = CourseBundle(
        course={
            "id": 1,
            "name": "C",
            "syllabus_body": None,
            "start_at": datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC),
        },
        pages=[
            {
                "id": 1,
                "title": "X",
                "body": "",
                "url": "x",
                "created_at": datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC),
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    for item in _items(root):
        post_date = _wp_text(item, "post_date")
        assert post_date == "2026-03-01 12:00:00"


def test_fallback_date_when_no_created_at():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[{"id": 99, "title": "X", "body": "", "url": "x"}],
    )
    root = _parse(build_wxr(bundle))
    for item in _items(root):
        post_date = _wp_text(item, "post_date")
        assert post_date == "2000-01-01 00:00:00"


# ---------------------------------------------------------------------------
# Quiz rendering
# ---------------------------------------------------------------------------


def test_quiz_content_has_question_text(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        if item.findtext("title") == "Pop Quiz":
            content = item.findtext(f"{{{_CONTENT}}}encoded") or ""
            assert "2+2" in content
            assert "sky is blue" in content


def test_quiz_content_has_points(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        if item.findtext("title") == "Pop Quiz":
            content = item.findtext(f"{{{_CONTENT}}}encoded") or ""
            assert "<strong>Points:</strong> 4" in content


def test_quiz_no_questions():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[{"id": 9, "title": "Empty Quiz", "description": "", "points_possible": 0}],
    )
    root = _parse(build_wxr(bundle))
    for item in _items(root):
        if item.findtext("title") == "Empty Quiz":
            content = item.findtext(f"{{{_CONTENT}}}encoded") or ""
            assert "No questions" in content


# ---------------------------------------------------------------------------
# Empty bundle
# ---------------------------------------------------------------------------


def test_empty_bundle_produces_valid_wxr():
    bundle = CourseBundle(course={"id": 1, "name": "Empty Course", "syllabus_body": None})
    xml = build_wxr(bundle)
    root = _parse(xml)
    assert root.find("channel/title").text == "Empty Course"
    assert _items(root) == []


def test_control_chars_in_text_are_stripped():
    # NULs / control chars from Canvas data must not break the XML build.
    bundle = CourseBundle(
        course={"id": 1, "name": "Bad\x00Course\x07", "syllabus_body": None},
        modules=[{"id": 1, "name": "Mod\x00ule", "position": 1}],
        pages=[
            {
                "id": 1,
                "title": "Page\x01",
                "body": "<p>body\x00</p>",
                "url": "p",
                "workflow_state": "active",
                "published": True,
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    assert root.find("channel/title").text == "BadCourse"
    page = _find_item(root, "Page")
    assert page is not None
    assert "\x00" not in (page.findtext(f"{{{_CONTENT}}}encoded") or "")


# ---------------------------------------------------------------------------
# Status mapping (published vs unpublished)
# ---------------------------------------------------------------------------


def _find_item(root: etree._Element, title: str) -> etree._Element | None:
    for item in _items(root):
        if item.findtext("title") == title:
            return item
    return None


def test_unpublished_page_becomes_draft():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "Hidden",
                "body": "<p>secret</p>",
                "url": "hidden",
                "workflow_state": "unpublished",
                "published": False,
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    item = _find_item(root, "Hidden")
    assert item is not None and _wp_text(item, "status") == "draft"


def test_unpublished_assignment_becomes_draft():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        assignments=[
            {
                "id": 1,
                "title": "Draft Essay",
                "description": "wip",
                "workflow_state": "unpublished",
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    item = _find_item(root, "Draft Essay")
    assert item is not None and _wp_text(item, "status") == "draft"


def test_unpublished_quiz_becomes_draft():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 1,
                "title": "WIP Quiz",
                "description": "",
                "workflow_state": "unpublished",
                "published": False,
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    item = _find_item(root, "WIP Quiz")
    assert item is not None and _wp_text(item, "status") == "draft"


def test_published_items_remain_publish(fixture_bundle):
    # Same private-answer-key carve-out as test_status_is_publish above.
    root = _parse(build_wxr(fixture_bundle))
    for item in _items(root):
        title = item.findtext("title") or ""
        if title.endswith("— Answer Key"):
            assert _wp_text(item, "status") == "private"
        else:
            assert _wp_text(item, "status") == "publish"


# ---------------------------------------------------------------------------
# Date sourcing — prefers updated_at over created_at
# ---------------------------------------------------------------------------


def test_post_date_uses_updated_at_when_present():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "X",
                "body": "",
                "url": "x",
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-03-15T12:00:00Z",
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    item = _find_item(root, "X")
    assert item is not None
    assert _wp_text(item, "post_date") == "2026-03-15 12:00:00"


def test_post_date_falls_back_to_created_at():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "X",
                "body": "",
                "url": "x",
                "created_at": "2026-01-01T00:00:00Z",
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    item = _find_item(root, "X")
    assert item is not None
    assert _wp_text(item, "post_date") == "2026-01-01 00:00:00"


def test_announcement_post_date_prefers_posted_at_over_updated_at():
    # For an announcement, <pubDate>/<wp:post_date> is the publication date —
    # which is posted_at, not when an instructor last edited it.
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        discussions=[
            {
                "id": 600,
                "title": "Announce",
                "message": "",
                "is_announcement": True,
                "posted_at": "2026-01-15T08:00:00Z",
                "updated_at": "2026-03-15T12:00:00Z",
                "created_at": "2026-01-10T00:00:00Z",
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    item = _find_item(root, "Announce")
    assert item is not None
    assert _wp_text(item, "post_date") == "2026-01-15 08:00:00"


def test_discussion_post_date_falls_back_when_no_posted_at():
    # Regular discussion with no posted_at: falls through to updated_at.
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        discussions=[
            {
                "id": 700,
                "title": "Topic",
                "message": "",
                "updated_at": "2026-03-15T12:00:00Z",
                "created_at": "2026-01-01T00:00:00Z",
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    item = _find_item(root, "Topic")
    assert item is not None
    assert _wp_text(item, "post_date") == "2026-03-15 12:00:00"


# ---------------------------------------------------------------------------
# Metadata header blocks
# ---------------------------------------------------------------------------


def test_assignment_meta_renders_points_and_due_date(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    item = _find_item(root, "First Essay")
    assert item is not None
    content = item.findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<strong>Points:</strong> 10" in content
    assert "<strong>Due:</strong>" in content
    assert "Feb 15, 2026" in content
    assert "<strong>Submission types:</strong>" in content
    assert "online_text_entry" in content


def test_assignment_meta_skipped_when_no_metadata():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        assignments=[
            {
                "id": 1,
                "title": "Bare",
                "description": "<p>just text</p>",
                "workflow_state": "published",
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    item = _find_item(root, "Bare")
    content = item.findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "canvas-meta" not in content
    assert "<p>just text</p>" in content


def test_discussion_meta_includes_lock_at():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        discussions=[
            {
                "id": 1,
                "title": "Locked Disc",
                "message": "<p>discuss</p>",
                "lock_at": "2026-04-01T00:00:00Z",
                "workflow_state": "active",
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    item = _find_item(root, "Locked Disc")
    content = item.findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<strong>Locks:</strong>" in content
    assert "Apr 01, 2026" in content


def test_quiz_meta_includes_time_limit_and_attempts(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    item = _find_item(root, "Pop Quiz")
    content = item.findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<strong>Time limit:</strong> 30 min" in content
    assert "<strong>Attempts allowed:</strong> 2" in content
    assert "<strong>Shuffle answers:</strong> Yes" in content


# ---------------------------------------------------------------------------
# Quiz answer keys
# ---------------------------------------------------------------------------


def test_mcq_student_view_hides_correct_answer(fixture_bundle):
    # Student-facing post: no ✓ markers, no bolding, just plain choices.
    root = _parse(build_wxr(fixture_bundle))
    student = _find_item(root, "Pop Quiz")
    content = student.findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "✓" not in content
    assert "<strong>✓" not in content
    # All four answer choices still render as plain <li>.
    for choice in ("3", "4", "5"):
        assert f"<li>{choice}</li>" in content


def test_mcq_answer_key_marks_correct_answer(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    item = _find_item(root, "Pop Quiz — Answer Key")
    assert item is not None
    content = item.findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<strong>✓ 4</strong>" in content
    assert "<li>3</li>" in content


def test_multiple_answers_student_view_hides_all_correct(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    student = _find_item(root, "Pop Quiz")
    content = student.findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "✓" not in content


def test_multiple_answers_answer_key_marks_all_correct(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    item = _find_item(root, "Pop Quiz — Answer Key")
    content = item.findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<strong>✓ 2</strong>" in content
    assert "<strong>✓ 3</strong>" in content
    assert "<strong>✓ 5</strong>" in content
    assert "<li>4</li>" in content


def test_short_answer_lists_accepted():
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 7,
                "title": "SAQ",
                "description": "",
                "workflow_state": "available",
                "published": True,
            }
        ],
        quiz_questions=[
            {
                "id": 1,
                "quiz_id": 7,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "short_answer_question",
                        "question_text": "<p>Capital of France?</p>",
                        "points_possible": 1.0,
                        "answers": [
                            {"id": 1, "text": "Paris", "weight": 100},
                            {"id": 2, "text": "paris", "weight": 100},
                        ],
                    }
                ),
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    # Student post hides accepted-answer list.
    student = _find_item(root, "SAQ").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "Accepted answers" not in student
    assert "Paris" not in student
    # Answer-key companion has them.
    key = _find_item(root, "SAQ — Answer Key").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<strong>Accepted answers:</strong>" in key
    assert "Paris" in key


def test_fill_in_multiple_blanks_renders_correct():
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 7,
                "title": "FIB",
                "description": "",
                "workflow_state": "available",
                "published": True,
            }
        ],
        quiz_questions=[
            {
                "id": 1,
                "quiz_id": 7,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "fill_in_multiple_blanks_question",
                        "question_text": "<p>The [color] [shape].</p>",
                        "points_possible": 2.0,
                        "answers": [
                            {"id": 1, "text": "red", "blank_id": "color", "weight": 100},
                            {"id": 2, "text": "circle", "blank_id": "shape", "weight": 100},
                        ],
                    }
                ),
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    # Student post: blanks rendered as `[blank_id]: ___` placeholders, no
    # accepted values.
    student = _find_item(root, "FIB").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "[color]: ___" in student
    assert "[shape]: ___" in student
    assert "Correct" not in student
    assert "red" not in student
    assert "circle" not in student
    # Answer key has the accepted values.
    key = _find_item(root, "FIB — Answer Key").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<strong>Correct:</strong> red" in key
    assert "<strong>Correct:</strong> circle" in key


def test_multiple_dropdowns_shows_distractors():
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 7,
                "title": "DD",
                "description": "",
                "workflow_state": "available",
                "published": True,
            }
        ],
        quiz_questions=[
            {
                "id": 1,
                "quiz_id": 7,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "multiple_dropdowns_question",
                        "question_text": "<p>Pick [x].</p>",
                        "points_possible": 1.0,
                        "answers": [
                            {"id": 1, "text": "A", "blank_id": "x", "weight": 100},
                            {"id": 2, "text": "B", "blank_id": "x", "weight": 0},
                            {"id": 3, "text": "C", "blank_id": "x", "weight": 0},
                        ],
                    }
                ),
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    # Student post: pool of options visible (they ARE the dropdown), but no
    # "Correct" marker.
    student = _find_item(root, "DD").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "[x]:" in student and "A" in student and "B" in student and "C" in student
    assert "Correct" not in student
    assert "distractors" not in student
    # Answer key marks the correct option and lists distractors.
    key = _find_item(root, "DD — Answer Key").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<strong>Correct:</strong> A" in key
    assert "distractors: B, C" in key


def test_numerical_question_renders_answer():
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 7,
                "title": "Num",
                "description": "",
                "workflow_state": "available",
                "published": True,
            }
        ],
        quiz_questions=[
            {
                "id": 1,
                "quiz_id": 7,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "numerical_question",
                        "question_text": "<p>Pi to two places?</p>",
                        "points_possible": 1.0,
                        "answers": [
                            {
                                "id": 1,
                                "numerical_answer_type": "exact_answer",
                                "exact": 3.14,
                                "margin": 0.01,
                                "text": "3.14",
                                "weight": 100,
                            },
                        ],
                    }
                ),
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    # Student post: generic message, no numeric value leaked.
    student = _find_item(root, "Num").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "Numerical answer expected" in student
    assert "3.14" not in student
    # Answer key: exact answer + margin.
    key = _find_item(root, "Num — Answer Key").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<strong>Answer:</strong>" in key
    assert "3.14" in key
    assert "0.01" in key


def test_question_feedback_rendered():
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 7,
                "title": "Feedback",
                "description": "",
                "workflow_state": "available",
                "published": True,
            }
        ],
        quiz_questions=[
            {
                "id": 1,
                "quiz_id": 7,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "true_false_question",
                        "question_text": "<p>2+2=4?</p>",
                        "points_possible": 1.0,
                        "answers": [
                            {"id": 1, "text": "True", "weight": 100},
                            {"id": 2, "text": "False", "weight": 0},
                        ],
                        "correct_comments": "Nice work!",
                        "incorrect_comments": "Try again.",
                    }
                ),
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    # Student post: feedback is part of the answer key, not the prompt.
    student = _find_item(root, "Feedback").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "Nice work!" not in student
    assert "Try again." not in student
    # Answer key carries the feedback.
    key = _find_item(root, "Feedback — Answer Key").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "If correct" in key and "Nice work!" in key
    assert "If incorrect" in key and "Try again." in key


# ---------------------------------------------------------------------------
# Answer-key companion post + matching student-view rules
# ---------------------------------------------------------------------------


def test_every_quiz_emits_companion_answer_key_post(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    titles = {it.findtext("title") for it in _items(root)}
    for quiz_raw in fixture_bundle.quizzes:
        assert quiz_raw["title"] in titles
        assert f"{quiz_raw['title']} — Answer Key" in titles


def test_answer_key_post_is_private(fixture_bundle):
    root = _parse(build_wxr(fixture_bundle))
    key = _find_item(root, "Pop Quiz — Answer Key")
    assert key is not None
    assert _wp_text(key, "status") == "private"


def test_matching_student_view_separates_prompts_and_pool():
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 7,
                "title": "Match",
                "description": "",
                "workflow_state": "available",
                "published": True,
            }
        ],
        quiz_questions=[
            {
                "id": 1,
                "quiz_id": 7,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "matching_question",
                        "question_text": "<p>Match the pairs.</p>",
                        "points_possible": 1.0,
                        "answers": [
                            {"id": 1, "text": "Paris", "right": "France", "weight": 100},
                            {"id": 2, "text": "Berlin", "right": "Germany", "weight": 100},
                        ],
                    }
                ),
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    student = _find_item(root, "Match").findtext(f"{{{_CONTENT}}}encoded") or ""
    # No left→right pairing leaked.
    assert "<table>" not in student
    # Both prompts and both right-side options appear, but not paired.
    assert "Paris" in student and "Berlin" in student
    assert "France" in student and "Germany" in student
    # Answer-key view restores the table.
    key = _find_item(root, "Match — Answer Key").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<table>" in key


# ---------------------------------------------------------------------------
# Shadow assignments + link rewriting
# ---------------------------------------------------------------------------


def test_shadow_quiz_assignment_is_not_emitted_as_post():
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        assignments=[
            {"id": 4242, "title": "Midterm (gradebook)", "submission_types": "online_quiz"}
        ],
        quizzes=[
            {
                "id": 10,
                "title": "Midterm",
                "description": "",
                "assignment_id": 4242,
                "workflow_state": "available",
                "published": True,
            }
        ],
        quiz_questions=[
            {
                "id": 1,
                "quiz_id": 10,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "essay_question",
                        "question_text": "Discuss.",
                        "points_possible": 1.0,
                        "answers": [],
                    }
                ),
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    titles = {it.findtext("title") for it in _items(root)}
    assert "Midterm" in titles
    assert "Midterm (gradebook)" not in titles


def test_inline_link_to_shadow_assignment_rewrites_to_quiz_slug():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 11,
                "title": "Intro",
                "url": "intro",
                "body": '<a href="/courses/1/assignments/4242">Take the midterm</a>',
                "workflow_state": "active",
                "published": True,
            }
        ],
        assignments=[
            {"id": 4242, "title": "Midterm (gradebook)", "submission_types": "online_quiz"}
        ],
        quizzes=[
            {
                "id": 10,
                "title": "Midterm",
                "description": "",
                "assignment_id": 4242,
                "workflow_state": "available",
                "published": True,
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    intro = _find_item(root, "Intro").findtext(f"{{{_CONTENT}}}encoded") or ""
    # Rewritten to the quiz's slug-relative URL, NOT the shadow assignment's
    # original /assignments/{id} path.
    assert 'href="/midterm/"' in intro
    assert "/assignments/4242" not in intro


def test_inline_link_to_real_assignment_rewrites_to_slug():
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 11,
                "title": "Notes",
                "url": "notes",
                "body": '<a href="/courses/1/assignments/77">See HW1</a>',
                "workflow_state": "active",
                "published": True,
            }
        ],
        assignments=[{"id": 77, "title": "HW1", "submission_types": "online_text_entry"}],
    )
    root = _parse(build_wxr(bundle))
    notes = _find_item(root, "Notes").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert 'href="/hw1/"' in notes


def test_canvas_file_img_preserved_in_wxr():
    """The <img> survives the rewrite intact so downstream WordPress importers
    can resolve Canvas file URLs against the parallel imscc cartridge."""
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 11,
                "title": "Diagram",
                "url": "diagram",
                "body": (
                    '<img src="/courses/1/files/99" alt="Phase diagram"'
                    ' data-api-endpoint="https://example.com/api/v1/files/99"/>'
                ),
                "workflow_state": "active",
                "published": True,
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    body = _find_item(root, "Diagram").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "<img" in body
    assert 'src="/courses/1/files/99"' in body
    assert 'data-api-endpoint="https://example.com/api/v1/files/99"' in body
    assert "[image:" not in body


# ---------------------------------------------------------------------------
# Question banks
# ---------------------------------------------------------------------------


def _bank_bundle_wxr():
    import json

    return CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        assessment_question_banks=[{"id": 51, "title": "Algebra Bank", "workflow_state": "active"}],
        assessment_questions=[
            {
                "id": 511,
                "assessment_question_bank_id": 51,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "multiple_choice_question",
                        "question_text": "<p>Pick 4.</p>",
                        "points_possible": 1.0,
                        "answers": [
                            {"id": 1, "text": "3", "weight": 0},
                            {"id": 2, "text": "4", "weight": 100},
                        ],
                    }
                ),
            }
        ],
    )


def test_question_banks_become_private_pages():
    bundle = _bank_bundle_wxr()
    root = _parse(build_wxr(bundle))
    item = _find_item(root, "Algebra Bank")
    assert item is not None
    assert _wp_text(item, "post_type") == "page"
    assert _wp_text(item, "status") == "private"
    body = item.findtext(f"{{{_CONTENT}}}encoded") or ""
    # Banks are instructor content — correct answer marked.
    assert "Pick 4" in body
    assert "<strong>✓ 4</strong>" in body


def test_question_banks_category_present_when_banks_exist():
    bundle = _bank_bundle_wxr()
    root = _parse(build_wxr(bundle))
    cats = root.findall(".//{http://wordpress.org/export/1.2/}category")
    nicenames = {c.findtext("{http://wordpress.org/export/1.2/}category_nicename") for c in cats}
    assert "canvas-question-banks" in nicenames


def test_no_question_banks_category_when_no_banks(fixture_bundle):
    # The fixture has no question banks. The category term still appears in
    # the channel-level category list (it's a fixed term for the consumer's
    # taxonomy) but no item should be tagged with it.
    root = _parse(build_wxr(fixture_bundle))
    item_cats = [c.get("nicename") for item in _items(root) for c in item.findall("category")]
    assert "canvas-question-banks" not in item_cats


def test_quiz_with_random_group_renders_pick_count_placeholder_in_wxr():
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 70,
                "title": "Final",
                "description": "",
                "workflow_state": "available",
                "published": True,
            }
        ],
        quiz_groups=[
            {
                "id": 800,
                "quiz_id": 70,
                "assessment_question_bank_id": 51,
                "pick_count": 5,
                "position": 1,
            }
        ],
        assessment_question_banks=[{"id": 51, "title": "Final Pool", "workflow_state": "active"}],
        assessment_questions=[
            {
                "id": 511,
                "assessment_question_bank_id": 51,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "essay_question",
                        "question_text": "<p>Discuss.</p>",
                        "points_possible": 1.0,
                        "answers": [],
                    }
                ),
            }
        ],
    )
    root = _parse(build_wxr(bundle))
    body = _find_item(root, "Final").findtext(f"{{{_CONTENT}}}encoded") or ""
    assert "quiz-random-group" in body
    assert "5 random questions" in body
    assert "Final Pool" in body


# ---------------------------------------------------------------------------
# split_csv_or_json: handle every Canvas allowed_extensions / submission_types shape


def test_split_csv_or_json_handles_rails_yaml():
    """CD2 stores allowed_extensions as Rails YAML for some Canvas versions."""
    from canvas_export.emitters.wxr._format import split_csv_or_json

    assert split_csv_or_json("---\n- ipynb\n") == ["ipynb"]
    assert split_csv_or_json("---\n- ipynb\n- py\n") == ["ipynb", "py"]
    # Other shapes still work.
    assert split_csv_or_json(["pdf", "docx"]) == ["pdf", "docx"]
    assert split_csv_or_json('["pdf","docx"]') == ["pdf", "docx"]
    assert split_csv_or_json("pdf,docx") == ["pdf", "docx"]
    assert split_csv_or_json("{online_text_entry,online_upload}") == [
        "online_text_entry",
        "online_upload",
    ]
    assert split_csv_or_json(None) == []
    assert split_csv_or_json("") == []
