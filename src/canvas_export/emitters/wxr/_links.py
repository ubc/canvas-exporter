"""Rewrite Canvas links and annotate file references in HTML for WordPress import.

WXR posts get imported into WordPress, which assigns its own permalinks. We
have no idea what URL structure the importing site uses, so we emit
slug-relative hrefs (``href="/<slug>/"``) for in-course content — those
resolve under WordPress's default pretty-permalink rules. Sites without
pretty permalinks (``?p=<id>`` style) will see broken links; document and
accept.

For Canvas file URLs (``/courses/{cid}/files/{fid}/...``) on ``<img>`` and
``<a>`` elements, we preserve the element intact (so ``src``,
``data-api-endpoint``, dimensions, etc. all survive) and inject three
``data-*`` attributes derived from cd2 attachment + folder rows:

- ``data-imscc-path`` — rel-path inside ``web_resources/``, computed from
  ``attachments.filename`` and ``folders.full_name``. Matches the imscc zip
  entry exactly, so a downstream importer can look up the binary directly.
- ``data-canvas-folder`` — verbatim ``folders.full_name`` (e.g.
  ``course files/Course Guide``).
- ``data-canvas-filename`` — verbatim ``attachments.display_name`` (the
  human-displayed name).

This replaces an earlier behaviour where ``<img>`` elements with Canvas file
URLs were squashed to ``<em>[image: alt]</em>`` placeholders, throwing away
every attribute the downstream importer relies on.
"""

from __future__ import annotations

import re

from lxml import html as lxml_html

from canvas_export.canvas_files import (
    AQ_RESOURCES_PREFIX,
    attachment_rel_path,
    extract_canvas_file_id,
)
from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle.files import ImsccFileIndex
from canvas_export.model.course import Attachment, Folder

# Cross-content rewrite targets the path portion of an attribute value (no
# surrounding quotes — that's what ``el.get(attr)`` returns).
_CROSS_CONTENT_PATH_RE = re.compile(
    r"^/courses/(?P<cid>\d+)/(?P<kind>pages|assignments|quizzes|discussion_topics)"
    r"/(?P<ident>[^/?#]+)"
)

_REWRITE_ATTRS = ("src", "href")


