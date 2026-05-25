"""IMSCC ``web_resources/`` → Moodle files.xml + binary embedding.

These tests exercise the new ``imscc_path`` build-time merge in
``build_moodle_backup``: the file index, the attachment-to-rel-path
matcher, and the end-to-end backup contents (files.xml entries, embedded
binary at ``files/<ab>/<sha1>``, and the activity's ``inforef.xml``).
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import tarfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from lxml import etree

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle import build_moodle_backup
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import build_plan
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.moodle.files import (
    ImsccFileIndex,
    _attachment_rel_path,
    _split_filepath,
    build_resource_filerefs,
    rewrite_pluginfile_html,
)
from canvas_export.model.course import Attachment, Folder
from canvas_export.package.moodle_writer import MoodleBackupWriter

PDF_BODY = b"%PDF-1.4 fake-syllabus-bytes\n"
PDF_SHA1 = hashlib.sha1(PDF_BODY).hexdigest()


def _write_imscc(path: Path, entries: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for arc, data in entries.items():
            zf.writestr(arc, data)
    return path


def _bundle_contents(target: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    with tarfile.open(target, "r:gz") as tf:
        for m in tf.getmembers():
            if m.isfile():
                out[m.name] = tf.extractfile(m).read()
    return out


# --------------------------------------------------------------------------- #
# Unit tests for the path-resolution helpers.                                 #
# --------------------------------------------------------------------------- #


def test_attachment_rel_path_strips_root_folder():
    folders = {
        "1": Folder({"id": 1, "full_name": "course files"}),
        "2": Folder({"id": 2, "full_name": "course files/Week 1"}),
        "3": Folder({"id": 3, "full_name": "course files/Week 1/Readings"}),
    }
    att_root = Attachment({"id": 10, "display_name": "syllabus.pdf", "folder_id": 1})
    att_sub = Attachment({"id": 11, "display_name": "intro.pdf", "folder_id": 2})
    att_deep = Attachment({"id": 12, "display_name": "ch1.pdf", "folder_id": 3})

    assert _attachment_rel_path(att_root, folders) == "syllabus.pdf"
    assert _attachment_rel_path(att_sub, folders) == "Week 1/intro.pdf"
    assert _attachment_rel_path(att_deep, folders) == "Week 1/Readings/ch1.pdf"


def test_attachment_rel_path_returns_none_when_unknown():
    folders: dict[str, Folder] = {}
    att = Attachment({"id": 1, "display_name": "x.pdf", "folder_id": 99})
    assert _attachment_rel_path(att, folders) is None

    att_no_folder = Attachment({"id": 2, "display_name": "x.pdf", "folder_id": None})
    assert _attachment_rel_path(att_no_folder, folders) is None


def test_split_filepath_divides_dir_and_filename():
    assert _split_filepath("syllabus.pdf") == ("/", "syllabus.pdf")
    assert _split_filepath("Week 1/syllabus.pdf") == ("/Week 1/", "syllabus.pdf")
    assert _split_filepath("Week 1/Readings/ch1.pdf") == (
        "/Week 1/Readings/",
        "ch1.pdf",
    )


# --------------------------------------------------------------------------- #
# IMSCC index.                                                                #
# --------------------------------------------------------------------------- #


def test_imscc_index_skips_non_web_resources(tmp_path):
    src = _write_imscc(
        tmp_path / "course.imscc",
        {
            "imsmanifest.xml": b"<manifest/>",
            "wiki_content/home.html": b"<html></html>",
            "web_resources/Week 1/syllabus.pdf": PDF_BODY,
            "web_resources/img.png": b"\x89PNG fake",
        },
    )
    with ImsccFileIndex(src) as idx:
        assert len(idx) == 2
        # contenthash now filled lazily by embed(); the index keeps cheap
        # metadata only — exercise the path with a throwaway writer.
        from canvas_export.package.moodle_writer import MoodleBackupWriter

        with MoodleBackupWriter(tmp_path / "throwaway.mbz") as w:
            entry = idx.lookup("Week 1/syllabus.pdf")
            assert entry is not None
            contenthash, size = idx.embed(w, entry)
            assert contenthash == PDF_SHA1
            assert size == len(PDF_BODY)
        assert idx.lookup("img.png").mimetype == "image/png"
        assert idx.lookup("missing.pdf") is None


# --------------------------------------------------------------------------- #
# End-to-end: build a .mbz with the IMSCC merged in.                          #
# --------------------------------------------------------------------------- #


@pytest.fixture
def bundle_with_resource(fixture_bundle: CourseBundle) -> CourseBundle:
    """Append a module_item that links the existing Syllabus.pdf attachment.

    The shared ``fixture_bundle`` carries a folder + attachment but no
    Attachment-typed module_item, so the planner doesn't normally turn it
    into a mod_resource. This patched bundle does. We deep-copy the items
    list because the conftest fixture aliases the module-level constant.
    """
    items = copy.deepcopy(fixture_bundle.module_items)
    items.append(
        {
            "id": 3010,
            "context_module_id": 4001,
            "content_type": "Attachment",
            "content_id": 12345,
            "title": "Course Syllabus",
            "position": 6,
            "indent": 0,
            "url": None,
            "new_tab": False,
            "workflow_state": "active",
            "completion_requirement": None,
        }
    )
    fixture_bundle.module_items = items
    return fixture_bundle


def test_build_resource_filerefs_matches_attachment_to_imscc(tmp_path, bundle_with_resource):
    src = _write_imscc(
        tmp_path / "course.imscc",
        {"web_resources/Week 1/Syllabus.pdf": PDF_BODY},
    )
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas("101", ids)
    plan = build_plan(bundle_with_resource, refs, ids)

    target = tmp_path / "out.mbz"
    with ImsccFileIndex(src) as idx, MoodleBackupWriter(target) as w:
        result = build_resource_filerefs(w, bundle_with_resource, plan, idx, ids)

    assert len(result) == 1
    file_ref = next(iter(result.values()))
    assert file_ref.contenthash == PDF_SHA1
    assert file_ref.component == "mod_resource"
    assert file_ref.filearea == "content"
    assert file_ref.itemid == 0
    assert file_ref.filepath == "/Week 1/"
    assert file_ref.filename == "Syllabus.pdf"
    assert file_ref.filesize == len(PDF_BODY)
    assert file_ref.mimetype == "application/pdf"


def test_full_mbz_embeds_binary_and_files_xml_entry(tmp_path, bundle_with_resource):
    src = _write_imscc(
        tmp_path / "course.imscc",
        {"web_resources/Week 1/Syllabus.pdf": PDF_BODY},
    )

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, bundle_with_resource, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)

    binary_arcname = f"files/{PDF_SHA1[:2]}/{PDF_SHA1}"
    assert binary_arcname in contents
    assert contents[binary_arcname] == PDF_BODY

    files_xml = etree.fromstring(contents["files.xml"])
    files = files_xml.findall("file")
    assert len(files) == 1
    f = files[0]
    assert f.findtext("contenthash") == PDF_SHA1
    assert f.findtext("component") == "mod_resource"
    assert f.findtext("filearea") == "content"
    assert f.findtext("filename") == "Syllabus.pdf"
    assert f.findtext("filepath") == "/Week 1/"
    assert int(f.findtext("filesize")) == len(PDF_BODY)
    file_id = f.get("id")

    inforef_path = next(
        n for n in contents if n.endswith("/inforef.xml") and b"<file>" in contents[n]
    )
    inforef = etree.fromstring(contents[inforef_path])
    assert inforef.find("fileref/file/id").text == file_id


def test_unmatched_resource_falls_back_to_metadata_only(tmp_path, bundle_with_resource):
    # IMSCC has no matching path → resource emits the legacy "file content
    # not included" intro and no files.xml entry.
    src = _write_imscc(
        tmp_path / "course.imscc",
        {"web_resources/Other/something_else.pdf": b"unrelated"},
    )

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, bundle_with_resource, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    files_xml = etree.fromstring(contents["files.xml"])
    assert files_xml.findall("file") == []

    resource_xml = next(
        etree.fromstring(b) for n, b in contents.items() if n.endswith("/resource.xml")
    )
    intro = resource_xml.find("resource/intro").text or ""
    assert "file content not included" in intro


def test_no_imscc_path_keeps_metadata_only_default(tmp_path, bundle_with_resource):
    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, bundle_with_resource, filename="101.mbz")

    contents = _bundle_contents(target)
    assert not any(n.startswith("files/") for n in contents)
    files_xml = etree.fromstring(contents["files.xml"])
    assert files_xml.findall("file") == []


def test_include_files_flag_reflects_embedding(tmp_path, bundle_with_resource):
    # Moodle 4.5's restore branches on <include_files> in moodle_backup.xml:
    # when 0, it skips the files/<ab>/<sha1> pool and looks up contenthashes
    # in the target's existing mdl_files instead. New contenthashes then
    # silently fail with "Missing file in backup". Must be 1 whenever the
    # .mbz actually ships binaries.
    src = _write_imscc(
        tmp_path / "course.imscc",
        {"web_resources/Week 1/Syllabus.pdf": PDF_BODY},
    )

    target_embedded = tmp_path / "with.mbz"
    with MoodleBackupWriter(target_embedded) as w:
        build_moodle_backup(w, bundle_with_resource, filename="with.mbz", imscc_path=src)

    target_bare = tmp_path / "without.mbz"
    with MoodleBackupWriter(target_bare) as w:
        build_moodle_backup(w, bundle_with_resource, filename="without.mbz")

    embedded_xml = etree.fromstring(_bundle_contents(target_embedded)["moodle_backup.xml"])
    bare_xml = etree.fromstring(_bundle_contents(target_bare)["moodle_backup.xml"])
    assert embedded_xml.findtext("information/include_files") == "1"
    assert bare_xml.findtext("information/include_files") == "0"


# --------------------------------------------------------------------------- #
# HTML pluginfile rewrite (mod_page Phase 1).                                 #
# --------------------------------------------------------------------------- #

PNG_BODY = b"\x89PNG\r\n\x1a\nfake-png-bytes\n"
PNG_SHA1 = hashlib.sha1(PNG_BODY).hexdigest()


@contextlib.contextmanager
def _index_with(tmp_path: Path, **entries: bytes) -> Iterator[ImsccFileIndex]:
    src = _write_imscc(tmp_path / "course.imscc", entries)
    with ImsccFileIndex(src) as idx:
        yield idx


def test_rewrite_html_handles_imscc_token_url(tmp_path, fixture_bundle):
    html = '<p><img src="$IMS-CC-FILEBASE$/Module%20images/foo.png" alt="x"></p>'
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Module images/foo.png": PNG_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "@@PLUGINFILE@@/Module%20images/foo.png" in out_html
    assert "$IMS-CC-FILEBASE$" not in out_html
    assert len(refs) == 1
    assert refs[0].contenthash == PNG_SHA1
    assert refs[0].filepath == "/Module images/"
    assert refs[0].filename == "foo.png"
    assert refs[0].component == "mod_page"


def test_rewrite_html_handles_canvas_absolute_file_url(tmp_path, fixture_bundle):
    # fixture_bundle's attachment 12345 is "Syllabus.pdf" in folder "Week 1".
    html = (
        '<p>Download: <a href="https://canvas.example.com/courses/101/files/12345/download">'
        "syllabus</a></p>"
    )
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Week 1/Syllabus.pdf": PDF_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "@@PLUGINFILE@@/Week%201/Syllabus.pdf" in out_html
    assert "canvas.example.com" not in out_html
    assert len(refs) == 1


def test_rewrite_html_replaces_canvas_equation_image_with_mathjax_latex(tmp_path, fixture_bundle):
    # Canvas inline math: an <img class="equation_image"> with the raw LaTeX
    # in data-equation-content (and title/alt). Replace with `\( … \)` so
    # Moodle 4.5's MathJax filter renders it client-side.
    html = (
        "<p>Propanoic Acid, "
        '<img class="equation_image" '
        'title="K_a = 1.3 \\times 10^{-5}" '
        'src="/equation_images/K_a%2520%253D%25201.3%2520%255Ctimes%252010%255E%257B-5%257D" '
        'alt="LaTeX: K_a = 1.3 \\times 10^{-5}" '
        'data-equation-content="K_a = 1.3 \\times 10^{-5}">'
        " is the stronger acid.</p>"
    )
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Week 1/Syllabus.pdf": PDF_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="question",
            filearea="questiontext",
            itemid=42,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "\\( K_a = 1.3 \\times 10^{-5} \\)" in out_html
    assert "equation_image" not in out_html
    assert "/equation_images/" not in out_html
    # Surrounding text and tail are preserved.
    assert "Propanoic Acid," in out_html
    assert "is the stronger acid." in out_html
    assert refs == []


def test_rewrite_html_equation_image_falls_back_to_title_then_alt(tmp_path, fixture_bundle):
    # Older Canvas exports occasionally omit data-equation-content. We still
    # recover the LaTeX from title; failing that, from the alt's "LaTeX: " prefix.
    html_title = '<p><img class="equation_image" title="x^2 + y^2" src="/equation_images/x"></p>'
    html_alt = '<p><img class="equation_image" alt="LaTeX: a + b" src="/equation_images/x"></p>'
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Week 1/Syllabus.pdf": PDF_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_title, _ = rewrite_pluginfile_html(
            w,
            html_title,
            contextid=1,
            component="question",
            filearea="questiontext",
            itemid=1,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
        out_alt, _ = rewrite_pluginfile_html(
            w,
            html_alt,
            contextid=1,
            component="question",
            filearea="questiontext",
            itemid=2,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "\\( x^2 + y^2 \\)" in out_title
    assert "\\( a + b \\)" in out_alt


def test_rewrite_html_handles_assessment_question_url_via_aq_attachments(tmp_path, fixture_bundle):
    # cd2 has an AssessmentQuestion-context attachment for this file id, so
    # the resolver maps it straight to ``assessment_questions/<display_name>``.
    bundle = copy.deepcopy(fixture_bundle)
    bundle.assessment_question_attachments = [
        {
            "id": 2027153,
            "display_name": "R1_Q1_Rxn01.jpg",
            "filename": "R1_Q1_Rxn01.jpg",
            "folder_id": None,
        }
    ]
    html = (
        '<p><img src="/assessment_questions/872077/files/2027153/download?'
        'verifier=abc" alt="R1_Q1_Rxn01.jpg" width="350" height="50"></p>'
    )
    target = tmp_path / "out.mbz"
    with (
        _index_with(
            tmp_path,
            **{"web_resources/assessment_questions/R1_Q1_Rxn01.jpg": PDF_BODY},
        ) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="question",
            filearea="questiontext",
            itemid=42,
            index=idx,
            bundle=bundle,
            ids=MoodleIdAllocator(),
        )
    assert "@@PLUGINFILE@@/assessment_questions/R1_Q1_Rxn01.jpg" in out_html
    assert "/assessment_questions/872077/files/2027153" not in out_html
    assert len(refs) == 1
    assert refs[0].filepath == "/assessment_questions/"
    assert refs[0].filename == "R1_Q1_Rxn01.jpg"


def test_rewrite_html_assessment_question_url_falls_back_to_alt_attribute(tmp_path, fixture_bundle):
    # When cd2 has no matching AQ attachment (the URL's aq_id/file_id were
    # preserved verbatim from an upstream course-copy), the imscc still ships
    # the blob at ``assessment_questions/<filename>`` and the ``alt`` attribute
    # matches the filename — recover the rel-path that way.
    html = (
        '<p><img src="/assessment_questions/872077/files/2027153/download?'
        'verifier=abc" alt="R1_Q1_Rxn01.jpg" width="350" height="50"></p>'
    )
    target = tmp_path / "out.mbz"
    with (
        _index_with(
            tmp_path,
            **{"web_resources/assessment_questions/R1_Q1_Rxn01.jpg": PDF_BODY},
        ) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="question",
            filearea="questiontext",
            itemid=42,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "@@PLUGINFILE@@/assessment_questions/R1_Q1_Rxn01.jpg" in out_html
    assert "/assessment_questions/872077/files/2027153" not in out_html
    assert len(refs) == 1


def test_rewrite_html_assessment_question_url_no_alt_match_left_alone(tmp_path, fixture_bundle):
    # alt is empty / doesn't match the imscc → leave the URL untouched.
    html = '<p><img src="/assessment_questions/1/files/2/download" alt=""></p>'
    target = tmp_path / "out.mbz"
    with (
        _index_with(
            tmp_path,
            **{"web_resources/assessment_questions/something_else.jpg": PDF_BODY},
        ) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="question",
            filearea="questiontext",
            itemid=42,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "/assessment_questions/1/files/2/download" in out_html
    assert refs == []


def test_rewrite_html_handles_relative_canvas_url(tmp_path, fixture_bundle):
    html = '<a href="/courses/101/files/12345/preview?verifier=abc">x</a>'
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Week 1/Syllabus.pdf": PDF_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "@@PLUGINFILE@@/Week%201/Syllabus.pdf" in out_html
    assert len(refs) == 1


def test_rewrite_html_leaves_unknown_urls_alone(tmp_path, fixture_bundle):
    html = (
        '<p><a href="https://example.com/external.pdf">ext</a>'
        '<img src="/courses/999/files/88888/preview"></p>'  # unknown file id
    )
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Week 1/Syllabus.pdf": PDF_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "https://example.com/external.pdf" in out_html
    assert "/courses/999/files/88888/preview" in out_html
    assert refs == []


def test_rewrite_html_falls_back_to_data_old_link_for_instfs_img(tmp_path, fixture_bundle):
    # Shape Canvas emits for images embedded in New Quizzes: an inst-fs `src`
    # we can't resolve, plus a `data-old-link` that carries the real Canvas
    # file id in the familiar /courses/<cid>/files/<fid> form.
    html = (
        '<img src="https://inst-fs-yul-prod.inscloudgate.net/files/'
        '1e051dc8-99cf-4fe5-aa72-ea139f7668d7/Screenshot.png?token=opaque" '
        'alt="Screenshot 1" '
        'data-old-link="/courses/101/files/12345/preview?verifier=abc">'
    )
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Week 1/Syllabus.pdf": PDF_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="question",
            filearea="questiontext",
            itemid=42,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "@@PLUGINFILE@@/Week%201/Syllabus.pdf" in out_html
    assert "inst-fs-yul-prod" not in out_html
    # Used the fallback → the stale data-old-link is dropped.
    assert "data-old-link" not in out_html
    assert len(refs) == 1
    assert refs[0].contenthash == PDF_SHA1
    assert refs[0].component == "question"
    assert refs[0].filearea == "questiontext"


def test_rewrite_html_keeps_data_old_link_when_primary_url_resolves(tmp_path, fixture_bundle):
    # If the primary src/href already resolves we don't touch data-old-link —
    # the fix is strictly a fallback path, not a sweeping attribute cleanup.
    html = (
        '<img src="/courses/101/files/12345/preview" '
        'data-old-link="/courses/101/files/12345/preview">'
    )
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Week 1/Syllabus.pdf": PDF_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "@@PLUGINFILE@@/Week%201/Syllabus.pdf" in out_html
    assert 'data-old-link="/courses/101/files/12345/preview"' in out_html
    assert len(refs) == 1


def test_rewrite_html_leaves_instfs_img_alone_when_data_old_link_unknown(tmp_path, fixture_bundle):
    # inst-fs src + data-old-link whose file id isn't in attachments_by_id →
    # element is left untouched, no FileRef, no exception.
    html = (
        '<img src="https://inst-fs-yul-prod.inscloudgate.net/files/uuid/x.png?token=t" '
        'data-old-link="/courses/101/files/99999/preview">'
    )
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Week 1/Syllabus.pdf": PDF_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "@@PLUGINFILE@@" not in out_html
    assert "inst-fs-yul-prod" in out_html
    assert 'data-old-link="/courses/101/files/99999/preview"' in out_html
    assert refs == []


def test_rewrite_html_falls_back_to_data_old_link_for_anchor_href(tmp_path, fixture_bundle):
    # Same fallback works for <a href> as for <img src>.
    html = (
        '<a href="https://inst-fs-yul-prod.inscloudgate.net/files/uuid/y.pdf?token=t" '
        'data-old-link="/courses/101/files/12345/download">syllabus</a>'
    )
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Week 1/Syllabus.pdf": PDF_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert "@@PLUGINFILE@@/Week%201/Syllabus.pdf" in out_html
    assert "inst-fs-yul-prod" not in out_html
    assert "data-old-link" not in out_html
    assert len(refs) == 1


def test_rewrite_html_collapses_repeated_references(tmp_path, fixture_bundle):
    # Two <img> tags pointing at the same file → one FileRef, one embed.
    html = (
        '<img src="$IMS-CC-FILEBASE$/Module%20images/foo.png">'
        '<img src="$IMS-CC-FILEBASE$/Module%20images/foo.png">'
    )
    target = tmp_path / "out.mbz"
    with (
        _index_with(tmp_path, **{"web_resources/Module images/foo.png": PNG_BODY}) as idx,
        MoodleBackupWriter(target) as w,
    ):
        out_html, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
        )
    assert out_html.count("@@PLUGINFILE@@/Module%20images/foo.png") == 2
    assert len(refs) == 1


def test_rewrite_html_is_deterministic(tmp_path, fixture_bundle):
    # Two runs over the same input must produce identical output. Critical for
    # the package/* writers' byte-stability invariant.
    html = '<p><img src="$IMS-CC-FILEBASE$/Module%20images/foo.png"></p>'
    with _index_with(tmp_path, **{"web_resources/Module images/foo.png": PNG_BODY}) as idx:
        with MoodleBackupWriter(tmp_path / "a.mbz") as wa:
            out_a, _ = rewrite_pluginfile_html(
                wa,
                html,
                contextid=777,
                component="mod_page",
                filearea="content",
                itemid=0,
                index=idx,
                bundle=fixture_bundle,
                ids=MoodleIdAllocator(),
            )
        with MoodleBackupWriter(tmp_path / "b.mbz") as wb:
            out_b, _ = rewrite_pluginfile_html(
                wb,
                html,
                contextid=777,
                component="mod_page",
                filearea="content",
                itemid=0,
                index=idx,
                bundle=fixture_bundle,
                ids=MoodleIdAllocator(),
            )
    assert out_a == out_b


def test_full_mbz_rewrites_page_body_and_emits_filerefs(tmp_path, fixture_bundle):
    # End-to-end through build_moodle_backup: fixture page "Welcome" gets an
    # <img> pointing at a known web_resources blob; after build, files.xml
    # carries a mod_page entry, the binary is embedded, and the page content
    # uses @@PLUGINFILE@@.
    img_arc = "web_resources/Module images/welcome.png"
    src = _write_imscc(tmp_path / "course.imscc", {img_arc: PNG_BODY})

    # Patch fixture_bundle to give "Welcome" page a body with an inline image.
    pages = copy.deepcopy(fixture_bundle.pages)
    for p in pages:
        if p["title"] == "Welcome":
            p["body"] = (
                "<p>Hi class!</p>"
                '<p><img src="$IMS-CC-FILEBASE$/Module%20images/welcome.png" alt="hi"></p>'
            )
            break
    fixture_bundle.pages = pages
    # The fixture's "Week 1" folder is in course files; ensure we don't break it.

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    binary_arcname = f"files/{PNG_SHA1[:2]}/{PNG_SHA1}"
    assert binary_arcname in contents

    files_xml = etree.fromstring(contents["files.xml"])
    mod_page_files = [f for f in files_xml.findall("file") if f.findtext("component") == "mod_page"]
    assert len(mod_page_files) == 1
    assert mod_page_files[0].findtext("filename") == "welcome.png"
    assert mod_page_files[0].findtext("filearea") == "content"

    page_xml = next(
        etree.fromstring(b)
        for n, b in contents.items()
        if n.endswith("/page.xml") and b"Hi class" in b
    )
    content = page_xml.find("page/content").text or ""
    assert "@@PLUGINFILE@@/Module%20images/welcome.png" in content
    assert "$IMS-CC-FILEBASE$" not in content


def test_full_mbz_rewrites_assignment_intro(tmp_path, fixture_bundle):
    # The fixture's "First Essay" assignment is the canonical mod_assign target.
    # Inject an inline image into its description and confirm files.xml carries
    # a mod_assign:intro row + the activity's inforef.xml references it.
    img_arc = "web_resources/Module images/essay.png"
    src = _write_imscc(tmp_path / "course.imscc", {img_arc: PNG_BODY})

    assignments = copy.deepcopy(fixture_bundle.assignments)
    for a in assignments:
        if a.get("name") == "First Essay" or a.get("title") == "First Essay":
            a["description"] = (
                "<p>See the rubric.</p>"
                '<p><img src="$IMS-CC-FILEBASE$/Module%20images/essay.png" alt="rubric"></p>'
            )
            break
    fixture_bundle.assignments = assignments

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    files_xml = etree.fromstring(contents["files.xml"])
    intro_files = [
        f
        for f in files_xml.findall("file")
        if f.findtext("component") == "mod_assign" and f.findtext("filearea") == "intro"
    ]
    assert len(intro_files) == 1
    assert intro_files[0].findtext("filename") == "essay.png"
    file_id = intro_files[0].get("id")

    assign_xml = next(etree.fromstring(b) for n, b in contents.items() if n.endswith("/assign.xml"))
    intro = assign_xml.find("assign/intro").text or ""
    assert "@@PLUGINFILE@@/Module%20images/essay.png" in intro

    # The activity's inforef.xml carries the new file id.
    assign_dir = next(n for n in contents if n.endswith("/assign.xml")).rsplit("/", 1)[0]
    inforef = etree.fromstring(contents[f"{assign_dir}/inforef.xml"])
    assert inforef.find("fileref/file/id").text == file_id


def test_full_mbz_rewrites_course_summary(tmp_path, fixture_bundle):
    # The fixture course's syllabus_body becomes course summary. Inject an
    # inline image and confirm files.xml carries a course:summary row at the
    # course contextid, and course/inforef.xml's fileref references it.
    img_arc = "web_resources/Module images/syllabus-banner.png"
    src = _write_imscc(tmp_path / "course.imscc", {img_arc: PNG_BODY})

    fixture_bundle.course["syllabus_body"] = (
        "<p>Read the materials.</p>"
        '<p><img src="$IMS-CC-FILEBASE$/Module%20images/syllabus-banner.png"></p>'
    )

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    files_xml = etree.fromstring(contents["files.xml"])
    summary_files = [
        f
        for f in files_xml.findall("file")
        if f.findtext("component") == "course" and f.findtext("filearea") == "summary"
    ]
    assert len(summary_files) == 1
    assert summary_files[0].findtext("filename") == "syllabus-banner.png"
    file_id = summary_files[0].get("id")

    course_xml = etree.fromstring(contents["course/course.xml"])
    summary = course_xml.find("summary").text or ""
    assert "@@PLUGINFILE@@/Module%20images/syllabus-banner.png" in summary

    course_inforef = etree.fromstring(contents["course/inforef.xml"])
    assert course_inforef.find("fileref/file/id").text == file_id


def test_full_mbz_rewrites_quiz_description(tmp_path, fixture_bundle):
    # The fixture's "Pop Quiz" lands in mod_quiz. Inline image in its description
    # should produce a mod_quiz:intro:0 row in files.xml plus the activity's
    # inforef.xml fileref.
    img_arc = "web_resources/Module images/quiz-banner.png"
    src = _write_imscc(tmp_path / "course.imscc", {img_arc: PNG_BODY})

    quizzes = copy.deepcopy(fixture_bundle.quizzes)
    for q in quizzes:
        if q.get("title") == "Pop Quiz":
            q["description"] = (
                "<p>Quick check.</p>"
                '<p><img src="$IMS-CC-FILEBASE$/Module%20images/quiz-banner.png"></p>'
            )
            break
    fixture_bundle.quizzes = quizzes

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    files_xml = etree.fromstring(contents["files.xml"])
    intro_files = [
        f
        for f in files_xml.findall("file")
        if f.findtext("component") == "mod_quiz" and f.findtext("filearea") == "intro"
    ]
    assert len(intro_files) == 1
    assert intro_files[0].findtext("filename") == "quiz-banner.png"
    file_id = intro_files[0].get("id")

    quiz_xml = next(etree.fromstring(b) for n, b in contents.items() if n.endswith("/quiz.xml"))
    intro = quiz_xml.find("quiz/intro").text or ""
    assert "@@PLUGINFILE@@/Module%20images/quiz-banner.png" in intro

    quiz_dir = next(n for n in contents if n.endswith("/quiz.xml")).rsplit("/", 1)[0]
    inforef = etree.fromstring(contents[f"{quiz_dir}/inforef.xml"])
    assert inforef.find("fileref/file/id").text == file_id


def test_full_mbz_rewrites_question_stem(tmp_path, fixture_bundle):
    # Inline image in a MCQ stem (question_text) should produce a
    # question:questiontext row in files.xml under the course context, and the
    # rewritten URL should appear inside questions.xml.
    img_arc = "web_resources/Module images/stem.png"
    src = _write_imscc(tmp_path / "course.imscc", {img_arc: PNG_BODY})

    qqs = copy.deepcopy(fixture_bundle.quiz_questions)
    for q in qqs:
        if q["id"] == 8001:
            qd = json.loads(q["question_data"])
            qd["question_text"] = (
                '<p>What\'s 2+2?</p><p><img src="$IMS-CC-FILEBASE$/Module%20images/stem.png"></p>'
            )
            q["question_data"] = json.dumps(qd)
            break
    fixture_bundle.quiz_questions = qqs

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    files_xml = etree.fromstring(contents["files.xml"])
    stem_files = [
        f
        for f in files_xml.findall("file")
        if f.findtext("component") == "question" and f.findtext("filearea") == "questiontext"
    ]
    assert len(stem_files) == 1
    assert stem_files[0].findtext("filename") == "stem.png"
    file_id = stem_files[0].get("id")

    questions_xml = etree.fromstring(contents["questions.xml"])
    stems = [el.text or "" for el in questions_xml.iter("questiontext")]
    assert any("@@PLUGINFILE@@/Module%20images/stem.png" in s for s in stems)

    course_inforef = etree.fromstring(contents["course/inforef.xml"])
    fileref_ids = [el.text for el in course_inforef.iterfind("fileref/file/id")]
    assert file_id in fileref_ids


def test_full_mbz_rewrites_mcq_answer_html(tmp_path, fixture_bundle):
    # An MCQ answer with html containing an inline image lands in the
    # question:answer filearea, itemid = the Moodle answer id.
    img_arc = "web_resources/Module images/four.png"
    src = _write_imscc(tmp_path / "course.imscc", {img_arc: PNG_BODY})

    qqs = copy.deepcopy(fixture_bundle.quiz_questions)
    for q in qqs:
        if q["id"] == 8001:
            qd = json.loads(q["question_data"])
            for ans in qd["answers"]:
                if ans["id"] == 200:
                    ans["html"] = '<p>4 <img src="$IMS-CC-FILEBASE$/Module%20images/four.png"></p>'
                    break
            q["question_data"] = json.dumps(qd)
            break
    fixture_bundle.quiz_questions = qqs

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    files_xml = etree.fromstring(contents["files.xml"])
    answer_files = [
        f
        for f in files_xml.findall("file")
        if f.findtext("component") == "question" and f.findtext("filearea") == "answer"
    ]
    assert len(answer_files) == 1
    assert answer_files[0].findtext("filename") == "four.png"

    questions_xml = etree.fromstring(contents["questions.xml"])
    answertexts = [el.text or "" for el in questions_xml.iter("answertext")]
    assert any("@@PLUGINFILE@@/Module%20images/four.png" in a for a in answertexts)


def test_full_mbz_rewrites_mcq_answer_feedback(tmp_path, fixture_bundle):
    # An MCQ answer's `comments` field becomes Moodle's per-answer <feedback>.
    # Inline image there lands in question:answerfeedback, itemid = answer id.
    img_arc = "web_resources/Module images/nope.png"
    src = _write_imscc(tmp_path / "course.imscc", {img_arc: PNG_BODY})

    qqs = copy.deepcopy(fixture_bundle.quiz_questions)
    for q in qqs:
        if q["id"] == 8001:
            qd = json.loads(q["question_data"])
            for ans in qd["answers"]:
                if ans["id"] == 100:  # the "3" distractor
                    ans["comments"] = (
                        '<p>Try again. <img src="$IMS-CC-FILEBASE$/Module%20images/nope.png"></p>'
                    )
                    break
            q["question_data"] = json.dumps(qd)
            break
    fixture_bundle.quiz_questions = qqs

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    files_xml = etree.fromstring(contents["files.xml"])
    fb_files = [
        f
        for f in files_xml.findall("file")
        if f.findtext("component") == "question" and f.findtext("filearea") == "answerfeedback"
    ]
    assert len(fb_files) == 1
    assert fb_files[0].findtext("filename") == "nope.png"


def test_full_mbz_rewrites_mcq_overall_correct_feedback(tmp_path, fixture_bundle):
    # Canvas correct_comments lands in Moodle's <correctfeedback>. Inline image
    # there should produce a question:correctfeedback row, itemid = question id.
    img_arc = "web_resources/Module images/great.png"
    src = _write_imscc(tmp_path / "course.imscc", {img_arc: PNG_BODY})

    qqs = copy.deepcopy(fixture_bundle.quiz_questions)
    for q in qqs:
        if q["id"] == 8001:
            qd = json.loads(q["question_data"])
            qd["correct_comments"] = (
                '<p>Nice. <img src="$IMS-CC-FILEBASE$/Module%20images/great.png"></p>'
            )
            q["question_data"] = json.dumps(qd)
            break
    fixture_bundle.quiz_questions = qqs

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    files_xml = etree.fromstring(contents["files.xml"])
    cf_files = [
        f
        for f in files_xml.findall("file")
        if f.findtext("component") == "question" and f.findtext("filearea") == "correctfeedback"
    ]
    assert len(cf_files) == 1
    assert cf_files[0].findtext("filename") == "great.png"

    questions_xml = etree.fromstring(contents["questions.xml"])
    cfs = [el.text or "" for el in questions_xml.iter("correctfeedback")]
    assert any("@@PLUGINFILE@@/Module%20images/great.png" in c for c in cfs)


# --------------------------------------------------------------------------- #
# ImsccFileIndex hash-lookup helpers (foreign-attachment recovery path).
# --------------------------------------------------------------------------- #


def test_imscc_index_lookup_member_by_hash_md5(tmp_path):
    """Md5 hex digest (32-hex) hits the matching IMSCC member."""
    body = b"hello world"
    src = _write_imscc(tmp_path / "course.imscc", {"web_resources/sub/a.png": body})
    md5 = hashlib.md5(body).hexdigest()
    with ImsccFileIndex(src) as idx:
        entry = idx.lookup_member_by_hash(md5)
        assert entry is not None
        assert entry.rel_path == "sub/a.png"


def test_imscc_index_lookup_member_by_hash_sha512(tmp_path):
    """Sha512 hex digest (128-hex) hits the matching IMSCC member."""
    body = b"newer file body"
    src = _write_imscc(tmp_path / "course.imscc", {"web_resources/b.png": body})
    sha = hashlib.sha512(body).hexdigest()
    with ImsccFileIndex(src) as idx:
        entry = idx.lookup_member_by_hash(sha)
        assert entry is not None
        assert entry.rel_path == "b.png"


def test_imscc_index_lookup_member_by_hash_lazy(tmp_path):
    """Hashing only fires for size-matched candidates first.

    With a size_hint, the implementation walks members of that size, hashes
    them, and returns on first match. Members of OTHER sizes are not
    hashed unless the fast path misses (rare).
    """
    src = _write_imscc(
        tmp_path / "course.imscc",
        {
            "web_resources/short.png": b"x" * 10,
            "web_resources/medium.png": b"y" * 100,
            "web_resources/long.png": b"z" * 1000,
        },
    )
    target_md5 = hashlib.md5(b"y" * 100).hexdigest()
    with ImsccFileIndex(src) as idx:
        entry = idx.lookup_member_by_hash(target_md5, size_hint=100)
        assert entry is not None
        assert entry.rel_path == "medium.png"
        # Only the matching-size member should have been hashed; the other
        # two stay un-hashed (lazy invariant).
        assert idx._hashed_rels == {"medium.png"}


def test_imscc_index_lookup_member_by_hash_caches(tmp_path):
    """Repeat lookups for the same hex are O(1) — second call reads zero blobs."""
    body = b"cacheable"
    src = _write_imscc(tmp_path / "course.imscc", {"web_resources/c.png": body})
    md5 = hashlib.md5(body).hexdigest()
    with ImsccFileIndex(src) as idx:
        idx.lookup_member_by_hash(md5)
        before = len(idx._hashed_rels)
        idx.lookup_member_by_hash(md5)
        assert len(idx._hashed_rels) == before  # no extra reads


def test_imscc_index_lookup_member_by_size_unique(tmp_path):
    """Returns the lone candidate at the given size, ``None`` when ambiguous."""
    src = _write_imscc(
        tmp_path / "course.imscc",
        {
            "web_resources/unique.png": b"a" * 50,
            "web_resources/dup1.png": b"b" * 100,
            "web_resources/dup2.png": b"c" * 100,  # same size as dup1
        },
    )
    with ImsccFileIndex(src) as idx:
        unique = idx.lookup_member_by_size_unique(50)
        assert unique is not None and unique.rel_path == "unique.png"
        # 100-byte size has two members → ambiguous → ``None``.
        assert idx.lookup_member_by_size_unique(100) is None
        # Missing size → ``None``.
        assert idx.lookup_member_by_size_unique(9999) is None


def test_rewrite_html_via_foreign_attachment_hash(tmp_path):
    """End-to-end: a URL referencing a master-course attachment id resolves
    via ``bundle.foreign_attachments`` + IMSCC content hash, even when the
    IMSCC's filename differs from the CD2 ``display_name`` (the typical
    Blueprint collision-suffix case)."""
    body = b"\x89PNG fake-master-course-png"
    md5 = hashlib.md5(body).hexdigest()
    # IMSCC member is renamed (e.g. master upload collided with a sibling).
    arc = "web_resources/assessment_questions/ex2_1_2_01-3.png"
    src = _write_imscc(tmp_path / "course.imscc", {arc: body})

    bundle = CourseBundle(course={"id": 1})
    bundle.foreign_attachments = [
        {
            "id": 17389639,  # master-course attachment id
            "display_name": "ex2_1_2_01.png",  # NOT the renamed IMSCC arc
            "filename": "ex2_1_2_01.png",
            "size": len(body),
            "md5": md5,
            "content_type": "image/png",
        }
    ]
    html = (
        '<p><img src="/assessment_questions/1063626/files/17389639/download'
        '?verifier=abc" alt=""></p>'
    )

    target = tmp_path / "out.mbz"
    with ImsccFileIndex(src) as idx, MoodleBackupWriter(target) as w:
        rewritten, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=11,
            component="question",
            filearea="questiontext",
            itemid=42,
            index=idx,
            bundle=bundle,
            ids=MoodleIdAllocator(),
            log_label="test",
        )

    assert "@@PLUGINFILE@@/assessment_questions/ex2_1_2_01-3.png" in rewritten
    assert len(refs) == 1
    assert refs[0].filename == "ex2_1_2_01-3.png"
    assert refs[0].filepath == "/assessment_questions/"


def test_rewrite_html_foreign_size_only_when_md5_null(tmp_path):
    """When CD2's ``md5`` column is null, the size-unique fallback fires."""
    body = b"sized content"
    arc = "web_resources/assessment_questions/img.png"
    src = _write_imscc(tmp_path / "course.imscc", {arc: body})

    bundle = CourseBundle(course={"id": 1})
    bundle.foreign_attachments = [
        {
            "id": 99,
            "display_name": "img.png",
            "filename": "img.png",
            "size": len(body),
            "md5": None,  # Older row, no hash recorded.
            "content_type": "image/png",
        }
    ]
    html = '<p><img src="/assessment_questions/1/files/99/download" alt=""></p>'

    target = tmp_path / "out.mbz"
    with ImsccFileIndex(src) as idx, MoodleBackupWriter(target) as w:
        rewritten, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=11,
            component="question",
            filearea="questiontext",
            itemid=1,
            index=idx,
            bundle=bundle,
            ids=MoodleIdAllocator(),
        )

    assert "@@PLUGINFILE@@/assessment_questions/img.png" in rewritten
    assert len(refs) == 1


