"""Rewrite Canvas-style cross-content and file links for the static export.

Two independent passes:

1. **Cross-content** — ``href="/courses/{cid}/pages/{slug}"`` etc. rewritten
   to sibling-directory relative paths (e.g. ``../pages/<slug>.html``) when
   the target lives in this export. Pure regex.
2. **Canvas file URLs** — ``<img src>`` / ``<iframe src>`` / ``<a href>``
   targeting ``/courses/X/files/Y``, ``/assessment_questions/X/files/Y``,
   or ``/media_attachments_iframe/Y``. When a ``CourseBundle`` is supplied,
   each URL is resolved (course-scoped → AQ-context → Blueprint-foreign
   via IMSCC hash) to a ``web_resources/`` rel-path and rewritten to
   ``{base_href}web_resources/<rel>``. The user is expected to unzip
   ``<cid>-files.zip`` into the html output directory so the relative
   links resolve. Unresolvable ``<img>`` URLs squash to ``<em>[image: alt]</em>``
   to avoid broken-icon renders.
"""

from __future__ import annotations

import re
from html import escape
from typing import Any

from lxml import html as lxml_html

from canvas_export.canvas_files import (
    AQ_RESOURCES_PREFIX,
    attachment_rel_path,
    extract_canvas_file_id,
)
from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle.files import ImsccFileIndex
from canvas_export.model.course import Attachment, Folder

# Canvas embeds in-course links as ``/courses/{id}/{kind}/{ident}`` (with
# optional query/path/fragment). When the target lives in this export we
# rewrite the href to a sibling-directory relative path; otherwise (modules,
# files, cross-course, unknown ids) we leave the <a> tag intact with its
# original Canvas-relative href — the link is broken in a static export but
# still renders as a styled link, signalling to readers that something was
# referenced there.
_INLINE_LINK_RE = re.compile(
    r'href="/courses/(?P<cid>\d+)/(?P<kind>pages|assignments|quizzes|discussion_topics)'
    r'/(?P<ident>[^"/?#]+)[^"]*"'
)

# Recognises Canvas file URL shapes in ``src``/``href`` values. Mirrors the
# patterns in ``canvas_files.py`` (anchored, supports optional scheme+host).
_ANY_CANVAS_FILE_URL_RE = re.compile(
    r"^(?:https?://[^/]+)?"
    r"(?:/courses/\d+/files/|/assessment_questions/\d+/files/|/media_attachments_iframe/)"
)

# Unanchored variant for the body-substring early-exit check: just looks
# for any of the three path shapes appearing inside an HTML body.
_ANY_CANVAS_FILE_URL_SUBSTRING_RE = re.compile(
    r"/courses/\d+/files/|/assessment_questions/\d+/files/|/media_attachments_iframe/"
)

_IMG_ALT_RE = re.compile(r'\balt="([^"]*)"')


def rewrite_canvas_links(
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
    base_href: str = "../",
) -> str:
    """Make Canvas-style cross-content and file links work in the static export.

    Canvas auto-creates an Assignment "shadow" for every gradeable quiz and
    every graded discussion (so they show up in the gradebook). Page bodies
    sometimes link via the shadow's ``/assignments/{id}`` URL even though the
    real content lives at ``/quizzes/{id}`` or ``/discussion_topics/{id}``.
    The optional shadow-redirect maps let the caller route those URLs to the
    underlying quiz / discussion file instead of producing a dead-end link.

    ``base_href`` is the relative prefix from the page being rendered to the
    output root. ``"../"`` (the default) suits the subdirectory pages
    (``pages/<slug>.html`` etc.); root-level pages (``index.html``) pass
    ``""``.
    """
    quiz_shadow = shadow_assignment_to_quiz_slug or {}
    disc_shadow = shadow_assignment_to_discussion_slug or {}

    def _rewrite_cross_content(match: re.Match[str]) -> str:
        if match.group("cid") != course_id:
            return match.group(0)
        kind, ident = match.group("kind"), match.group("ident")
        if kind == "pages" and ident in pages_by_url:
            return f'href="{base_href}pages/{pages_by_url[ident]}.html"'
        if kind == "assignments":
            if ident in quiz_shadow:
                return f'href="{base_href}quizzes/{quiz_shadow[ident]}.html"'
            if ident in disc_shadow:
                return f'href="{base_href}discussions/{disc_shadow[ident]}.html"'
            if ident in assigns_by_id:
                return f'href="{base_href}assignments/{assigns_by_id[ident]}.html"'
        if kind == "quizzes" and ident in quizzes_by_id:
            return f'href="{base_href}quizzes/{quizzes_by_id[ident]}.html"'
        if kind == "discussion_topics" and ident in discussions_by_id:
            return f'href="{base_href}discussions/{discussions_by_id[ident]}.html"'
        return match.group(0)

    body = _INLINE_LINK_RE.sub(_rewrite_cross_content, body)
    # If there's no file-URL candidate at all, skip the (more expensive)
    # lxml parse entirely. Many bodies have no Canvas file refs.
    if not _ANY_CANVAS_FILE_URL_SUBSTRING_RE.search(body):
        return body
    return _rewrite_file_urls(body, bundle=bundle, index=index, base_href=base_href)


