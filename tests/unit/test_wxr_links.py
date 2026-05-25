"""Tests for the WXR HTML rewriter.

Covers:
- ``<img>`` preservation (no <em> placeholder substitution).
- Cross-content href rewrite to slug-relative.
- Shadow-assignment redirect to quiz/discussion slugs.
- Canvas file URL annotation with ``data-imscc-path`` /
  ``data-canvas-folder`` / ``data-canvas-filename`` from cd2.
- ``data-imscc-path`` reflects ``attachments.filename`` (on-disk form), not
  ``display_name``.
- Behaviour when no bundle is supplied (preservation but no annotation).
- External / non-Canvas elements pass through untouched.
"""

from __future__ import annotations

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.wxr._links import rewrite_canvas_links_wxr


def _empty_lookups() -> dict[str, dict[str, str]]:
    return {
        "pages_by_url": {},
        "assigns_by_id": {},
        "quizzes_by_id": {},
        "discussions_by_id": {},
    }


def test_canvas_file_img_is_preserved_without_bundle():
    body = (
        '<img src="/courses/1/files/99" alt="Phase diagram"'
        ' data-api-endpoint="https://example.com/api/v1/files/99" width="400" height="200"/>'
    )
    out = rewrite_canvas_links_wxr(body, "1", **_empty_lookups())
    assert "<img" in out
    assert 'src="/courses/1/files/99"' in out
    assert 'data-api-endpoint="https://example.com/api/v1/files/99"' in out
    assert 'width="400"' in out
    assert "[image:" not in out  # the old <em> substitution must be gone
    # No bundle → no resolved attributes.
    assert "data-imscc-path" not in out
    assert "data-canvas-folder" not in out
    assert "data-canvas-filename" not in out


def test_canvas_file_img_gets_three_attributes_when_bundle_resolves():
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        attachments=[
            {
                "id": 99,
                "display_name": "Longhouse exterior.jpg",
                "filename": "Longhouse%20exterior.jpg",
                "folder_id": 7,
            }
        ],
        folders=[{"id": 7, "full_name": "course files/Course Guide"}],
    )
    body = (
        '<img src="/courses/1/files/99/preview"'
        ' data-api-endpoint="https://canvas.example.com/api/v1/courses/1/files/99"/>'
    )
    out = rewrite_canvas_links_wxr(body, "1", **_empty_lookups(), bundle=bundle)
    # src and data-api-endpoint untouched.
    assert 'src="/courses/1/files/99/preview"' in out
    assert 'data-api-endpoint="https://canvas.example.com/api/v1/courses/1/files/99"' in out
    # data-imscc-path uses filename (on-disk form, matches the imscc zip entry).
    assert 'data-imscc-path="Course Guide/Longhouse%20exterior.jpg"' in out
    # data-canvas-folder is the verbatim cd2 folder.full_name.
    assert 'data-canvas-folder="course files/Course Guide"' in out
    # data-canvas-filename is the verbatim cd2 display_name (human form).
    assert 'data-canvas-filename="Longhouse exterior.jpg"' in out


def test_file_link_in_anchor_also_gets_three_attributes():
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        attachments=[
            {
                "id": 42,
                "display_name": "Wheel of privilege of power.pdf",
                "filename": "Wheel of privilege of power.pdf",
                "folder_id": 1,
            }
        ],
        folders=[{"id": 1, "full_name": "course files/Readings"}],
    )
    body = '<a href="/courses/1/files/42?wrap=1" title="Wheel of privilege of power.pdf">click</a>'
    out = rewrite_canvas_links_wxr(body, "1", **_empty_lookups(), bundle=bundle)
    assert 'data-imscc-path="Readings/Wheel of privilege of power.pdf"' in out
    assert 'data-canvas-filename="Wheel of privilege of power.pdf"' in out
    # Original href untouched.
    assert 'href="/courses/1/files/42?wrap=1"' in out


def test_canvas_file_with_no_matching_attachment_is_preserved_unannotated():
    bundle = CourseBundle(course={"id": 1, "name": "C"}, attachments=[], folders=[])
    body = '<img src="/courses/1/files/12345/preview"/>'
    out = rewrite_canvas_links_wxr(body, "1", **_empty_lookups(), bundle=bundle)
    assert 'src="/courses/1/files/12345/preview"' in out
    assert "data-imscc-path" not in out
    assert "data-canvas-folder" not in out
    assert "data-canvas-filename" not in out


def test_external_image_is_untouched():
    bundle = CourseBundle(course={"id": 1, "name": "C"})
    body = '<img src="https://cdn.example.com/cat.png" alt="cat"/>'
    out = rewrite_canvas_links_wxr(body, "1", **_empty_lookups(), bundle=bundle)
    assert 'src="https://cdn.example.com/cat.png"' in out
    assert "data-imscc-path" not in out
    assert "data-canvas-filename" not in out


def test_cross_content_page_link_rewrites_to_slug():
    body = '<a href="/courses/1/pages/intro?wrap=1">read</a>'
    out = rewrite_canvas_links_wxr(
        body,
        "1",
        pages_by_url={"intro": "intro-slug"},
        assigns_by_id={},
        quizzes_by_id={},
        discussions_by_id={},
    )
    assert 'href="/intro-slug/"' in out
    # Query string from the original URL is dropped, mirroring prior behaviour.
    assert "wrap=1" not in out


def test_cross_course_link_is_left_alone():
    body = '<a href="/courses/999/pages/some-other-course-page">read</a>'
    out = rewrite_canvas_links_wxr(body, "1", **_empty_lookups())
    # cid 999 != course 1 → href passes through unchanged.
    assert 'href="/courses/999/pages/some-other-course-page"' in out