def test_rewrite_html_foreign_skips_when_size_ambiguous(tmp_path):
    """Size-only fallback refuses to guess when multiple IMSCC members share
    the same byte-size and the display_name doesn't match any member; the
    URL is left unrewritten (no false-positive embed)."""
    src = _write_imscc(
        tmp_path / "course.imscc",
        {
            "web_resources/assessment_questions/a-1.png": b"x" * 32,
            "web_resources/assessment_questions/a-2.png": b"y" * 32,
        },
    )
    bundle = CourseBundle(course={"id": 1})
    bundle.foreign_attachments = [
        {
            "id": 7,
            # display_name "a.png" is NOT a member of the IMSCC (the
            # collision-renamed copies are a-1.png and a-2.png), so the
            # direct-lookup path falls through.
            "display_name": "a.png",
            "filename": "a.png",
            "size": 32,
            "md5": None,
            "content_type": "image/png",
        }
    ]
    html = '<p><img src="/assessment_questions/1/files/7/download" alt=""></p>'

    target = tmp_path / "out.mbz"
    with ImsccFileIndex(src) as idx, MoodleBackupWriter(target) as w:
        rewritten, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=11,
            component="question",
            filearea="questiontext",
            itemid=1,
            index=idx,
            bundle=bundle,
            ids=MoodleIdAllocator(),
        )

    # URL is preserved; no FileRef emitted.
    assert "/assessment_questions/1/files/7/download" in rewritten
    assert refs == []


