"""Embed IMSCC ``web_resources/`` blobs into a Moodle .mbz.

Bridges Canvas's IMSCC ``web_resources/`` tree (real file blobs) to Moodle's
content-addressed file storage (``files/<ab>/<sha1>``) and the ``files.xml``
catalog.

Match strategy: cd2 attachments carry ``folder_id`` + ``display_name``. The
expected IMSCC arc-path is::

    web_resources/<folder.full_name minus 'course files/' prefix>/<display_name>

We index ``web_resources/*`` once when opening the .imscc, then look up each
mod_resource attachment by computed path. Misses are logged and skipped — the
activity stays in the backup without a file body, matching today's
metadata-only behaviour.
"""

from __future__ import annotations

import collections
import hashlib
import io
import logging
import mimetypes
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Self

from lxml import html as lxml_html

from canvas_export.canvas_files import (
    AQ_RESOURCES_PREFIX,
    attachment_rel_path,
    extract_canvas_file_id,
    is_assessment_question_url,
    resolve_canvas_url_to_rel_path,
)
from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import BackupPlan, LinkTargets
from canvas_export.model.course import Attachment, Folder
from canvas_export.package.moodle_writer import MoodleBackupWriter

log = logging.getLogger(__name__)

_WEB_RESOURCES_PREFIX = "web_resources/"

# Maps Canvas "kind" path segment → (LinkTargets attr, default modname).
# The actual placeholder modname comes from the LinkTargets value tuple
# because shadow-redirected assignment URLs resolve to a quiz/forum cmid.
_CROSS_CONTENT_KINDS = {
    "pages": "pages",
    "assignments": "assignments",
    "quizzes": "quizzes",
    "discussion_topics": "discussions",
    "modules": "modules",
}

# Placeholder family per Moodle "target tag". For per-mod activities the tag
# matches Moodle's modname (page/assign/quiz/forum) and the placeholder
# resolves via ``restore_decode_rule(... 'course_module')`` to
# ``/mod/<modname>/view.php?id=<new_cmid>``. The ``section`` tag covers
# Canvas /modules/ URLs and resolves to a section view via the
# ``course_section`` remap table.
_PLACEHOLDER_BY_MODNAME = {
    "page": "PAGEVIEWBYID",
    "assign": "ASSIGNVIEWBYID",
    "quiz": "QUIZVIEWBYID",
    "forum": "FORUMVIEWBYID",
    "section": "COURSESECTIONBYID",
}

# Matches Canvas in-course content links. Mirrors the regex in
# html_site/_links.py but recognises both ``href`` and ``src``, accepts an
# optional absolute prefix (http(s)://host), and is anchored to /courses/
# rather than the start of an attribute value.
_CANVAS_CROSS_LINK_RE = re.compile(
    r"""(?P<prefix>\b(?:href|src)=["'])
        (?:https?://[^/"']+)?
        /courses/(?P<cid>\d+)
        /(?P<kind>pages|assignments|quizzes|discussion_topics|modules)
        /(?P<ident>[^"'/?#]+)
        (?P<tail>[^"']*)
        (?P<quote>["'])
    """,
    re.VERBOSE,
)

# Bare course-landing URLs (``/courses/<cid>`` or ``/courses/<cid>/modules``
# with no id) — both map to the Moodle course view at restore time. Handled
# separately because the ident is optional here.
_CANVAS_COURSE_LANDING_RE = re.compile(
    r"""(?P<prefix>\b(?:href|src)=["'])
        (?:https?://[^/"']+)?
        /courses/(?P<cid>\d+)
        (?:/modules)?
        /?
        (?P<quote>["'])
    """,
    re.VERBOSE,
)