def rewrite_canvas_links_wxr(
    body: str,
    course_id: str,
    pages_by_url: dict[str, str],
    assigns_by_id: dict[str, str],
    quizzes_by_id: dict[str, str],
    discussions_by_id: dict[str, str],
    shadow_assignment_to_quiz_slug: dict[str, str] | None = None,
    shadow_assignment_to_discussion_slug: dict[str, str] | None = None,
    *,
    bundle: CourseBundle | None = None,
    index: ImsccFileIndex | None = None,
) -> str:
    """Rewrite Canvas cross-content links and annotate file references.

    Two passes folded into one lxml traversal:

    1. ``href="/courses/{cid}/(pages|assignments|quizzes|discussion_topics)/{ident}"``
       for in-course content becomes ``href="/<slug>/"``. Cross-course or
       unknown-target hrefs pass through unchanged.
    2. ``src`` / ``href`` matching ``/courses/{cid}/files/{fid}`` gets three
       ``data-*`` attributes injected (see module docstring) when ``bundle`` is
       supplied and the file id resolves to a cd2 attachment. The original
       attribute value is left alone.

    The shadow-redirect maps route Canvas's auto-created gradebook shadow
    assignments to the real quiz / discussion they wrap.

    Output is deterministic for a given DOM; re-runs are byte-identical.
    """
    if not body or not body.strip():
        return body

    quiz_shadow = shadow_assignment_to_quiz_slug or {}
    disc_shadow = shadow_assignment_to_discussion_slug or {}

    attachments_by_id: dict[str, Attachment] = {}
    folders_by_id: dict[str, Folder] = {}
    aq_attachments_by_id: dict[str, Attachment] = {}
    foreign_by_id: dict[str, dict] = {}
    if bundle is not None:
        attachments_by_id = {str(a["id"]): Attachment(a) for a in bundle.attachments}
        folders_by_id = {str(f["id"]): Folder(f) for f in bundle.folders}
        aq_attachments_by_id = {
            str(a["id"]): Attachment(a) for a in bundle.assessment_question_attachments
        }
        foreign_by_id = {str(a["id"]): a for a in bundle.foreign_attachments}

    # ``create_parent="div"`` keeps lxml from inventing <html>/<body> wrappers
    # around a partial-document Page body. The synthetic <div> is unwrapped
    # at serialisation time below.
    wrapper = lxml_html.fragment_fromstring(body, create_parent="div")

    for el in wrapper.iter():
        for attr in _REWRITE_ATTRS:
            val = el.get(attr)
            if not val:
                continue
            # 1) Cross-content rewrite (href only — <img src> never targets these).
            if attr == "href":
                m = _CROSS_CONTENT_PATH_RE.match(val)
                if m and m.group("cid") == course_id:
                    new_href = _resolve_cross_content_href(
                        m.group("kind"),
                        m.group("ident"),
                        pages_by_url=pages_by_url,
                        assigns_by_id=assigns_by_id,
                        quizzes_by_id=quizzes_by_id,
                        discussions_by_id=discussions_by_id,
                        quiz_shadow=quiz_shadow,
                        disc_shadow=disc_shadow,
                    )
                    if new_href is not None:
                        el.set(attr, new_href)
                        continue
            # 2) Canvas file URL → data-* annotations. Three-step resolution
            # so Blueprint-foreign and AQ-context refs also get annotated:
            #
            #   (a) Course-context attachment (folder known) — full annotation.
            #   (b) AQ-context attachment (no folder) — IMSCC path is
            #       ``assessment_questions/<filename>`` by Canvas convention.
            #   (c) Foreign Course-context (master-course copy) — find the
            #       matching IMSCC member by content hash (md5 or sha512 by
            #       length, size-only fallback when md5 is null).
            if bundle is None:
                continue
            file_id = extract_canvas_file_id(val)
            if file_id is None:
                continue
            att = attachments_by_id.get(file_id)
            if att is not None:
                # (a) Course-context: keep existing behaviour exactly.
                rel = attachment_rel_path(att, folders_by_id, use_filename=True)
                if rel is not None:
                    el.set("data-imscc-path", rel)
                if att.folder_id is not None:
                    folder = folders_by_id.get(att.folder_id)
                    if folder is not None:
                        el.set("data-canvas-folder", folder.full_name)
                el.set("data-canvas-filename", att.display_name)
                continue
            aq_att = aq_attachments_by_id.get(file_id)
            if aq_att is not None:
                # (b) AQ-context: the IMSCC packages these blobs at
                # ``web_resources/assessment_questions/<filename>``. Use the
                # url-encoded ``filename`` form so the annotation matches the
                # imscc zip arc verbatim.
                el.set(
                    "data-imscc-path",
                    f"{AQ_RESOURCES_PREFIX}/{aq_att.filename}",
                )
                el.set("data-canvas-filename", aq_att.display_name)
                continue
            foreign = foreign_by_id.get(file_id)
            if foreign is not None:
                # (c) Foreign — display_name is always available from cd2;
                # ``data-imscc-path`` requires the IMSCC for the content-hash
                # match against (potentially collision-renamed) entries.
                display_name = foreign.get("display_name")
                if isinstance(display_name, str):
                    el.set("data-canvas-filename", display_name)
                if index is not None:
                    h = foreign.get("md5")
                    size = foreign.get("size")
                    entry = None
                    if isinstance(h, str) and len(h) in (32, 128):
                        entry = index.lookup_member_by_hash(
                            h, size_hint=size if isinstance(size, int) else None
                        )
                    if entry is None and isinstance(size, int):
                        entry = index.lookup_member_by_size_unique(size)
                    if entry is not None:
                        el.set("data-imscc-path", entry.rel_path)

    # Re-serialise children of the synthetic <div> so we don't emit the
    # wrapper itself. method="html" matches the body's content type (HTML
    # inside a CDATA section, not XML).
    pieces: list[str] = []
    if wrapper.text:
        pieces.append(wrapper.text)
    for child in wrapper:
        pieces.append(lxml_html.tostring(child, encoding="unicode", method="html"))
    return "".join(pieces)


def _resolve_cross_content_href(
    kind: str,
    ident: str,
    *,
    pages_by_url: dict[str, str],
    assigns_by_id: dict[str, str],
    quizzes_by_id: dict[str, str],
    discussions_by_id: dict[str, str],
    quiz_shadow: dict[str, str],
    disc_shadow: dict[str, str],
) -> str | None:
    """Return ``/<slug>/`` for a known in-course target, or ``None`` to skip."""
    if kind == "pages" and ident in pages_by_url:
        return f"/{pages_by_url[ident]}/"
    if kind == "assignments":
        if ident in quiz_shadow:
            return f"/{quiz_shadow[ident]}/"
        if ident in disc_shadow:
            return f"/{disc_shadow[ident]}/"
        if ident in assigns_by_id:
            return f"/{assigns_by_id[ident]}/"
    if kind == "quizzes" and ident in quizzes_by_id:
        return f"/{quizzes_by_id[ident]}/"
    if kind == "discussion_topics" and ident in discussions_by_id:
        return f"/{discussions_by_id[ident]}/"
    return None