def test_rewrite_html_aq_context_via_display_name_direct(tmp_path):
    """AQ-context media (audio/video referenced by /media_attachments_iframe/)
    typically has md5=None and a display_name matching the IMSCC blob path
    directly. The direct ``assessment_questions/<display_name>`` lookup wins
    before the hash/size fallbacks even need to fire."""
    body = b"AQ-context audio bytes"
    arc = "web_resources/assessment_questions/W04_B-1.mp3"
    src = _write_imscc(tmp_path / "course.imscc", {arc: body})

    bundle = CourseBundle(course={"id": 1})
    bundle.assessment_question_attachments = [
        {
            "id": 46016200,
            "display_name": "W04_B-1.mp3",
            "filename": "W04_B-1.mp3",
            "size": len(body),
            "md5": None,  # AQ rows often lack a hash entirely.
            "content_type": "audio/*",
            "file_state": "hidden",
        }
    ]
    html = '<iframe src="/media_attachments_iframe/46016200?type=video"></iframe>'

    target = tmp_path / "out.mbz"
    with ImsccFileIndex(src) as idx, MoodleBackupWriter(target) as w:
        rewritten, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=11,
            component="question",
            filearea="questiontext",
            itemid=1,
            index=idx,
            bundle=bundle,
            ids=MoodleIdAllocator(),
        )

    assert "@@PLUGINFILE@@/assessment_questions/W04_B-1.mp3" in rewritten
    assert len(refs) == 1
    # No hashing was needed — the display_name match resolved directly.
    assert idx._hashed_rels == set()


