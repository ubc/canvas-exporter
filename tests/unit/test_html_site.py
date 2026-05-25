from __future__ import annotations

import pytest

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.html_site import build_html_site
from canvas_export.package.writer import ZipWriter

# ---------------------------------------------------------------------------
# ZipWriter base
# ---------------------------------------------------------------------------


def test_zip_writer_alphabetical_order(tmp_path):
    with ZipWriter(tmp_path / "out.zip") as w:
        w.write_text("z.html", "z")
        w.write_text("a.html", "a")
        w.write_text("m.html", "m")
        assert w.files() == ["a.html", "m.html", "z.html"]


def test_zip_writer_rejects_duplicates(tmp_path):
    with pytest.raises(ValueError, match="duplicate"), ZipWriter(tmp_path / "out.zip") as w:
        w.write_text("a.html", "first")
        w.write_text("a.html", "second")


def test_zip_writer_produces_file(tmp_path):
    dest = tmp_path / "out.zip"
    with ZipWriter(dest) as w:
        w.write_text("hello.html", "<p>hi</p>")
    assert dest.exists()
    assert dest.stat().st_size > 0


# ---------------------------------------------------------------------------
# build_html_site — output structure
# ---------------------------------------------------------------------------


def test_html_site_expected_files(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        files = w.files()

    assert "style.css" in files
    assert "index.html" in files
    assert "syllabus.html" in files
    assert any(f.startswith("pages/") for f in files)
    assert any(f.startswith("assignments/") for f in files)
    assert any(f.startswith("discussions/") for f in files)
    assert any(f.startswith("quizzes/") for f in files)


def test_html_site_no_syllabus_when_empty(tmp_path):
    bundle = CourseBundle(course={"id": 1, "name": "C", "syllabus_body": ""})
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        assert "syllabus.html" not in w._buffer
        assert "syllabus.html" not in w._buffer["index.html"]


# ---------------------------------------------------------------------------
# build_html_site — index content
# ---------------------------------------------------------------------------


def test_index_contains_module_name(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    assert "Week 1" in index


def test_index_links_to_page(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    assert 'href="pages/welcome.html"' in index
    assert "Welcome" in index


def test_index_links_to_assignment(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    assert "First Essay" in index
    assert "assignments/" in index


def test_index_links_to_quiz(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    assert "Pop Quiz" in index
    assert "quizzes/" in index


def test_index_links_to_discussion(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    assert "Week 1 Discussion" in index
    assert "discussions/" in index


def test_index_subheader_no_link(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    # SubHeader items have no href; they appear as plain text
    assert "Optional readings below" in index
    assert 'href="None"' not in index


def test_index_syllabus_link_present(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    assert 'href="syllabus.html"' in index


# ---------------------------------------------------------------------------
# build_html_site — page content
# ---------------------------------------------------------------------------


def test_page_body_preserved(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        page = w._buffer["pages/welcome.html"]
    assert "<p>Hi class!</p>" in page


def test_page_title_escaped(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[{"id": 1, "title": "<XSS>", "body": "<p>ok</p>", "url": "xss"}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        content = w._buffer["pages/xss.html"]
    assert "<title>&lt;XSS&gt;</title>" in content


def test_page_bom_stripped(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[{"id": 1, "title": "T", "body": "﻿<p>x</p>", "url": "t"}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        content = w._buffer["pages/t.html"]
    assert "﻿" not in content


# ---------------------------------------------------------------------------
# build_html_site — quiz rendering
# ---------------------------------------------------------------------------


def test_quiz_question_type_label(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        quiz_files = [k for k in w._buffer if k.startswith("quizzes/")]
    assert len(quiz_files) == 1
    content = w._buffer[quiz_files[0]]
    assert "Multiple Choice" in content
    assert "True / False" in content
    assert "Multiple Answers" in content
    assert "Essay" in content


def test_quiz_question_text_present(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        quiz_files = [k for k in w._buffer if k.startswith("quizzes/")]
    content = w._buffer[quiz_files[0]]
    assert "What&#x27;s 2+2?" in content or "2+2" in content
    assert "sky is blue" in content


def test_quiz_points_in_body(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        quiz_files = [k for k in w._buffer if k.startswith("quizzes/")]
    content = w._buffer[quiz_files[0]]
    assert "4.0" in content
    assert "Time limit" in content


# ---------------------------------------------------------------------------
# build_html_site — module index handles ExternalUrl / ExternalTool
# ---------------------------------------------------------------------------


def test_index_external_url_module_item_links_to_url(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        modules=[{"id": 10, "name": "M", "position": 1, "workflow_state": "active"}],
        module_items=[
            {
                "id": 100,
                "context_module_id": 10,
                "content_type": "ExternalUrl",
                "content_id": None,
                "title": "AI Disclosure Framework",
                "position": 1,
                "url": "https://example.com/aid",
                "workflow_state": "active",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    assert 'href="https://example.com/aid"' in index
    assert 'target="_blank"' in index
    assert "AI Disclosure Framework" in index


def test_index_external_tool_module_item_links_to_url(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        modules=[{"id": 10, "name": "M", "position": 1, "workflow_state": "active"}],
        module_items=[
            {
                "id": 100,
                "context_module_id": 10,
                "content_type": "ContextExternalTool",
                "content_id": None,
                "title": "LTI Tool",
                "position": 1,
                "url": "https://lti.example.com/launch",
                "workflow_state": "active",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    assert 'href="https://lti.example.com/launch"' in index
    assert "LTI Tool" in index


def test_index_external_url_without_url_falls_back_to_label(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        modules=[{"id": 10, "name": "M", "position": 1, "workflow_state": "active"}],
        module_items=[
            {
                "id": 100,
                "context_module_id": 10,
                "content_type": "ExternalUrl",
                "content_id": None,
                "title": "Broken link",
                "position": 1,
                "url": None,
                "workflow_state": "active",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    assert 'class="item-label">Broken link' in index


# ---------------------------------------------------------------------------
# build_html_site — inline body link rewriting
# ---------------------------------------------------------------------------


def test_inline_link_to_page_rewritten(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {"id": 1, "title": "Target", "url": "target", "body": "<p>x</p>"},
            {
                "id": 2,
                "title": "Source",
                "url": "source",
                "body": '<p>See <a href="/courses/42/pages/target">target</a>.</p>',
            },
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        source = w._buffer["pages/source.html"]
    assert 'href="../pages/target.html"' in source
    assert "/courses/42/pages/target" not in source


def test_inline_link_to_assignment_rewritten(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<a href="/courses/42/assignments/77">Essay</a>',
            }
        ],
        assignments=[{"id": 77, "title": "First Essay", "description": ""}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'href="../assignments/first-essay.html"' in page


def test_inline_link_to_quiz_rewritten(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<a href="/courses/42/quizzes/55?wrap=1">Quiz</a>',
            }
        ],
        quizzes=[{"id": 55, "title": "Pop Quiz", "description": ""}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'href="../quizzes/pop-quiz.html"' in page


def test_inline_link_to_module_retained(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<p>Go to <a href="/courses/42/modules/99">Module 1</a>.</p>',
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'href="/courses/42/modules/99"' in page
    assert "Module 1" in page


def test_inline_link_to_file_retained(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<a href="/courses/42/files/123/preview">handout.pdf</a>',
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'href="/courses/42/files/123/preview"' in page
    assert "handout.pdf" in page


def test_inline_link_to_other_course_retained(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<a href="/courses/99/pages/foo">Foo</a>',
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'href="/courses/99/pages/foo"' in page
    assert "Foo" in page


def test_inline_link_to_unknown_page_retained(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<a href="/courses/42/pages/missing">Missing</a>',
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'href="/courses/42/pages/missing"' in page
    assert "Missing" in page


def test_inline_link_to_external_url_preserved(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<a href="https://example.com/x">ext</a>',
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'href="https://example.com/x"' in page


# ---------------------------------------------------------------------------
# build_html_site — image embed placeholder
# ---------------------------------------------------------------------------


def test_inline_image_to_canvas_file_replaced(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<p><img src="/courses/42/files/9/preview" alt="diagram.png"/></p>',
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert "<em>[image: diagram.png]</em>" in page
    assert "/courses/42/files/" not in page


def test_inline_image_without_alt_falls_back(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<img src="/courses/42/files/9/preview">',
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert "<em>[image: image]</em>" in page


def test_inline_image_cross_course_replaced(tmp_path):
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<img src="/courses/99/files/5/preview" alt="x.png"/>',
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert "/courses/99/files/" not in page
    assert "<em>[image: x.png]</em>" in page


# ---------------------------------------------------------------------------
# build_html_site — index Announcements + Other Content sections
# ---------------------------------------------------------------------------


def test_index_lists_announcements_section(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        discussions=[
            {
                "id": 600,
                "title": "Welcome announcement",
                "message": "<p>hi</p>",
                "is_announcement": True,
                "posted_at": "2026-01-15T08:00:00Z",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    assert "<h2>Announcements</h2>" in index
    assert 'href="discussions/welcome-announcement.html"' in index


def test_index_lists_typed_sections(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[{"id": 10, "title": "Lonely Page", "url": "lonely-page", "body": ""}],
        assignments=[{"id": 20, "title": "Lonely Essay", "description": ""}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    # Standalone content goes into per-type sections, not one "Other" bucket.
    assert "<h2>Other Content</h2>" not in index
    assert "<h2>Pages</h2>" in index
    assert "<h2>Assignments</h2>" in index
    assert 'href="pages/lonely-page.html"' in index
    assert 'href="assignments/lonely-essay.html"' in index


def test_index_pages_section_skips_module_referenced_pages(tmp_path, fixture_bundle):
    # fixture_bundle: "Welcome" page is in a module; "Week 1 Reading" is not.
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    pages_section = index.split("<h2>Pages</h2>", 1)[1].split("</div>", 1)[0]
    assert "Week 1 Reading" in pages_section
    assert 'href="pages/welcome.html"' not in pages_section


def test_index_assignments_section_skips_shadow_assignments(tmp_path):
    # Quiz auto-creates a shadow assignment with submission_types=online_quiz.
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        assignments=[
            {
                "id": 20,
                "title": "Pop Quiz",
                "description": "",
                "submission_types": "online_quiz",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    # No real assignments left after dropping the shadow → no Assignments
    # section emitted.
    assert "<h2>Assignments</h2>" not in index


# ---------------------------------------------------------------------------
# build_html_site — assignment + quiz metadata panels
# ---------------------------------------------------------------------------


def test_assignment_meta_renders_due_and_points(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        assignments=[
            {
                "id": 5,
                "title": "Essay",
                "description": "<p>body</p>",
                "points_possible": 10.0,
                "due_at": "2026-02-15T23:59:00Z",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["assignments/essay.html"]
    assert 'class="meta-box"' in page
    assert "<strong>Points:</strong> 10.0" in page
    assert "<strong>Due:</strong>" in page
    assert "Feb" in page and "2026" in page


def test_assignment_meta_omits_empty_fields(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        assignments=[
            {
                "id": 5,
                "title": "Essay",
                "description": "<p>body</p>",
                "points_possible": 5.0,
                "due_at": None,
                "unlock_at": None,
                "lock_at": None,
                "submission_types": None,
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["assignments/essay.html"]
    assert "<strong>Due:</strong>" not in page
    assert "<strong>Available from:</strong>" not in page
    assert "<strong>Submission types:</strong>" not in page


def test_assignment_meta_humanizes_submission_types(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        assignments=[
            {
                "id": 5,
                "title": "Essay",
                "description": "",
                "submission_types": "online_text_entry,online_upload",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["assignments/essay.html"]
    assert "Online text entry, File upload" in page


def test_quiz_meta_includes_attempts_and_scoring(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 7,
                "title": "Pop Quiz",
                "description": "",
                "points_possible": 4.0,
                "time_limit": 30,
                "allowed_attempts": 2,
                "scoring_policy": "keep_highest",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["quizzes/pop-quiz.html"]
    assert "<strong>Allowed attempts:</strong> 2" in page
    assert "<strong>Scoring policy:</strong> Keep highest" in page
    assert "<strong>Time limit:</strong> 30 min" in page


def test_quiz_meta_unlimited_attempts(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 7,
                "title": "Pop Quiz",
                "description": "",
                "points_possible": 4.0,
                "allowed_attempts": -1,
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["quizzes/pop-quiz.html"]
    assert "<strong>Allowed attempts:</strong> Unlimited" in page


# ---------------------------------------------------------------------------
# build_html_site — quiz answer keys (instructor view)
# ---------------------------------------------------------------------------


def test_quiz_answers_page_emitted(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        files = w.files()
    assert any(f.startswith("quiz-answers/") for f in files)
    page = w._buffer["quiz-answers/pop-quiz.html"]
    assert "Answer key" in page  # admin banner
    assert "Pop Quiz" in page


def test_quiz_student_view_does_not_mark_correct(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        student = w._buffer["quizzes/pop-quiz.html"]
    assert "answer-correct" not in student


def test_quiz_answer_key_marks_correct_choice(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        page = w._buffer["quiz-answers/pop-quiz.html"]
    assert 'class="answer-correct">4<' in page  # correct multiple-choice
    assert 'class="answer-correct">True<' in page  # correct true/false


def test_quiz_answer_key_marks_all_correct_for_multiple_answers(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        page = w._buffer["quiz-answers/pop-quiz.html"]
    # The "Pick the prime numbers" question has 2, 3, 5 correct; 4 incorrect.
    assert page.count('class="answer-correct"') >= 5  # 1 mc + 1 t/f + 3 multi-answer


def test_quiz_answer_key_short_answer_lists_accepted(tmp_path):
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[{"id": 7, "title": "Q", "description": "", "points_possible": 1.0}],
        quiz_questions=[
            {
                "id": 1,
                "quiz_id": 7,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "short_answer_question",
                        "question_text": "Capital of France?",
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
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["quiz-answers/q.html"]
    assert "Accepted:" in page
    assert "Paris" in page
    assert "paris" in page


def test_quiz_answer_key_renders_per_question_feedback(tmp_path):
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[{"id": 7, "title": "Q", "description": "", "points_possible": 1.0}],
        quiz_questions=[
            {
                "id": 1,
                "quiz_id": 7,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "multiple_choice_question",
                        "question_text": "?",
                        "points_possible": 1.0,
                        "answers": [{"id": 1, "text": "a", "weight": 100}],
                        "correct_comments": "Nice job!",
                        "incorrect_comments": "Review chapter 3.",
                    }
                ),
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["quiz-answers/q.html"]
    assert "Nice job!" in page
    assert "Review chapter 3." in page


def test_quiz_answer_key_renders_per_answer_feedback(tmp_path):
    import json

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[{"id": 7, "title": "Q", "description": "", "points_possible": 1.0}],
        quiz_questions=[
            {
                "id": 1,
                "quiz_id": 7,
                "position": 1,
                "question_data": json.dumps(
                    {
                        "question_type": "multiple_choice_question",
                        "question_text": "?",
                        "points_possible": 1.0,
                        "answers": [
                            {"id": 1, "text": "a", "weight": 100, "comments": "exactly"},
                            {"id": 2, "text": "b", "weight": 0, "comments": "common mistake"},
                        ],
                    }
                ),
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["quiz-answers/q.html"]
    assert "exactly" in page
    assert "common mistake" in page


def test_quiz_answer_key_includes_instructor_settings(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 7,
                "title": "Q",
                "description": "",
                "points_possible": 1.0,
                "shuffle_answers": True,
                "show_correct_answers": False,
                "access_code": "secret",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["quiz-answers/q.html"]
        student = w._buffer["quizzes/q.html"]
    assert "Shuffle answers" in page
    assert "secret" in page
    # Instructor settings must NOT leak to the student view.
    assert "Shuffle answers" not in student
    assert "secret" not in student


def test_question_points_shown_on_answer_key_only(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        student = w._buffer["quizzes/pop-quiz.html"]
        admin = w._buffer["quiz-answers/pop-quiz.html"]
    assert "question-points" in admin
    assert "question-points" not in student


# ---------------------------------------------------------------------------
# build_html_site — rubric pages
# ---------------------------------------------------------------------------


def test_rubric_page_emitted_with_criteria(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        files = w.files()
    rubric_files = [f for f in files if f.startswith("rubrics/")]
    assert len(rubric_files) == 1
    page = w._buffer[rubric_files[0]]
    assert "Clarity" in page
    assert "Excellent" in page
    assert "Adequate" in page
    assert "rubric-table" in page


def test_rubric_associations_links_to_assignment(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        page = w._buffer["rubrics/essay-rubric.html"]
    # The rubric page now renders an "Associations" table with the
    # assignment link plus the per-association config flags.
    assert "Associations" in page
    assert 'href="../assignments/first-essay.html"' in page
    # use_for_grading=True in the fixture should surface as "Yes"
    assert "Yes" in page
    assert "rubric-associations" in page


# ---------------------------------------------------------------------------
# build_html_site — admin index
# ---------------------------------------------------------------------------


def test_admin_html_emitted_when_quizzes_or_rubrics(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        files = w.files()
    assert "admin.html" in files
    admin = w._buffer["admin.html"]
    assert "Quiz answer keys" in admin
    assert "Rubrics" in admin
    assert 'href="quiz-answers/pop-quiz.html"' in admin
    assert 'href="rubrics/essay-rubric.html"' in admin


def test_admin_html_always_includes_course_settings(tmp_path):
    """Course settings always renders, so admin.html is always present.

    Other admin sections (answer keys, rubrics, banks) are skipped when their
    source data is empty, but the course-settings page is the floor.
    """
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[{"id": 1, "title": "P", "url": "p", "body": ""}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
    assert "admin.html" in files
    assert "course-settings.html" in files
    admin = w._buffer["admin.html"]
    assert "Course settings" in admin
    # Empty source data: NO quiz / rubric / bank section should appear.
    assert "Quiz answer keys" not in admin
    assert "Rubrics" not in admin


def test_index_links_to_admin_when_present(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    assert 'href="admin.html"' in index
    assert "Instructor view" in index


def test_index_always_links_to_admin(tmp_path):
    """Minimal bundle: index still links to admin (course-settings is always there)."""
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[{"id": 1, "title": "P", "url": "p", "body": ""}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    assert 'href="admin.html"' in index


def test_quiz_no_questions(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[{"id": 9, "title": "Empty", "description": "", "points_possible": 0}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        quiz_files = [k for k in w._buffer if k.startswith("quizzes/")]
    assert len(quiz_files) == 1
    assert "No questions" in w._buffer[quiz_files[0]]


# ---------------------------------------------------------------------------
# Quiz answer-leak fixes — student view must not reveal correct answers for
# matching, fill-in-the-blank, or numerical/calculated questions.
# ---------------------------------------------------------------------------


def _quiz_bundle(question_data: dict) -> CourseBundle:
    import json as _json

    return CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[{"id": 7, "title": "Q", "description": "", "points_possible": 1.0}],
        quiz_questions=[
            {"id": 1, "quiz_id": 7, "position": 1, "question_data": _json.dumps(question_data)}
        ],
    )


def test_matching_question_student_view_hides_pairs(tmp_path):
    bundle = _quiz_bundle(
        {
            "question_type": "matching_question",
            "question_text": "Match the capital to its country.",
            "points_possible": 1.0,
            "answers": [
                {"id": 1, "text": "France", "right": "Paris"},
                {"id": 2, "text": "Japan", "right": "Tokyo"},
            ],
        }
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        student = w._buffer["quizzes/q.html"]
        answers = w._buffer["quiz-answers/q.html"]
    # Student view must NOT reveal the pairing — no "France → Paris" row.
    assert "matching-table" not in student
    assert "France" in student and "Japan" in student  # prompts present
    assert "Paris" in student and "Tokyo" in student  # choices listed (separately)
    assert "Choose from" in student
    # Answer key keeps the paired-table form.
    assert "matching-table" in answers
    assert "France" in answers and "Paris" in answers


def test_fill_in_blank_student_view_hides_accepted_answers(tmp_path):
    bundle = _quiz_bundle(
        {
            "question_type": "fill_in_multiple_blanks_question",
            "question_text": "The sky is [color1].",
            "points_possible": 1.0,
            "answers": [
                {"id": 1, "blank_id": "color1", "text": "blue", "weight": 100},
                {"id": 2, "blank_id": "color1", "text": "azure", "weight": 100},
            ],
        }
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        student = w._buffer["quizzes/q.html"]
        answers = w._buffer["quiz-answers/q.html"]
    # Accepted answers must not appear in the student-facing page.
    assert "blue" not in student
    assert "azure" not in student
    assert "[color1]" in student
    # Answer key still shows them.
    assert "blue" in answers
    assert "azure" in answers


def test_multiple_dropdowns_lists_options_in_student_view(tmp_path):
    # Dropdowns are different — the answer pool IS what the student sees in the
    # dropdown, so options are expected in both views (just unmarked in student).
    bundle = _quiz_bundle(
        {
            "question_type": "multiple_dropdowns_question",
            "question_text": "Pick one: [opt].",
            "points_possible": 1.0,
            "answers": [
                {"id": 1, "blank_id": "opt", "text": "alpha", "weight": 100},
                {"id": 2, "blank_id": "opt", "text": "beta", "weight": 0},
            ],
        }
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        student = w._buffer["quizzes/q.html"]
    assert "alpha" in student and "beta" in student


def test_numerical_question_student_view_hides_value(tmp_path):
    bundle = _quiz_bundle(
        {
            "question_type": "numerical_question",
            "question_text": "What is 2+2?",
            "points_possible": 1.0,
            "answers": [
                {
                    "id": 1,
                    "numerical_answer_type": "exact_answer",
                    "exact": 4,
                    "margin": 0,
                    "weight": 100,
                }
            ],
        }
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        student = w._buffer["quizzes/q.html"]
        answers = w._buffer["quiz-answers/q.html"]
    assert "Numerical answer expected" in student
    assert "Answer: 4" not in student
    assert "Answer: 4" in answers


def test_canvas_grading_view_html_scrubbed_from_question_text():
    # `<div class="answers"><div class="answers_wrapper">…</div></div>` is
    # Canvas's grading-UI markup; some imported questions carry it inside
    # question_text, leaking the correct-answer hint via title attributes.
    from canvas_export.model.question_data import parse_question_data

    raw = {
        "question_type": "multiple_choice_question",
        "question_text": (
            "<p>Real prompt.</p>\n"
            '<div class="answers">\n'
            '<div class="answers_wrapper">\n'
            '<div id="answer_1" class="answer correct_answer" '
            'title="this was the correct answer."></div>\n'
            "</div>\n"
            "</div>"
        ),
        "points_possible": 1.0,
        "answers": [],
    }
    qd = parse_question_data(raw)
    assert "Real prompt" in qd.question_text
    assert "answers_wrapper" not in qd.question_text
    assert "correct_answer" not in qd.question_text
    assert "this was the correct answer" not in qd.question_text
    # No stranded closing tags should be left behind — the outer answers div
    # close also has to be consumed, otherwise we leak an orphan `</div>` that
    # closes whatever wrapping element rendered the question text.
    assert qd.question_text.count("<div") == qd.question_text.count("</div>")


# ---------------------------------------------------------------------------
# Type / state badges
# ---------------------------------------------------------------------------


def test_index_renders_kind_badges_for_each_content_type(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    assert "badge-kind-page" in index
    assert "badge-kind-assignment" in index
    assert "badge-kind-quiz" in index
    assert "badge-kind-discussion" in index
    assert "badge-kind-announcement" in index


def test_page_header_renders_kind_badge(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        page = w._buffer["pages/welcome.html"]
        quiz = w._buffer["quizzes/pop-quiz.html"]
    assert 'class="badge badge-kind badge-kind-page"' in page
    assert 'class="badge badge-kind badge-kind-quiz"' in quiz


def test_state_pill_omitted_for_published_default(tmp_path, fixture_bundle):
    # The fixture bundle has no unpublished content; no state pill should leak.
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        index = w._buffer["index.html"]
    assert "badge-state-unpublished" not in index
    assert "badge-state-scheduled" not in index


def test_state_pill_renders_for_unpublished_content(tmp_path):
    # Mix of published and unpublished items across all content types.
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "Public Page",
                "url": "public",
                "body": "",
                "workflow_state": "active",
            },
            {
                "id": 2,
                "title": "Draft Page",
                "url": "draft",
                "body": "",
                "workflow_state": "unpublished",
            },
        ],
        assignments=[
            {"id": 10, "title": "Live HW", "description": "", "workflow_state": "published"},
            {"id": 11, "title": "Draft HW", "description": "", "workflow_state": "unpublished"},
        ],
        quizzes=[
            {
                "id": 20,
                "title": "Live Quiz",
                "description": "",
                "points_possible": 1.0,
                "workflow_state": "available",
            },
            {
                "id": 21,
                "title": "Draft Quiz",
                "description": "",
                "points_possible": 1.0,
                "workflow_state": "unpublished",
            },
        ],
        discussions=[
            {"id": 30, "title": "Live Disc", "message": "", "workflow_state": "active"},
            {"id": 31, "title": "Scheduled Disc", "message": "", "workflow_state": "post_delayed"},
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
        draft_page = w._buffer["pages/draft.html"]
        live_page = w._buffer["pages/public.html"]
        scheduled = w._buffer["discussions/scheduled-disc.html"]
    # Index lists state pills for all unpublished items.
    assert index.count("badge-state-unpublished") >= 3  # page + assign + quiz
    assert "badge-state-scheduled" in index
    # Page headers show pill only when state is non-default.
    assert "badge-state-unpublished" in draft_page
    assert "badge-state-unpublished" not in live_page
    assert "badge-state-scheduled" in scheduled


def test_front_page_card_surfaced_when_default_view_is_wiki(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None, "default_view": "wiki"},
        wiki={"id": 999, "front_page_url": "home"},
        pages=[
            {"id": 10, "title": "Course Home", "url": "home", "body": "<p>welcome</p>"},
            {"id": 11, "title": "Other Page", "url": "other", "body": ""},
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    assert "front-page-card" in index
    assert "Course home</p>" in index  # the small "COURSE HOME" label
    assert 'href="pages/home.html"' in index
    assert ">Course Home</a>" in index


def test_front_page_card_omitted_when_default_view_not_wiki(tmp_path):
    # default_view = 'modules' (the typical setup) — no front-page card.
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None, "default_view": "modules"},
        wiki={"id": 999, "front_page_url": "home"},
        pages=[{"id": 10, "title": "Course Home", "url": "home", "body": ""}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    assert "front-page-card" not in index


def test_assignments_grouped_by_assignment_group(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        assignment_groups=[
            {
                "id": 100,
                "name": "Midterms",
                "position": 1,
                "group_weight": 30.0,
                "rules": "drop_lowest:1",
            },
            {"id": 101, "name": "Homework", "position": 2, "group_weight": 20.0},
        ],
        assignments=[
            {"id": 1, "title": "Midterm 1", "description": "", "assignment_group_id": 100},
            {"id": 2, "title": "Midterm 2", "description": "", "assignment_group_id": 100},
            {"id": 3, "title": "HW 1", "description": "", "assignment_group_id": 101},
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    assignments = index.split("<h2>Assignments</h2>", 1)[1].split("</div>", 1)[0]
    assert "Midterms" in assignments
    assert "30%" in assignments
    assert "drop lowest 1" in assignments
    assert "Homework" in assignments
    assert "20%" in assignments
    # Group order matches assignment_groups.position
    assert assignments.index("Midterms") < assignments.index("Homework")


def test_quiz_shadow_assignment_link_redirects_to_quiz(tmp_path):
    # Every gradeable Canvas quiz has a hidden shadow Assignment row whose id
    # the page body links to. The exported HTML must redirect the link to the
    # real quiz file (with questions), not emit a stub assignment file.
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "Lecture",
                "url": "lecture",
                # Canvas embeds this href when an instructor links to a quiz —
                # the URL points at the quiz's *shadow* assignment id.
                "body": ('<p>Take the <a href="/courses/1/assignments/4242">midterm quiz</a>.</p>'),
            },
        ],
        assignments=[
            {
                "id": 4242,
                "title": "Midterm",
                "description": "shadow body",
                "submission_types": "online_quiz",
            }
        ],
        quizzes=[
            {
                "id": 7777,
                "title": "Midterm",
                "description": "",
                "points_possible": 1.0,
                "assignment_id": 4242,
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        files = w.files()
        page = w._buffer["pages/lecture.html"]
    # The shadow assignment HTML must NOT be emitted (it'd be a stub with no
    # questions).
    assert "assignments/midterm.html" not in files
    # The quiz file is what should exist.
    assert "quizzes/midterm.html" in files
    # The page link must redirect to the quiz file, not the stub assignment.
    assert 'href="../quizzes/midterm.html"' in page
    assert 'href="../assignments/midterm.html"' not in page


def test_module_h2_shows_state_pill_when_unpublished(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        modules=[
            {"id": 100, "name": "Live Module", "position": 1, "workflow_state": "active"},
            {"id": 101, "name": "Draft Module", "position": 2, "workflow_state": "unpublished"},
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    assert "<h2>Draft Module<span" in index
    assert "<h2>Live Module</h2>" in index  # no pill on the published one


# ---------------------------------------------------------------------------
# build_html_site — question banks
# ---------------------------------------------------------------------------


def _bank_bundle():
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
                        "question_text": "<p>2+2?</p>",
                        "points_possible": 1.0,
                        "answers": [
                            {"id": 1, "text": "3", "weight": 0},
                            {"id": 2, "text": "4", "weight": 100},
                        ],
                    }
                ),
            },
            {
                "id": 512,
                "assessment_question_bank_id": 51,
                "position": 2,
                "question_data": json.dumps(
                    {
                        "question_type": "true_false_question",
                        "question_text": "<p>Sky is blue.</p>",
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


def test_bank_page_written_for_each_bank(tmp_path):
    bundle = _bank_bundle()
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        bank_files = [k for k in w._buffer if k.startswith("banks/")]
        admin = w._buffer.get("admin.html", "")
    assert len(bank_files) == 1
    body = w._buffer[bank_files[0]]
    assert "2+2" in body
    assert "Sky is blue" in body
    # Answers are visible (banks are instructor content).
    assert "answer-correct" in body
    # Admin index links to the bank.
    assert "Question banks" in admin
    assert "Algebra Bank" in admin
    assert "2 questions" in admin


def test_no_bank_section_in_admin_when_no_banks(tmp_path, fixture_bundle):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, fixture_bundle)
        admin = w._buffer.get("admin.html", "")
    assert "Question banks" not in admin


def test_quiz_with_random_group_renders_pick_count_placeholder(tmp_path):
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
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        quiz_files = [k for k in w._buffer if k.startswith("quizzes/")]
    quiz_body = w._buffer[quiz_files[0]]
    assert "quiz-random-group" in quiz_body
    assert "5 random questions" in quiz_body
    assert "Final Pool" in quiz_body
    # Link to the bank page.
    assert 'href="../banks/' in quiz_body


def test_quiz_question_hydrates_from_bank_when_data_missing(tmp_path):
    import json

    aq_data = json.dumps(
        {
            "question_type": "multiple_choice_question",
            "question_text": "<p>From bank: pick 2.</p>",
            "points_possible": 1.0,
            "answers": [
                {"id": 1, "text": "1", "weight": 0},
                {"id": 2, "text": "2", "weight": 100},
            ],
        }
    )
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        quizzes=[
            {
                "id": 70,
                "title": "Quiz",
                "description": "",
                "workflow_state": "available",
                "published": True,
            }
        ],
        quiz_questions=[
            {
                "id": 9001,
                "quiz_id": 70,
                "position": 1,
                "assessment_question_id": 511,
                # question_data missing — should hydrate from bank.
                "question_data": None,
            }
        ],
        assessment_question_banks=[{"id": 51, "title": "Bank", "workflow_state": "active"}],
        assessment_questions=[
            {
                "id": 511,
                "assessment_question_bank_id": 51,
                "position": 1,
                "question_data": aq_data,
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        quiz_files = [k for k in w._buffer if k.startswith("quizzes/")]
    quiz_body = w._buffer[quiz_files[0]]
    assert "From bank" in quiz_body


# ---------------------------------------------------------------------------
# Date metadata — pages, announcements, discussions
# ---------------------------------------------------------------------------


def test_page_envelope_renders_last_updated(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 10,
                "title": "Syllabus",
                "url": "syllabus",
                "body": "<p>x</p>",
                "updated_at": "2026-03-03T12:00:00Z",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/syllabus.html"]
    assert 'class="page-meta"' in page
    assert "Last updated Mar 3, 2026" in page


def test_page_envelope_no_meta_when_no_dates(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[{"id": 10, "title": "P", "url": "p", "body": ""}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'class="page-meta"' not in page


def test_announcement_envelope_renders_posted_date(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        discussions=[
            {
                "id": 600,
                "title": "Announcement A",
                "message": "<p>hi</p>",
                "is_announcement": True,
                "posted_at": "2026-01-15T08:00:00Z",
                "updated_at": "2026-02-20T08:00:00Z",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["discussions/announcement-a.html"]
    # posted_at wins over updated_at.
    assert "Posted Jan 15, 2026" in page
    assert "Feb 20" not in page


def test_announcement_envelope_falls_back_to_created_at(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        discussions=[
            {
                "id": 600,
                "title": "Old",
                "message": "",
                "is_announcement": True,
                "created_at": "2026-01-01T00:00:00Z",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["discussions/old.html"]
    assert "Posted Jan 1, 2026" in page


def test_discussion_envelope_renders_posted_date(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        discussions=[
            {
                "id": 700,
                "title": "Topic",
                "message": "",
                "posted_at": "2026-02-10T12:00:00Z",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["discussions/topic.html"]
    assert "Posted Feb 10, 2026" in page


def test_index_announcement_entry_shows_date(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        discussions=[
            {
                "id": 600,
                "title": "A",
                "message": "",
                "is_announcement": True,
                "posted_at": "2026-01-15T08:00:00Z",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    section = index.split("<h2>Announcements</h2>", 1)[1].split("</div>", 1)[0]
    assert 'class="toc-date">Jan 15, 2026</span>' in section


def test_index_pages_entry_shows_updated_at(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 10,
                "title": "P",
                "url": "p",
                "body": "",
                "updated_at": "2026-03-03T12:00:00Z",
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    section = index.split("<h2>Pages</h2>", 1)[1].split("</div>", 1)[0]
    assert 'class="toc-date">Mar 3, 2026</span>' in section


def test_index_no_toc_date_when_missing(tmp_path):
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[{"id": 10, "title": "P", "url": "p", "body": ""}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        index = w._buffer["index.html"]
    section = index.split("<h2>Pages</h2>", 1)[1].split("</div>", 1)[0]
    assert 'class="toc-date"' not in section


# ---------------------------------------------------------------------------
# Canvas file URL → relative web_resources/ rewriting (foreign-attachments
# port). When ``CourseBundle`` carries the row (and, for Blueprint-foreign
# refs, ``index`` is supplied), the rewriter produces a relative URL into
# the user's unzipped ``web_resources/`` tree instead of placeholdering.
# ---------------------------------------------------------------------------


def test_inline_image_resolved_to_relative_web_resources(tmp_path):
    """Course-scoped attachment: ``<img src="/courses/X/files/Y">`` becomes
    ``../web_resources/<folder>/<filename>`` from a subdir page."""
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<img src="/courses/42/files/9/preview" alt="diagram"/>',
            }
        ],
        attachments=[
            {
                "id": 9,
                "display_name": "diagram.png",
                "filename": "diagram.png",
                "folder_id": 1,
            }
        ],
        folders=[{"id": 1, "full_name": "course files/Week 1"}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    # Subdir page → base_href "../". lxml URL-encodes the space in
    # ``Week 1`` to ``Week%201``; the browser decodes it back when
    # fetching so the URL still resolves against the unzipped tree.
    assert 'src="../web_resources/Week%201/diagram.png"' in page
    # No placeholder when the URL resolved.
    assert "[image:" not in page


def test_syllabus_resolved_with_root_base_href(tmp_path):
    """Root-level page (syllabus.html) uses base_href="" — no ``../`` prefix."""
    bundle = CourseBundle(
        course={
            "id": 1,
            "name": "C",
            "syllabus_body": (
                '<p>see <img src="/courses/1/files/77" alt="x"></p>'
            ),
        },
        attachments=[
            {"id": 77, "display_name": "x.png", "filename": "x.png", "folder_id": 7}
        ],
        folders=[{"id": 7, "full_name": "course files"}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        syllabus = w._buffer["syllabus.html"]
    # Root-level page → base_href "" (no leading ../).
    assert 'src="web_resources/x.png"' in syllabus


def test_inline_aq_image_resolved_to_assessment_questions_path(tmp_path):
    """AQ-context URL: resolves to ``web_resources/assessment_questions/<filename>``."""
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": (
                    '<img src="/assessment_questions/9/files/4242/download?verifier=abc"'
                    ' alt="img"/>'
                ),
            }
        ],
        assessment_question_attachments=[
            {
                "id": 4242,
                "display_name": "ex2_1_2_01.png",
                "filename": "ex2_1_2_01.png",
                "folder_id": None,
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'src="../web_resources/assessment_questions/ex2_1_2_01.png"' in page


def test_media_iframe_resolved_via_aq_attachment(tmp_path):
    """``<iframe src="/media_attachments_iframe/Y">`` resolves through the
    AQ table when the attachment is AQ-context (typical for Studio media
    referenced from a bank question)."""
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": (
                    '<p><iframe src="/media_attachments_iframe/555?type=video">'
                    "</iframe></p>"
                ),
            }
        ],
        assessment_question_attachments=[
            {
                "id": 555,
                "display_name": "W04_B-1.mp3",
                "filename": "W04_B-1.mp3",
                "folder_id": None,
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'src="../web_resources/assessment_questions/W04_B-1.mp3"' in page


def test_foreign_image_resolved_via_imscc_hash(tmp_path):
    """Blueprint-foreign URL: uses ``foreign_attachments`` + IMSCC hash to
    pick the collision-renamed IMSCC member."""
    import hashlib
    import zipfile

    from canvas_export.emitters.moodle.files import ImsccFileIndex

    body_bytes = b"foreign-png-content"
    md5 = hashlib.md5(body_bytes).hexdigest()
    imscc = tmp_path / "course.imscc"
    with zipfile.ZipFile(imscc, "w") as zf:
        zf.writestr("web_resources/assessment_questions/ex2-3.png", body_bytes)

    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": (
                    '<img src="/assessment_questions/1063626/files/17389639/download"'
                    ' alt="x"/>'
                ),
            }
        ],
        foreign_attachments=[
            {
                "id": 17389639,
                "display_name": "ex2.png",
                "filename": "ex2.png",
                "size": len(body_bytes),
                "md5": md5,
                "content_type": "image/png",
            }
        ],
    )
    with ImsccFileIndex(imscc) as idx, ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle, index=idx)
        page = w._buffer["pages/p.html"]
    assert 'src="../web_resources/assessment_questions/ex2-3.png"' in page


def test_unresolvable_canvas_image_still_placeholders(tmp_path):
    """Backwards-compat: cross-course or unknown file ids that can't resolve
    via any of the 3 paths still squash to ``<em>[image: alt]</em>``."""
    bundle = CourseBundle(
        course={"id": 42, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<img src="/courses/99/files/5/preview" alt="x.png"/>',
            }
        ],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert "<em>[image: x.png]</em>" in page
    assert "/courses/99/files/" not in page


def test_anchor_to_canvas_file_rewritten_to_relative(tmp_path):
    """Download links (``<a href="/courses/X/files/Y">``) rewrite to the same
    relative web_resources/ path so the unzipped file is reachable."""
    bundle = CourseBundle(
        course={"id": 1, "name": "C", "syllabus_body": None},
        pages=[
            {
                "id": 1,
                "title": "P",
                "url": "p",
                "body": '<p><a href="/courses/1/files/55/download">syllabus.pdf</a></p>',
            }
        ],
        attachments=[
            {
                "id": 55,
                "display_name": "syllabus.pdf",
                "filename": "syllabus.pdf",
                "folder_id": 1,
            }
        ],
        folders=[{"id": 1, "full_name": "course files"}],
    )
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, bundle)
        page = w._buffer["pages/p.html"]
    assert 'href="../web_resources/syllabus.pdf"' in page