def _rewrite_file_urls(
    body: str,
    *,
    bundle: CourseBundle | None,
    index: ImsccFileIndex | None,
    base_href: str,
) -> str:
    """Resolve Canvas file URLs to ``web_resources/`` relative paths.

    Walks the parsed body and updates ``<img src>``, ``<iframe src>``,
    ``<a href>``. Unresolvable ``<img>`` get squashed to an italic
    placeholder so the page doesn't render a broken-icon. ``<a>`` and
    ``<iframe>`` are left untouched if unresolvable (importer / viewer
    can decide how to handle).
    """
    attachments_by_id: dict[str, Attachment] = {}
    folders_by_id: dict[str, Folder] = {}
    aq_attachments_by_id: dict[str, Attachment] = {}
    foreign_by_id: dict[str, dict[str, Any]] = {}
    if bundle is not None:
        attachments_by_id = {str(a["id"]): Attachment(a) for a in bundle.attachments}
        folders_by_id = {str(f["id"]): Folder(f) for f in bundle.folders}
        aq_attachments_by_id = {
            str(a["id"]): Attachment(a) for a in bundle.assessment_question_attachments
        }
        foreign_by_id = {str(a["id"]): a for a in bundle.foreign_attachments}

    wrapper = lxml_html.fragment_fromstring(body, create_parent="div")

    # Collect img elements to placeholder *after* the main walk, because
    # removing them mid-iteration invalidates the iterator. (Same pattern
    # as the Moodle equation-image pass.)
    placeholder_imgs: list[Any] = []

    for el in wrapper.iter():
        if el.tag == "img":
            src = el.get("src")
            if src and _ANY_CANVAS_FILE_URL_RE.match(src):
                rel = _resolve_file_url(
                    src,
                    attachments_by_id=attachments_by_id,
                    folders_by_id=folders_by_id,
                    aq_attachments_by_id=aq_attachments_by_id,
                    foreign_by_id=foreign_by_id,
                    index=index,
                )
                if rel is not None:
                    el.set("src", f"{base_href}web_resources/{rel}")
                else:
                    placeholder_imgs.append(el)
        elif el.tag == "iframe":
            src = el.get("src")
            if src and _ANY_CANVAS_FILE_URL_RE.match(src):
                rel = _resolve_file_url(
                    src,
                    attachments_by_id=attachments_by_id,
                    folders_by_id=folders_by_id,
                    aq_attachments_by_id=aq_attachments_by_id,
                    foreign_by_id=foreign_by_id,
                    index=index,
                )
                if rel is not None:
                    el.set("src", f"{base_href}web_resources/{rel}")
        elif el.tag == "a":
            href = el.get("href")
            if href and _ANY_CANVAS_FILE_URL_RE.match(href):
                rel = _resolve_file_url(
                    href,
                    attachments_by_id=attachments_by_id,
                    folders_by_id=folders_by_id,
                    aq_attachments_by_id=aq_attachments_by_id,
                    foreign_by_id=foreign_by_id,
                    index=index,
                )
                if rel is not None:
                    el.set("href", f"{base_href}web_resources/{rel}")

    for img in placeholder_imgs:
        alt = (img.get("alt") or "").strip() or "image"
        placeholder = lxml_html.fragment_fromstring(
            f"<em>[image: {escape(alt)}]</em>"
        )
        img.getparent().replace(img, placeholder)

    pieces: list[str] = []
    if wrapper.text:
        pieces.append(wrapper.text)
    for child in wrapper:
        pieces.append(lxml_html.tostring(child, encoding="unicode", method="html"))
    return "".join(pieces)


def _resolve_file_url(
    url: str,
    *,
    attachments_by_id: dict[str, Attachment],
    folders_by_id: dict[str, Folder],
    aq_attachments_by_id: dict[str, Attachment],
    foreign_by_id: dict[str, dict[str, Any]],
    index: ImsccFileIndex | None,
) -> str | None:
    """Resolve a Canvas file URL to its ``web_resources/`` relative path.

    Three-step chain mirroring the WXR and Moodle resolvers:
    (a) course-scoped attachment via folder + filename;
    (b) AQ-context attachment → ``assessment_questions/<filename>``;
    (c) Blueprint-foreign via IMSCC content-hash match.
    Returns ``None`` when none of these resolve.
    """
    file_id = extract_canvas_file_id(url)
    if file_id is None:
        return None
    att = attachments_by_id.get(file_id)
    if att is not None:
        rel = attachment_rel_path(att, folders_by_id, use_filename=True)
        return rel
    aq_att = aq_attachments_by_id.get(file_id)
    if aq_att is not None:
        return f"{AQ_RESOURCES_PREFIX}/{aq_att.filename}"
    foreign = foreign_by_id.get(file_id)
    if foreign is not None and index is not None:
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
            return entry.rel_path
    return None