def test_rewrite_html_media_attachments_iframe_via_foreign(tmp_path):
    """``/media_attachments_iframe/<id>`` URLs route through the foreign
    fallback when the attachment's folder is null (Studio media)."""
    body = b"audio bytes"
    md5 = hashlib.md5(body).hexdigest()
    src = _write_imscc(tmp_path / "course.imscc", {"web_resources/m.mp4": body})
    bundle = CourseBundle(course={"id": 1})
    # Course-local row (in attachments) but folder_id is null — the existing
    # path resolver returns None, so the foreign-via-hash fallback takes over.
    bundle.attachments = [
        {
            "id": 555,
            "display_name": "m.mp4",
            "filename": "m.mp4",
            "folder_id": None,
            "size": len(body),
            "md5": md5,
            "content_type": "video/mp4",
        }
    ]
    html = '<iframe src="/media_attachments_iframe/555?type=video&embedded=true"></iframe>'

    target = tmp_path / "out.mbz"
    with ImsccFileIndex(src) as idx, MoodleBackupWriter(target) as w:
        rewritten, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=11,
            component="question",
            filearea="questiontext",
            itemid=1,
            index=idx,
            bundle=bundle,
            ids=MoodleIdAllocator(),
        )

    assert "@@PLUGINFILE@@/m.mp4" in rewritten
    assert len(refs) == 1