def _rewrite_cross_content_links(html: str, link_targets: LinkTargets) -> str:
    """Rewrite Canvas in-course content URLs to Moodle restore-time placeholders.

    Each matched URL of the form ``/courses/<cid>/<kind>/<ident>`` is
    replaced by the corresponding ``$@<FAMILY>VIEWBYID*<id>@$`` token when
    ``<cid>`` matches this course and the target resolves in ``link_targets``.
    Bare ``/courses/<cid>`` and ``/courses/<cid>/modules`` (no id) URLs map
    to the course landing via ``COURSEVIEWBYID``. Unknown / cross-course
    URLs are left untouched so the raw href survives to the .mbz — better a
    dead link than a wrong one.

    Regex-only on the raw string so it runs before the lxml roundtrip the
    pluginfile pass does. Moodle's ``restore_decode_rule`` looks at the
    final HTML; either ordering reaches the same on-disk text but doing it
    pre-lxml avoids the parser normalising the URL away.
    """

    def _sub_kinded(match: re.Match[str]) -> str:
        cid = match.group("cid")
        if cid != link_targets.canvas_course_id:
            return match.group(0)
        kind = match.group("kind")
        ident = match.group("ident")
        target = _resolve_cross_content_target(link_targets, kind, ident)
        if target is None:
            return match.group(0)
        modname, target_id = target
        placeholder = _PLACEHOLDER_BY_MODNAME.get(modname)
        if placeholder is None:
            return match.group(0)
        return f"{match.group('prefix')}$@{placeholder}*{target_id}@${match.group('quote')}"

    def _sub_landing(match: re.Match[str]) -> str:
        if match.group("cid") != link_targets.canvas_course_id:
            return match.group(0)
        return (
            f"{match.group('prefix')}"
            f"$@COURSEVIEWBYID*{link_targets.moodle_course_id}@$"
            f"{match.group('quote')}"
        )

    # Order matters: do kinded URLs first so /courses/X/modules/Y isn't
    # gobbled by the more permissive landing regex.
    html = _CANVAS_CROSS_LINK_RE.sub(_sub_kinded, html)
    html = _CANVAS_COURSE_LANDING_RE.sub(_sub_landing, html)
    return html


def _resolve_cross_content_target(
    link_targets: LinkTargets, kind: str, ident: str
) -> tuple[str, int] | None:
    attr_name = _CROSS_CONTENT_KINDS.get(kind)
    if attr_name is None:
        return None
    table: dict[str, tuple[str, int]] = getattr(link_targets, attr_name)
    return table.get(ident)


# Attribute names we attempt to rewrite. Limited to the high-value cases for
# Phase 1; <source>, <video poster>, srcset, etc. can come later.
_REWRITE_ATTRS = ("src", "href")

# Canvas renders inline math as ``<img class="equation_image" src="/equation_images/<latex>"
# title="<latex>" data-equation-content="<latex>" alt="LaTeX: <latex>">``. The
# ``src`` is Canvas's server-side renderer, dead outside Canvas — but the raw
# LaTeX sits in ``data-equation-content`` (and ``title``). MathJax is enabled
# by default in Moodle 4.5, so wrapping the LaTeX in ``\( … \)`` delimiters
# replaces the broken image with native client-side math rendering.
_EQUATION_IMG_CLASS = "equation_image"
_LATEX_ALT_PREFIX = "LaTeX: "


def _equation_latex(el: Any) -> str | None:
    """Pull the LaTeX source out of a Canvas equation-image element.

    Returns ``None`` when the element doesn't look like an equation image or
    no LaTeX-bearing attribute is present (in which case the caller should
    leave the element alone).
    """
    classes = (el.get("class") or "").split()
    if _EQUATION_IMG_CLASS not in classes:
        return None
    latex = el.get("data-equation-content")
    if latex:
        return latex
    latex = el.get("title")
    if latex:
        return latex
    alt = el.get("alt") or ""
    if alt.startswith(_LATEX_ALT_PREFIX):
        return alt[len(_LATEX_ALT_PREFIX) :]
    return None


def _replace_element_with_text(el: Any, text: str) -> None:
    """Remove ``el`` from its parent, splicing ``text`` into the text stream.

    Standard lxml idiom: the new text fuses with the previous sibling's
    ``tail`` (or the parent's ``text`` when ``el`` is the first child), and
    ``el``'s own ``tail`` is preserved on whichever side now owns it. Pure
    string append, so no element is created — the result is exactly the
    LaTeX expression sitting in the surrounding paragraph's text.
    """
    parent = el.getparent()
    if parent is None:
        return
    tail = el.tail or ""
    prev = el.getprevious()
    if prev is not None:
        prev.tail = (prev.tail or "") + text + tail
    else:
        parent.text = (parent.text or "") + text + tail
    parent.remove(el)


# Back-compat alias: prior call sites and tests imported the underscored name.
_attachment_rel_path = attachment_rel_path


