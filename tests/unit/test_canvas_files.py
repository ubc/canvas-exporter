"""Tests for canvas_files: the shared cd2 → web_resources/ rel-path resolver."""

from __future__ import annotations

from canvas_export.canvas_files import (
    attachment_rel_path,
    extract_canvas_file_id,
    extract_referenced_file_ids,
    resolve_canvas_url_to_rel_path,
)
from canvas_export.course_bundle import CourseBundle
from canvas_export.model.course import Attachment, Folder


def test_attachment_rel_path_strips_course_files_prefix():
    folders = {
        "1": Folder({"id": 1, "full_name": "course files"}),
        "2": Folder({"id": 2, "full_name": "course files/Week 1"}),
        "3": Folder({"id": 3, "full_name": "course files/Week 1/Readings"}),
    }
    assert (
        attachment_rel_path(
            Attachment({"id": 10, "display_name": "syllabus.pdf", "folder_id": 1}),
            folders,
        )
        == "syllabus.pdf"
    )
    assert (
        attachment_rel_path(
            Attachment({"id": 11, "display_name": "intro.pdf", "folder_id": 2}),
            folders,
        )
        == "Week 1/intro.pdf"
    )
    assert (
        attachment_rel_path(
            Attachment({"id": 12, "display_name": "ch1.pdf", "folder_id": 3}),
            folders,
        )
        == "Week 1/Readings/ch1.pdf"
    )


def test_attachment_rel_path_returns_none_when_unknown():
    folders: dict[str, Folder] = {}
    assert (
        attachment_rel_path(
            Attachment({"id": 1, "display_name": "x.pdf", "folder_id": 99}), folders
        )
        is None
    )
    assert (
        attachment_rel_path(
            Attachment({"id": 2, "display_name": "x.pdf", "folder_id": None}), folders
        )
        is None
    )


def test_attachment_rel_path_use_filename_picks_on_disk_form():
    """display_name is the human form; filename is the imscc-zip-matching form.

    For files Canvas re-encoded on import (e.g. a space → ``%20`` in the
    on-disk name), the two columns disagree. ``use_filename=True`` selects
    the form that matches the imscc zip entry exactly.
    """
    folders = {"1": Folder({"id": 1, "full_name": "course files/Course Guide"})}
    att = Attachment(
        {
            "id": 5,
            "display_name": "Longhouse exterior.jpg",
            "filename": "Longhouse%20exterior.jpg",
            "folder_id": 1,
        }
    )
    assert attachment_rel_path(att, folders) == "Course Guide/Longhouse exterior.jpg"
    assert (
        attachment_rel_path(att, folders, use_filename=True)
        == "Course Guide/Longhouse%20exterior.jpg"
    )


def test_attachment_rel_path_preserves_foreign_root_folder():
    """Folders not under ``course files`` get logged-as-miss but preserved."""
    folders = {"7": Folder({"id": 7, "full_name": "my_files/Random"})}
    att = Attachment({"id": 1, "display_name": "x.txt", "folder_id": 7})
    assert attachment_rel_path(att, folders) == "my_files/Random/x.txt"


def test_extract_canvas_file_id_recognises_url_shapes():
    assert extract_canvas_file_id("/courses/123/files/456") == "456"
    assert extract_canvas_file_id("/courses/123/files/456/preview") == "456"
    assert extract_canvas_file_id("/courses/123/files/456/download?wrap=1") == "456"
    assert extract_canvas_file_id("https://canvas.example.com/courses/1/files/789") == "789"
    # Question-bank file URL — the file id is the same attachments.id, just
    # under context_type='AssessmentQuestion'.
    assert (
        extract_canvas_file_id(
            "/assessment_questions/872077/files/2027153/download?verifier=abc"
        )
        == "2027153"
    )
    # Studio/Kaltura media iframe — the numeric path segment IS attachments.id.
    assert (
        extract_canvas_file_id("/media_attachments_iframe/46015733?type=video&embedded=true")
        == "46015733"
    )
    assert extract_canvas_file_id("/media_attachments_iframe/12345") == "12345"
    assert extract_canvas_file_id("") is None
    assert extract_canvas_file_id("/courses/123/pages/foo") is None
    assert extract_canvas_file_id("https://other.example.com/image.png") is None


def test_extract_referenced_file_ids_walks_recursively():
    """Walks every string under a CourseBundle, including JSON-encoded
    sub-blobs (e.g. ``assessment_questions.question_data``), and matches all
    three Canvas URL patterns.
    """
    bundle = CourseBundle(
        course={
            "id": 1,
            "syllabus_body": '<a href="/courses/1/files/100/download">x</a>',
        }
    )
    bundle.pages.append(
        {"body": '<img src="/assessment_questions/9/files/200/download" alt="">'}
    )
    bundle.discussions.append(
        {"message": '<iframe src="/media_attachments_iframe/300?type=video"></iframe>'}
    )
    # ``assessment_questions.question_data`` arrives from CD2 as a JSON
    # string blob — the walker decodes it and continues recursion so URLs
    # inside the inner question_text/answers structure are scanned.
    bundle.assessment_questions.append(
        {
            "id": 99,
            "question_data": (
                '{"question_text": "<img src=\\"/courses/1/files/400/preview\\">",'
                ' "answers": [{"comments_html": "<a href=\\"/assessment_questions/'
                '9/files/500/download\\">x</a>"}]}'
            ),
        }
    )
    # Non-string scalars are silently skipped.
    bundle.assignments.append({"id": 7, "due_at": None, "points_possible": 5.0})
    # Whole-bundle scan — order independent.
    assert extract_referenced_file_ids(bundle) == {"100", "200", "300", "400", "500"}