def test_full_mbz_rewrites_forum_intro(tmp_path, fixture_bundle):
    # Canvas discussion `message` lands in Moodle's forum `<intro>` field
    # (no real first post emitted — pre-enrollment exports skip student replies).
    # Inline image rewrites should produce a mod_forum:intro:0 filearea row.
    img_arc = "web_resources/Module images/intro.png"
    src = _write_imscc(tmp_path / "course.imscc", {img_arc: PNG_BODY})

    discussions = copy.deepcopy(fixture_bundle.discussions)
    for d in discussions:
        if d.get("title") == "Week 1 Discussion":
            d["message"] = (
                "<p>Introduce yourselves.</p>"
                '<p><img src="$IMS-CC-FILEBASE$/Module%20images/intro.png"></p>'
            )
            break
    fixture_bundle.discussions = discussions

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    files_xml = etree.fromstring(contents["files.xml"])
    intro_files = [
        f
        for f in files_xml.findall("file")
        if f.findtext("component") == "mod_forum" and f.findtext("filearea") == "intro"
    ]
    assert len(intro_files) == 1
    assert intro_files[0].findtext("filename") == "intro.png"
    file_id = intro_files[0].get("id")

    forum_xml = next(etree.fromstring(b) for n, b in contents.items() if n.endswith("/forum.xml"))
    intro = forum_xml.find("forum/intro").text or ""
    assert "@@PLUGINFILE@@/Module%20images/intro.png" in intro

    forum_dir = next(n for n in contents if n.endswith("/forum.xml")).rsplit("/", 1)[0]
    inforef = etree.fromstring(contents[f"{forum_dir}/inforef.xml"])
    assert inforef.find("fileref/file/id").text == file_id