@dataclass(frozen=True)
class FileRef:
    """One Moodle ``<file>`` row pointing at a binary under ``files/<ab>/<sha1>``."""

    file_id: int
    contenthash: str
    contextid: int
    component: str
    filearea: str
    itemid: int
    filepath: str
    filename: str
    filesize: int
    mimetype: str
    timecreated: object  # raw — let the template's `unixts` filter coerce
    timemodified: object


@dataclass(frozen=True)
class _ImsccEntry:
    rel_path: str  # path inside web_resources/
    zinfo: zipfile.ZipInfo  # used by ImsccFileIndex.open_blob to stream bytes
    size: int  # uncompressed bytes (from zipinfo metadata — free, no read)
    mimetype: str


class ImsccFileIndex:
    """Metadata index of ``web_resources/*`` entries in an IMSCC, keyed by rel-path.

    Use as a context manager; the underlying ``zipfile.ZipFile`` stays open
    for the lifetime of the index so :meth:`open_blob` and :meth:`embed`
    can stream bytes. The build is metadata-only — no blob reads, no SHA1
    walk — so opening the index is cheap. Content hashes are computed on
    demand by :meth:`embed`, which hashes while spooling so each blob is
    read off the imscc exactly once even when referenced multiple times
    (e.g. a file attached to a mod_resource AND linked from a Page).
    """

    def __init__(self, imscc_path: Path) -> None:
        self.path = Path(imscc_path)
        self._by_rel: dict[str, _ImsccEntry] = {}
        self._zf: zipfile.ZipFile | None = None
        # rel_path -> (contenthash, size). Populated by :meth:`embed` on
        # first read so subsequent references reuse the result without
        # re-reading the blob.
        self._hashes: dict[str, tuple[str, int]] = {}
        # Lazy md5/sha512 -> entry index, populated on demand by
        # :meth:`lookup_member_by_hash`. Keyed by hex digest; md5 (32-hex)
        # and sha512 (128-hex) share one dict because their lengths can't
        # collide. ``_hashed_rels`` tracks which members have been read so
        # a second miss doesn't re-walk them.
        self._hash_to_entry: dict[str, _ImsccEntry] = {}
        self._hashed_rels: set[str] = set()
        # Size-keyed view of ``_by_rel`` built on first use. Used by
        # :meth:`lookup_member_by_size_unique` (single-candidate fallback
        # when CD2's md5 column is null) and as the fast path for hashing
        # candidates in :meth:`lookup_member_by_hash`.
        self._by_size: dict[int, list[_ImsccEntry]] | None = None

    def __enter__(self) -> Self:
        zf = zipfile.ZipFile(self.path, "r")
        self._zf = zf
        try:
            for info in zf.infolist():
                if info.is_dir() or not info.filename.startswith(_WEB_RESOURCES_PREFIX):
                    continue
                rel = info.filename[len(_WEB_RESOURCES_PREFIX) :]
                if not rel:
                    continue
                if rel in self._by_rel:
                    log.warning(
                        "imscc %s: duplicate web_resources entry %r; keeping first",
                        self.path.name,
                        rel,
                    )
                    continue
                mime, _ = mimetypes.guess_type(info.filename)
                self._by_rel[rel] = _ImsccEntry(
                    rel_path=rel,
                    zinfo=info,
                    size=info.file_size,
                    mimetype=mime or "application/octet-stream",
                )
        except Exception:
            zf.close()
            self._zf = None
            raise
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._zf is not None:
            self._zf.close()
            self._zf = None

    def __len__(self) -> int:
        return len(self._by_rel)

    def lookup(self, rel_path: str) -> _ImsccEntry | None:
        return self._by_rel.get(rel_path)

    def open_blob(self, entry: _ImsccEntry) -> IO[bytes]:
        if self._zf is None:
            raise RuntimeError("ImsccFileIndex must be entered as a context manager")
        return self._zf.open(entry.zinfo, "r")

    def _ensure_size_index(self) -> dict[int, list[_ImsccEntry]]:
        if self._by_size is None:
            by_size: dict[int, list[_ImsccEntry]] = collections.defaultdict(list)
            for entry in self._by_rel.values():
                by_size[entry.size].append(entry)
            self._by_size = dict(by_size)
        return self._by_size

    def _hash_member(self, entry: _ImsccEntry) -> None:
        """Read ``entry`` once and populate ``_hash_to_entry`` with both
        its md5 and sha512 hex digests. Idempotent."""
        if entry.rel_path in self._hashed_rels:
            return
        md5_h = hashlib.md5()
        sha512_h = hashlib.sha512()
        with self.open_blob(entry) as fh:
            while True:
                chunk = fh.read(64 * 1024)
                if not chunk:
                    break
                md5_h.update(chunk)
                sha512_h.update(chunk)
        # ``setdefault`` so the first member at any given hex wins; matches
        # the duplicate-handling in ``__enter__`` where the first rel_path
        # for a duplicate entry is the one we keep.
        self._hash_to_entry.setdefault(md5_h.hexdigest(), entry)
        self._hash_to_entry.setdefault(sha512_h.hexdigest(), entry)
        self._hashed_rels.add(entry.rel_path)

    def lookup_member_by_hash(
        self, hex_digest: str, *, size_hint: int | None = None
    ) -> _ImsccEntry | None:
        """Find a ``web_resources/`` entry whose content matches ``hex_digest``.

        ``hex_digest`` is either MD5 (32 hex) or SHA512 (128 hex) — CD2's
        ``attachments.md5`` column is polymorphic by file age. When
        ``size_hint`` is given only equal-size members are hashed: a
        content match necessarily shares the file's byte size, so a miss
        within that pool is conclusive — no wider walk could find it.
        With no ``size_hint`` every un-hashed member is walked.

        Lazy: for courses with no foreign-attachment lookups, this method
        is never called and no member is ever hashed.
        """
        cached = self._hash_to_entry.get(hex_digest)
        if cached is not None:
            return cached
        # Fast path: only hash candidates with the matching size. Most
        # foreign-attachment recoveries land here because the CD2 row
        # carries the same size as the IMSCC blob.
        if size_hint is not None:
            for entry in self._ensure_size_index().get(size_hint, []):
                if entry.rel_path in self._hashed_rels:
                    continue
                self._hash_member(entry)
                if hex_digest in self._hash_to_entry:
                    return self._hash_to_entry[hex_digest]
        # Fall-through: walk any un-hashed members. With a size_hint the
        # fast path above already hashed every member that *could* match
        # — identical content implies identical size — so hashing the
        # rest can only ever miss (and would re-hash the whole imscc on a
        # genuine foreign-attachment miss). Walk only when unguided.
        if size_hint is None:
            for entry in self._by_rel.values():
                if entry.rel_path in self._hashed_rels:
                    continue
                self._hash_member(entry)
                if hex_digest in self._hash_to_entry:
                    return self._hash_to_entry[hex_digest]
        return None

    def lookup_member_by_size_unique(self, size: int) -> _ImsccEntry | None:
        """Return the unique ``web_resources/`` entry of exactly ``size``
        bytes, or ``None`` when there's zero or more than one candidate.

        Used as a last-resort fallback when CD2's ``md5`` column is null.
        Refuses to guess: if multiple IMSCC blobs share the size, the
        caller leaves the URL unrewritten — no false-positive embeds.
        """
        cands = self._ensure_size_index().get(size, [])
        return cands[0] if len(cands) == 1 else None

    def embed(
        self,
        writer: MoodleBackupWriter,
        entry: _ImsccEntry,
    ) -> tuple[str, int]:
        """Spool ``entry`` into ``writer`` under ``files/<ab>/<sha1>``.

        Returns ``(contenthash_hex, size)``. Cached per-entry so a second
        call (e.g. the same web_resources file appears both as a
        mod_resource attachment and inside an HTML body) reuses the prior
        hash without re-reading the blob. The first call hashes while
        spooling — the imscc entry is read exactly once.
        """
        cached = self._hashes.get(entry.rel_path)
        if cached is not None:
            return cached
        result = writer.write_stream_with_content_hash(
            lambda: self.open_blob(entry),
            recover=_make_blob_recover(self.path, entry.zinfo),
        )
        self._hashes[entry.rel_path] = result
        return result