def test_extract_referenced_file_ids_handles_non_json_strings():
    """The JSON-decode heuristic only triggers on leading ``{``/``[``; bare
    HTML strings starting with ``<`` are scanned as plain text."""
    bundle = CourseBundle(course={"id": 1})
    bundle.pages.append(
        {"body": '<p>see <a href="/courses/1/files/42">here</a></p>'}
    )
    # Looks JSON-y but isn't — the walker should fall back to plain scan
    # and still find the URL.
    bundle.pages.append({"body": '{not json: <a href="/courses/1/files/77">x</a>'})
    assert extract_referenced_file_ids(bundle) == {"42", "77"}


def test_extract_referenced_file_ids_empty_when_no_urls():
    """Bundles with no Canvas URLs return an empty set, not ``None``."""
    bundle = CourseBundle(course={"id": 1, "name": "Plain Course"})
    bundle.pages.append({"body": "<p>nothing to see here</p>"})
    assert extract_referenced_file_ids(bundle) == set()


def test_resolve_canvas_url_imscc_token_is_url_decoded():
    """``$IMS-CC-FILEBASE$/<encoded>`` is a direct rel-path lookup."""
    assert (
        resolve_canvas_url_to_rel_path(
            "$IMS-CC-FILEBASE$/Course%20Guide/Longhouse%2520exterior.jpg",
            attachments_by_id={},
            folders_by_id={},
        )
        == "Course Guide/Longhouse%20exterior.jpg"
    )


def test_resolve_canvas_url_canvas_file_id_via_cd2():
    folders = {"1": Folder({"id": 1, "full_name": "course files/Week 1"})}
    attachments = {
        "456": Attachment(
            {"id": 456, "display_name": "notes.pdf", "filename": "notes.pdf", "folder_id": 1}
        )
    }
    assert (
        resolve_canvas_url_to_rel_path(
            "/courses/123/files/456/preview",
            attachments_by_id=attachments,
            folders_by_id=folders,
        )
        == "Week 1/notes.pdf"
    )


def test_resolve_canvas_url_unknown_file_id_returns_none():
    assert (
        resolve_canvas_url_to_rel_path(
            "/courses/1/files/999", attachments_by_id={}, folders_by_id={}
        )
        is None
    )


def test_resolve_canvas_url_assessment_question_file_via_aq_map():
    """``/assessment_questions/<aq_id>/files/<file_id>/download`` resolves
    through ``aq_attachments_by_id`` to ``assessment_questions/<display_name>``,
    matching the IMSCC's ``web_resources/assessment_questions/`` layout. The
    attachment's ``folder_id`` is irrelevant for AQ-context blobs.
    """
    aq_attachments = {
        "2027153": Attachment(
            {
                "id": 2027153,
                "display_name": "R1_Q1_Rxn01.jpg",
                "filename": "R1_Q1_Rxn01.jpg",
                "folder_id": None,
            }
        )
    }
    assert (
        resolve_canvas_url_to_rel_path(
            "/assessment_questions/872077/files/2027153/download?verifier=abc",
            attachments_by_id={},
            folders_by_id={},
            aq_attachments_by_id=aq_attachments,
        )
        == "assessment_questions/R1_Q1_Rxn01.jpg"
    )


def test_resolve_canvas_url_assessment_question_without_aq_map_returns_none():
    """Without an ``aq_attachments_by_id`` map (e.g. older callers), AQ
    URLs are left untouched so we don't accidentally guess paths.
    """
    assert (
        resolve_canvas_url_to_rel_path(
            "/assessment_questions/1/files/2/download",
            attachments_by_id={},
            folders_by_id={},
        )
        is None
    )


def test_resolve_canvas_url_use_filename_flag_propagates():
    folders = {"1": Folder({"id": 1, "full_name": "course files/Course Guide"})}
    attachments = {
        "5": Attachment(
            {
                "id": 5,
                "display_name": "Longhouse exterior.jpg",
                "filename": "Longhouse%20exterior.jpg",
                "folder_id": 1,
            }
        )
    }
    assert (
        resolve_canvas_url_to_rel_path(
            "/courses/1/files/5",
            attachments_by_id=attachments,
            folders_by_id=folders,
            use_filename=True,
        )
        == "Course Guide/Longhouse%20exterior.jpg"
    )