# --------------------------------------------------------------------------- #
# Cross-content link rewrite (Canvas /courses/X/<kind>/<ident> →              #
# Moodle restore placeholder).                                                #
# --------------------------------------------------------------------------- #


def _link_targets_from(bundle: CourseBundle, course_id: str = "101"):
    ids = MoodleIdAllocator()
    refs = CourseRefs.from_canvas(course_id, ids)
    plan = build_plan(bundle, refs, ids)
    return plan, plan.link_targets


def test_rewrite_cross_content_page_link_emits_pageviewbyid_placeholder(tmp_path, fixture_bundle):
    plan, lt = _link_targets_from(fixture_bundle)
    welcome = next(a for a in plan.activities if a.canvas_kind == "page" and a.canvas_id == "1001")
    html = '<p>See <a href="/courses/101/pages/welcome">Welcome</a> for context.</p>'
    target = tmp_path / "out.mbz"
    with _index_with(tmp_path) as idx, MoodleBackupWriter(target) as w:
        out, refs = rewrite_pluginfile_html(
            w,
            html,
            contextid=777,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
            link_targets=lt,
        )
    assert f"$@PAGEVIEWBYID*{welcome.cmid}@$" in out
    assert "/courses/101/pages/welcome" not in out
    assert refs == []  # no file URLs in this html