def _make_blob_recover(
    imscc_path: Path, zinfo: zipfile.ZipInfo
) -> Callable[[], IO[bytes]]:
    """Build a self-contained re-reader for one imscc blob.

    Passed to :meth:`MoodleBackupWriter.write_stream_with_content_hash` as
    its ``recover`` fallback — invoked only if the spooled copy is unlinked
    before flush (XProtect-style async delete). Opens the imscc fresh from
    its on-disk path, so recovery does not depend on the shared
    :class:`ImsccFileIndex` still being open: on the standalone
    ``imscc_path`` build path the index is closed before the writer flushes.
    """

    def _recover() -> IO[bytes]:
        # Rare path — a spool file actually vanished. Read the one blob
        # whole into memory rather than keeping a ZipFile handle alive.
        with zipfile.ZipFile(imscc_path, "r") as zf:
            return io.BytesIO(zf.read(zinfo))

    return _recover


def _split_filepath(rel_path: str) -> tuple[str, str]:
    """Split a web_resources rel-path into Moodle ``(filepath, filename)``.

    Moodle's ``<filepath>`` is the directory inside the filearea, with leading
    and trailing slashes; files at the top of the filearea use ``"/"``.
    """
    if "/" in rel_path:
        parent, name = rel_path.rsplit("/", 1)
        return f"/{parent}/", name
    return "/", rel_path