def test_unknown_page_target_passes_through():
    body = '<a href="/courses/1/pages/missing-page">read</a>'
    out = rewrite_canvas_links_wxr(body, "1", **_empty_lookups())
    assert 'href="/courses/1/pages/missing-page"' in out


def test_shadow_assignment_routes_to_quiz_slug():
    body = '<a href="/courses/1/assignments/500">take quiz</a>'
    out = rewrite_canvas_links_wxr(
        body,
        "1",
        pages_by_url={},
        assigns_by_id={},
        quizzes_by_id={"77": "midterm"},
        discussions_by_id={},
        shadow_assignment_to_quiz_slug={"500": "midterm"},
    )
    assert 'href="/midterm/"' in out


def test_empty_body_returns_unchanged():
    assert rewrite_canvas_links_wxr("", "1", **_empty_lookups()) == ""
    assert rewrite_canvas_links_wxr("   ", "1", **_empty_lookups()) == "   "


def test_aq_context_url_annotates_with_assessment_questions_prefix(tmp_path):
    """``/assessment_questions/X/files/Y`` resolves through
    ``bundle.assessment_question_attachments``; the IMSCC ships those
    blobs at ``web_resources/assessment_questions/<filename>``."""
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        assessment_question_attachments=[
            {
                "id": 4242,
                "display_name": "ex2_1_2_01.png",
                "filename": "ex2_1_2_01.png",
                "folder_id": None,
            }
        ],
    )
    body = '<img src="/assessment_questions/9/files/4242/download?verifier=abc" alt="x"/>'
    out = rewrite_canvas_links_wxr(body, "1", **_empty_lookups(), bundle=bundle)
    assert 'data-imscc-path="assessment_questions/ex2_1_2_01.png"' in out
    assert 'data-canvas-filename="ex2_1_2_01.png"' in out
    # No folder for AQ-context refs.
    assert "data-canvas-folder" not in out


def test_media_iframe_url_annotates_via_aq_attachment_when_present(tmp_path):
    """``/media_attachments_iframe/Y`` recognises the URL shape; if the file
    id resolves through an AQ-context row, the AQ web_resources prefix wins."""
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        assessment_question_attachments=[
            {
                "id": 555,
                "display_name": "W04_B-1.mp3",
                "filename": "W04_B-1.mp3",
                "folder_id": None,
            }
        ],
    )
    body = '<iframe src="/media_attachments_iframe/555?type=video"></iframe>'
    out = rewrite_canvas_links_wxr(body, "1", **_empty_lookups(), bundle=bundle)
    assert 'data-imscc-path="assessment_questions/W04_B-1.mp3"' in out
    assert 'data-canvas-filename="W04_B-1.mp3"' in out


def test_foreign_attachment_resolves_via_imscc_hash(tmp_path):
    """Blueprint-master file_ids (not in course-scoped tables) resolve via
    the shared IMSCC hash index when ``foreign_attachments`` carries the
    md5 and ``index`` is supplied."""
    import hashlib
    import zipfile

    from canvas_export.emitters.moodle.files import ImsccFileIndex

    body_bytes = b"foreign-png-content"
    md5 = hashlib.md5(body_bytes).hexdigest()
    imscc = tmp_path / "course.imscc"
    with zipfile.ZipFile(imscc, "w") as zf:
        # IMSCC stores it under a collision-renamed AQ resource path.
        zf.writestr("web_resources/assessment_questions/ex2_1_2_01-3.png", body_bytes)

    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        foreign_attachments=[
            {
                "id": 17389639,
                "display_name": "ex2_1_2_01.png",
                "filename": "ex2_1_2_01.png",
                "size": len(body_bytes),
                "md5": md5,
                "content_type": "image/png",
            }
        ],
    )
    body = '<img src="/assessment_questions/1063626/files/17389639/download" alt="x"/>'
    with ImsccFileIndex(imscc) as idx:
        out = rewrite_canvas_links_wxr(
            body, "1", **_empty_lookups(), bundle=bundle, index=idx
        )
    # IMSCC member path returned by the hash lookup (the collision-renamed name).
    assert 'data-imscc-path="assessment_questions/ex2_1_2_01-3.png"' in out
    assert 'data-canvas-filename="ex2_1_2_01.png"' in out


def test_foreign_attachment_without_index_only_sets_filename():
    """Without an ``index``, foreign refs can still get ``data-canvas-filename``
    so a downstream importer has at least the human name; ``data-imscc-path``
    requires the IMSCC."""
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        foreign_attachments=[
            {
                "id": 999,
                "display_name": "foo.png",
                "filename": "foo.png",
                "size": 100,
                "md5": "abc" * 11,  # placeholder, won't be used
            }
        ],
    )
    body = '<img src="/courses/9999/files/999" alt="x"/>'
    out = rewrite_canvas_links_wxr(body, "1", **_empty_lookups(), bundle=bundle)
    # data-canvas-filename is set even without index — it's bundle-only data.
    assert 'data-canvas-filename="foo.png"' in out
    # data-imscc-path requires index → not set.
    assert "data-imscc-path" not in out


def test_rewrite_is_deterministic_across_runs():
    bundle = CourseBundle(
        course={"id": 1, "name": "C"},
        attachments=[{"id": 99, "display_name": "x.jpg", "filename": "x.jpg", "folder_id": 1}],
        folders=[{"id": 1, "full_name": "course files"}],
    )
    body = '<img src="/courses/1/files/99" alt="x"/>'
    a = rewrite_canvas_links_wxr(body, "1", **_empty_lookups(), bundle=bundle)
    b = rewrite_canvas_links_wxr(body, "1", **_empty_lookups(), bundle=bundle)
    assert a == b