def test_rewrite_cross_content_assignment_link_emits_assignviewbyid(tmp_path, fixture_bundle):
    plan, lt = _link_targets_from(fixture_bundle)
    assign = next(
        a for a in plan.activities if a.canvas_kind == "assignment" and a.canvas_id == "5001"
    )
    html = '<p><a href="/courses/101/assignments/5001">First Essay</a></p>'
    target = tmp_path / "out.mbz"
    with _index_with(tmp_path) as idx, MoodleBackupWriter(target) as w:
        out, _ = rewrite_pluginfile_html(
            w,
            html,
            contextid=1,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
            link_targets=lt,
        )
    assert f"$@ASSIGNVIEWBYID*{assign.cmid}@$" in out


def test_rewrite_cross_content_quiz_and_discussion_links(tmp_path, fixture_bundle):
    plan, lt = _link_targets_from(fixture_bundle)
    quiz = next(a for a in plan.activities if a.canvas_kind == "quiz" and a.canvas_id == "7001")
    disc = next(
        a for a in plan.activities if a.canvas_kind == "discussion" and a.canvas_id == "6001"
    )
    html = (
        '<a href="/courses/101/quizzes/7001">q</a>'
        '<a href="/courses/101/discussion_topics/6001">d</a>'
    )
    target = tmp_path / "out.mbz"
    with _index_with(tmp_path) as idx, MoodleBackupWriter(target) as w:
        out, _ = rewrite_pluginfile_html(
            w,
            html,
            contextid=1,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
            link_targets=lt,
        )
    assert f"$@QUIZVIEWBYID*{quiz.cmid}@$" in out
    assert f"$@FORUMVIEWBYID*{disc.cmid}@$" in out


def test_rewrite_cross_content_module_link_emits_coursesectionbyid(tmp_path, fixture_bundle):
    """A /modules/<id> URL must rewrite to the Moodle section placeholder."""
    plan, lt = _link_targets_from(fixture_bundle)
    week1 = next(s for s in plan.sections if s.name == "Week 1")
    html = '<p><a href="/courses/101/modules/4001">Week 1</a></p>'
    target = tmp_path / "out.mbz"
    with _index_with(tmp_path) as idx, MoodleBackupWriter(target) as w:
        out, _ = rewrite_pluginfile_html(
            w,
            html,
            contextid=1,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
            link_targets=lt,
        )
    assert f"$@COURSESECTIONBYID*{week1.sectionid}@$" in out
    assert "/courses/101/modules/4001" not in out


def test_rewrite_course_landing_urls_emit_courseviewbyid(tmp_path, fixture_bundle):
    """Bare /courses/<cid> and /courses/<cid>/modules (no id) → COURSEVIEWBYID."""
    _, lt = _link_targets_from(fixture_bundle)
    assert lt is not None
    courseid = lt.moodle_course_id
    html = (
        '<a href="/courses/101">home</a>'
        '<a href="/courses/101/modules">all modules</a>'
        '<a href="/courses/101/">trailing slash</a>'
    )
    target = tmp_path / "out.mbz"
    with _index_with(tmp_path) as idx, MoodleBackupWriter(target) as w:
        out, _ = rewrite_pluginfile_html(
            w,
            html,
            contextid=1,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
            link_targets=lt,
        )
    # All three URLs collapse to the same course-view placeholder.
    assert out.count(f"$@COURSEVIEWBYID*{courseid}@$") == 3
    assert "/courses/101" not in out