def _embed_binary(
    writer: MoodleBackupWriter, entry: _ImsccEntry, index: ImsccFileIndex
) -> tuple[str, int]:
    """Embed the imscc blob and return its ``(contenthash, size)``.

    Thin wrapper over :meth:`ImsccFileIndex.embed` — kept for call-site
    readability and so future emit-time policy (e.g. skip embedding) can
    hook here in one place.
    """
    return index.embed(writer, entry)


def build_resource_filerefs(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    plan: BackupPlan,
    index: ImsccFileIndex,
    ids: MoodleIdAllocator,
) -> dict[int, FileRef]:
    """Match mod_resource activities to IMSCC blobs and embed each matched binary.

    Returns ``cmid -> FileRef`` for resources successfully matched. The FileRef
    is consumed by both ``files.xml`` and the activity's ``inforef.xml``.
    """
    folders_by_id = {str(f["id"]): Folder(f) for f in bundle.folders}
    attachments_by_id = {str(a["id"]): Attachment(a) for a in bundle.attachments}

    refs: dict[int, FileRef] = {}
    matched = misses = 0
    for act in plan.activities:
        if act.modname != "resource" or act.canvas_id is None:
            continue
        att = attachments_by_id.get(act.canvas_id)
        if att is None:
            continue
        rel = _attachment_rel_path(att, folders_by_id)
        if rel is None:
            misses += 1
            continue
        entry = index.lookup(rel)
        if entry is None:
            log.info(
                "imscc match miss: attachment %s (%r) expected at %r",
                att.id,
                att.display_name,
                rel,
            )
            misses += 1
            continue
        contenthash, filesize = _embed_binary(writer, entry, index)
        filepath, filename = _split_filepath(rel)
        ts = att.raw.get("updated_at") or att.raw.get("created_at")
        owner = f"mod_resource:content:{act.contextid}:{filepath}{filename}"
        refs[act.cmid] = FileRef(
            file_id=ids.file_id(owner),
            contenthash=contenthash,
            contextid=act.contextid,
            component="mod_resource",
            filearea="content",
            itemid=0,
            filepath=filepath,
            filename=filename,
            filesize=filesize,
            mimetype=entry.mimetype,
            timecreated=ts,
            timemodified=ts,
        )
        matched += 1
    log.info(
        "imscc %s: matched %d/%d mod_resource attachments (misses=%d)",
        index.path.name,
        matched,
        matched + misses,
        misses,
    )
    return refs


# --------------------------------------------------------------------------- #
# HTML pluginfile rewrite                                                     #
# --------------------------------------------------------------------------- #