def test_rewrite_cross_content_unknown_slug_left_alone(tmp_path, fixture_bundle):
    _, lt = _link_targets_from(fixture_bundle)
    html = '<p><a href="/courses/101/pages/does-not-exist">x</a></p>'
    target = tmp_path / "out.mbz"
    with _index_with(tmp_path) as idx, MoodleBackupWriter(target) as w:
        out, _ = rewrite_pluginfile_html(
            w,
            html,
            contextid=1,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
            link_targets=lt,
        )
    assert "/courses/101/pages/does-not-exist" in out
    assert "PAGEVIEWBYID" not in out


def test_rewrite_cross_content_other_course_left_alone(tmp_path, fixture_bundle):
    """A cross-course Canvas URL (different cid) survives untouched — we have no remap for it."""
    _, lt = _link_targets_from(fixture_bundle)
    html = '<p><a href="/courses/999/pages/welcome">x</a></p>'
    target = tmp_path / "out.mbz"
    with _index_with(tmp_path) as idx, MoodleBackupWriter(target) as w:
        out, _ = rewrite_pluginfile_html(
            w,
            html,
            contextid=1,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
            link_targets=lt,
        )
    assert "/courses/999/pages/welcome" in out
    assert "PAGEVIEWBYID" not in out


def test_rewrite_cross_content_absolute_https_url_handled(tmp_path, fixture_bundle):
    """Pages exported from Canvas often use absolute URLs (https://canvas.example.com/...)."""
    plan, lt = _link_targets_from(fixture_bundle)
    welcome = next(a for a in plan.activities if a.canvas_kind == "page" and a.canvas_id == "1001")
    html = '<a href="https://canvas.example.com/courses/101/pages/welcome">Welcome</a>'
    target = tmp_path / "out.mbz"
    with _index_with(tmp_path) as idx, MoodleBackupWriter(target) as w:
        out, _ = rewrite_pluginfile_html(
            w,
            html,
            contextid=1,
            component="mod_page",
            filearea="content",
            itemid=0,
            index=idx,
            bundle=fixture_bundle,
            ids=MoodleIdAllocator(),
            link_targets=lt,
        )
    assert f"$@PAGEVIEWBYID*{welcome.cmid}@$" in out
    assert "canvas.example.com" not in out


def test_full_mbz_rewrites_page_to_page_link(tmp_path, fixture_bundle):
    """End-to-end: a page body that links to another page lands in the .mbz with the placeholder."""
    import copy

    pages = copy.deepcopy(fixture_bundle.pages)
    # Make the front page (1001) link to page 1002.
    for p in pages:
        if p["id"] == 1001:
            p["body"] = '<p>Start with <a href="/courses/101/pages/week-1-reading">Week 1</a>.</p>'
    fixture_bundle.pages = pages

    # Cross-content rewriting today rides on the same emitter gate as the
    # pluginfile rewrite — requires an IMSCC handle. Provide an empty one.
    src = _write_imscc(tmp_path / "course.imscc", {})

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    # Find the page.xml for the "Welcome" page.
    welcome_page_xml = None
    for name, data in contents.items():
        if name.endswith("/page.xml"):
            root = etree.fromstring(data)
            if root.find("page/name").text == "Welcome":
                welcome_page_xml = root
                break
    assert welcome_page_xml is not None
    content_el = welcome_page_xml.find("page/content")
    assert content_el is not None and content_el.text
    # The placeholder must reference the cmid of the "Week 1 Reading" page.
    week1_page_cmid: int | None = None
    for name in contents:
        if name.endswith("/page.xml"):
            root = etree.fromstring(contents[name])
            if root.find("page/name").text == "Week 1 Reading":
                # activities/page_<cmid>/page.xml — extract from the path.
                week1_page_cmid = int(name.split("/")[1].split("_")[1])
                break
    assert week1_page_cmid is not None
    assert f"$@PAGEVIEWBYID*{week1_page_cmid}@$" in content_el.text


def test_full_mbz_surfaces_wiki_front_page_in_section0_summary(tmp_path, fixture_bundle):
    """default_view='wiki' + a front page → section 0's summary holds the body.

    Moodle's course.summary only shows on the course catalogue page, not as
    landing content; section 0 renders at the top of the course view, which
    is the closest match to Canvas's home-page-as-landing behaviour.
    """
    import dataclasses

    bundle = dataclasses.replace(
        fixture_bundle,
        course={
            **fixture_bundle.course,
            "default_view": "wiki",
            "syllabus_body": "<p>Syllabus.</p>",
        },
        wiki={"id": 1, "front_page_url": "welcome"},
    )

    src = _write_imscc(tmp_path / "course.imscc", {})
    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)

    # Course summary still carries syllabus_body — front page moves elsewhere.
    course_xml = etree.fromstring(contents["course/course.xml"])
    assert "Syllabus." in (course_xml.find("summary").text or "")

    # Section 0's summary carries the front-page HTML.
    section0_xml_path = next(
        n
        for n in contents
        if n.startswith("sections/")
        and n.endswith("/section.xml")
        and etree.fromstring(contents[n]).find("number").text == "0"
    )
    section0 = etree.fromstring(contents[section0_xml_path])
    section_summary = section0.find("summary").text or ""
    assert "Hi class!" in section_summary


def test_full_mbz_section0_summary_empty_when_default_view_is_not_wiki(tmp_path, fixture_bundle):
    """default_view='modules' (default) → section 0 summary stays empty."""
    src = _write_imscc(tmp_path / "course.imscc", {})
    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)
    section0_xml_path = next(
        n
        for n in contents
        if n.startswith("sections/")
        and n.endswith("/section.xml")
        and etree.fromstring(contents[n]).find("number").text == "0"
    )
    section0 = etree.fromstring(contents[section0_xml_path])
    summary_el = section0.find("summary")
    # The front-page body must not bleed into section 0 when not in wiki mode.
    assert "Hi class!" not in (summary_el.text or "")


def test_section0_summary_embeds_inline_image_with_section_filearea(tmp_path, fixture_bundle):
    """Front-page body with an inline image → files.xml row at component=course, filearea=section."""
    import dataclasses

    img_arc = "web_resources/Module images/front-banner.png"
    src = _write_imscc(tmp_path / "course.imscc", {img_arc: PNG_BODY})

    pages = [
        {**p, "body": '<p>Hi! <img src="$IMS-CC-FILEBASE$/Module%20images/front-banner.png"></p>'}
        if p["id"] == 1001
        else p
        for p in fixture_bundle.pages
    ]
    bundle = dataclasses.replace(
        fixture_bundle,
        course={**fixture_bundle.course, "default_view": "wiki"},
        wiki={"id": 1, "front_page_url": "welcome"},
        pages=pages,
    )

    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, bundle, filename="101.mbz", imscc_path=src)

    contents = _bundle_contents(target)

    # files.xml has a row pinned to component=course, filearea=section.
    files_xml = etree.fromstring(contents["files.xml"])
    section_files = [
        f
        for f in files_xml.findall("file")
        if f.findtext("component") == "course" and f.findtext("filearea") == "section"
    ]
    assert len(section_files) == 1
    assert section_files[0].findtext("filename") == "front-banner.png"
    file_id = section_files[0].get("id")

    # The matching section's inforef.xml carries that file id.
    section_dir = next(
        n.rsplit("/", 1)[0]
        for n in contents
        if n.startswith("sections/")
        and n.endswith("/section.xml")
        and etree.fromstring(contents[n]).find("number").text == "0"
    )
    section_inforef = etree.fromstring(contents[f"{section_dir}/inforef.xml"])
    assert section_inforef.find("fileref/file/id").text == file_id