def rewrite_pluginfile_html(
    writer: MoodleBackupWriter,
    html: str,
    *,
    contextid: int,
    component: str,
    filearea: str,
    itemid: int,
    index: ImsccFileIndex,
    bundle: CourseBundle,
    ids: MoodleIdAllocator,
    log_label: str = "",
    link_targets: LinkTargets | None = None,
) -> tuple[str, list[FileRef]]:
    """Rewrite Canvas file URLs in ``html`` to ``@@PLUGINFILE@@`` tokens.

    For each unique resolved URL, embeds the binary at ``files/<ab>/<sha1>``
    (idempotent) and registers a ``FileRef`` keyed by
    ``(contextid, component, filearea, itemid, filepath, filename)`` so multiple
    references to the same file in one filearea collapse to a single
    ``files.xml`` row. The returned HTML is lxml-roundtripped so the caller
    should expect slightly normalised whitespace/attribute order, but a stable
    one (same input → same output). ``log_label`` is shown in miss diagnostics
    (e.g. ``activities/page_NN`` or ``course/summary``).
    """
    if not html or not html.strip():
        return html, []

    # Cross-content link rewrite (Canvas /courses/X/{pages,assignments,quizzes,
    # discussion_topics}/Y → Moodle restore placeholder). Pure regex; runs on
    # the raw string before lxml so the placeholder survives the roundtrip.
    if link_targets is not None:
        html = _rewrite_cross_content_links(html, link_targets)

    attachments_by_id = {str(a["id"]): Attachment(a) for a in bundle.attachments}
    folders_by_id = {str(f["id"]): Folder(f) for f in bundle.folders}
    aq_attachments_by_id = {
        str(a["id"]): Attachment(a) for a in bundle.assessment_question_attachments
    }
    # Master-course / cross-context attachments referenced by HTML in this
    # course. The orchestrator populates this field with raw CD2 rows
    # (id, display_name, filename, size, md5, content_type) — enough for the
    # hash-based IMSCC lookup. Folder structure isn't relevant; the IMSCC
    # member is found directly by content hash.
    foreign_by_id: dict[str, dict[str, Any]] = {str(a["id"]): a for a in bundle.foreign_attachments}
    # Same lookup pool for the file-id-only fallback path. Includes the
    # course-scoped tables too, so e.g. a media_attachments_iframe URL whose
    # attachments.folder_id is null (Studio media) still resolves via hash.
    raw_attachments_by_id: dict[str, dict[str, Any]] = {
        **{str(a["id"]): a for a in bundle.attachments},
        **{str(a["id"]): a for a in bundle.assessment_question_attachments},
        **foreign_by_id,
    }

    # (filepath, filename) -> FileRef, so re-encounters in this filearea reuse it.
    refs_by_path: dict[tuple[str, str], FileRef] = {}

    # lxml's HTML parser is forgiving and handles fragments. We wrap the input
    # in a synthetic root so partial documents (typical Canvas Page body) survive
    # round-trip without lxml inventing <html>/<body> tags.
    wrapper = lxml_html.fragment_fromstring(html, create_parent="div")

    # Pass 1: Canvas equation images → MathJax LaTeX text. Materialise the
    # element list first because we mutate the tree (remove elements) while
    # iterating; ``.iter()`` is invalidated by structural changes.
    equation_targets: list[tuple[Any, str]] = []
    for el in wrapper.iter():
        if el.tag != "img":
            continue
        latex = _equation_latex(el)
        if latex is not None:
            equation_targets.append((el, latex))
    for el, latex in equation_targets:
        _replace_element_with_text(el, f"\\( {latex} \\)")

    for el in wrapper.iter():
        for attr in _REWRITE_ATTRS:
            url = el.get(attr)
            if not url:
                continue
            rel = resolve_canvas_url_to_rel_path(
                url,
                attachments_by_id=attachments_by_id,
                folders_by_id=folders_by_id,
                aq_attachments_by_id=aq_attachments_by_id,
            )
            used_fallback = False
            if rel is None:
                # Canvas's New Quizzes editor (and occasionally others) stamps
                # images with an inst-fs ``src`` whose UUID we can't map back to
                # the cd2 attachments table, but carries the real Canvas file id
                # in a ``data-old-link`` attribute. Try that before giving up.
                fallback_url = el.get("data-old-link")
                if fallback_url:
                    rel = resolve_canvas_url_to_rel_path(
                        fallback_url,
                        attachments_by_id=attachments_by_id,
                        folders_by_id=folders_by_id,
                        aq_attachments_by_id=aq_attachments_by_id,
                    )
                    if rel is not None:
                        used_fallback = True
            used_alt_fallback = False
            if rel is None and is_assessment_question_url(url):
                # Course-copy keeps the URL verbatim from the source course, so
                # both the aq_id and file_id may belong to a course we never
                # query — yet Canvas's IMSCC export still bundles the blob
                # under ``web_resources/assessment_questions/<filename>``,
                # using the file's ``display_name``. The TinyMCE editor seeds
                # ``alt`` with the same display_name when an image is dragged
                # in, so an alt-keyed imscc lookup recovers the rest. Skip
                # when alt is empty or absent.
                alt = el.get("alt")
                if alt:
                    candidate = f"{AQ_RESOURCES_PREFIX}/{alt}"
                    if index.lookup(candidate) is not None:
                        rel = candidate
                        used_alt_fallback = True
            # Foreign-attachments fallback: the URL may carry a Canvas
            # ``attachments.id`` for a row outside the course-scoped tables
            # (Blueprint master copy), for a course-local row whose folder
            # is null (Studio media via /media_attachments_iframe/), or for
            # an AssessmentQuestion-context row whose IMSCC blob lives at
            # ``web_resources/assessment_questions/<display_name>``.
            foreign_entry: _ImsccEntry | None = None
            used_foreign_fallback = False
            if rel is None:
                file_id = extract_canvas_file_id(url)
                if file_id and file_id in raw_attachments_by_id:
                    row = raw_attachments_by_id[file_id]
                    # 1) Direct lookup at the AQ web_resources path. Catches
                    #    AQ-context audio/video referenced by
                    #    /media_attachments_iframe/ where the IMSCC has the
                    #    blob at the row's display_name unchanged.
                    display_name = row.get("display_name")
                    if isinstance(display_name, str) and display_name:
                        cand_path = f"{AQ_RESOURCES_PREFIX}/{display_name}"
                        cand_entry = index.lookup(cand_path)
                        if cand_entry is not None:
                            foreign_entry = cand_entry
                            rel = cand_path
                            used_foreign_fallback = True
                    # 2) Hash lookup (md5 or sha512 by length). Catches the
                    #    Blueprint-master collision-renamed cases where the
                    #    IMSCC filename has a numeric/UUID suffix.
                    if foreign_entry is None:
                        h = row.get("md5")
                        size = row.get("size")
                        if isinstance(h, str) and len(h) in (32, 128):
                            foreign_entry = index.lookup_member_by_hash(
                                h, size_hint=size if isinstance(size, int) else None
                            )
                        # 3) Size-only fallback for the small fraction of
                        #    older rows where CD2's ``md5`` column is null.
                        if foreign_entry is None and isinstance(size, int):
                            foreign_entry = index.lookup_member_by_size_unique(size)
                        if foreign_entry is not None:
                            rel = foreign_entry.rel_path
                            used_foreign_fallback = True
            if rel is None:
                continue
            entry = foreign_entry if foreign_entry is not None else index.lookup(rel)
            if entry is None:
                log.debug("html rewrite miss: %r (rel=%r) in %s", url, rel, log_label)
                continue
            filepath, filename = _split_filepath(rel)
            key = (filepath, filename)
            ref = refs_by_path.get(key)
            if ref is None:
                contenthash, filesize = _embed_binary(writer, entry, index)
                owner = f"{component}:{filearea}:{contextid}:{itemid}:{filepath}{filename}"
                ref = FileRef(
                    file_id=ids.file_id(owner),
                    contenthash=contenthash,
                    contextid=contextid,
                    component=component,
                    filearea=filearea,
                    itemid=itemid,
                    filepath=filepath,
                    filename=filename,
                    filesize=filesize,
                    mimetype=entry.mimetype,
                    timecreated=None,
                    timemodified=None,
                )
                refs_by_path[key] = ref
            el.set(attr, f"@@PLUGINFILE@@{filepath}{filename}")
            if used_fallback:
                log.debug(
                    "html rewrite via data-old-link: %r → %r in %s",
                    url,
                    rel,
                    log_label,
                )
                # The original Canvas reference is now stale (src points at
                # @@PLUGINFILE@@), so drop the breadcrumb.
                del el.attrib["data-old-link"]
            elif used_alt_fallback:
                log.debug(
                    "html rewrite via alt-attribute imscc match: %r → %r in %s",
                    url,
                    rel,
                    log_label,
                )
            elif used_foreign_fallback:
                log.debug(
                    "html rewrite via foreign-attachment hash match: %r → %r in %s",
                    url,
                    rel,
                    log_label,
                )

    # Re-serialise just the children of the synthetic wrapper so we don't emit
    # the <div> we added. lxml's html serialiser preserves the input's tag set
    # and quoting style; the resulting string is deterministic for a given DOM.
    pieces: list[str] = []
    if wrapper.text:
        pieces.append(wrapper.text)
    for child in wrapper:
        pieces.append(lxml_html.tostring(child, encoding="unicode", method="html"))
    return "".join(pieces), list(refs_by_path.values())
