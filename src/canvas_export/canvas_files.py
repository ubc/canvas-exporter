"""Map Canvas file URLs and cd2 attachment rows to ``web_resources/`` rel-paths.

Shared by the Moodle emitter (which uses the rel-path to look up imscc zip
entries and embed binaries) and the WXR emitter (which annotates HTML
elements with the rel-path so a downstream WordPress importer can resolve
them against the same imscc zip).

cd2 has two filename columns: ``attachments.filename`` is the on-disk name
that matches the imscc zip entry (e.g. ``Longhouse%20exterior.jpg`` with
literal characters, including any URL-encoded ones, exactly as stored), and
``attachments.display_name`` is the human form (``Longhouse exterior.jpg``).
``use_filename=True`` selects the on-disk form for callers that want a
direct imscc-zip lookup; the default (``False``) preserves the historical
Moodle behaviour of using ``display_name``.
"""

from __future__ import annotations

import re
import urllib.parse
from typing import TYPE_CHECKING, Any

from canvas_export.model.course import Attachment, Folder

if TYPE_CHECKING:
    from canvas_export.course_bundle import CourseBundle

_CANVAS_ROOT_FOLDER = "course files"

# Canvas IMSCC tokenises web_resources references in HTML as
# ``$IMS-CC-FILEBASE$/<url-encoded rel_path>``. Page bodies pulled from cd2
# use the absolute/relative Canvas URL form below instead.
_IMSCC_TOKEN_PREFIX = "$IMS-CC-FILEBASE$/"

_CANVAS_FILE_URL_RE = re.compile(
    r"^(?:https?://[^/]+)?/courses/\d+/files/(\d+)(?:/[^?#]*)?(?:[?#].*)?$"
)

# Canvas's question-bank file URL. Images dragged into a Classic Quiz
# question are copied into the bank with ``context_type='AssessmentQuestion'``
# and Canvas renders them with this URL shape (the IMSCC export packages the
# same blobs under ``web_resources/assessment_questions/<filename>``).
_CANVAS_AQ_FILE_URL_RE = re.compile(
    r"^(?:https?://[^/]+)?/assessment_questions/\d+/files/(\d+)(?:/[^?#]*)?(?:[?#].*)?$"
)

# Canvas's media-iframe URL shape. Used by Studio/Kaltura-backed audio/video
# attachments embedded in question HTML and pages. The numeric segment IS
# ``attachments.id`` of the media file.
_CANVAS_MEDIA_ATTACHMENT_URL_RE = re.compile(
    r"^(?:https?://[^/]+)?/media_attachments_iframe/(\d+)(?:[?#].*)?$"
)

# IMSCC subdirectory Canvas uses for AssessmentQuestion-context blobs. The
# resolver returns rel-paths under ``web_resources/`` so this is the prefix.
AQ_RESOURCES_PREFIX = "assessment_questions"

# All three URL patterns that carry an ``attachments.id`` we can resolve.
# Used by ``extract_referenced_file_ids`` to discover ids the course-scoped
# fetch may not have covered (e.g. Blueprint-synced HTML referencing the
# master course's attachments).
_ALL_FILE_ID_PATTERNS: tuple[re.Pattern[str], ...] = (
    _CANVAS_FILE_URL_RE,
    _CANVAS_AQ_FILE_URL_RE,
    _CANVAS_MEDIA_ATTACHMENT_URL_RE,
)
# Same patterns but unanchored for whole-string scan rather than per-URL match.
_FILE_ID_SCAN_RES: tuple[re.Pattern[str], ...] = (
    re.compile(r"/courses/\d+/files/(\d+)"),
    re.compile(r"/assessment_questions/\d+/files/(\d+)"),
    re.compile(r"/media_attachments_iframe/(\d+)"),
)


def is_assessment_question_url(url: str) -> bool:
    """True when ``url`` is Canvas's question-bank file URL shape.

    Useful to gate filename-based fallbacks (e.g. matching against the
    IMSCC index by ``alt``) so they only apply to question-image URLs.
    """
    if not url:
        return False
    return _CANVAS_AQ_FILE_URL_RE.match(url) is not None


def extract_canvas_file_id(url: str) -> str | None:
    """Return the file id from a Canvas file URL, or ``None`` if not one.

    Recognises both absolute (``https://canvas.example.com/courses/...``) and
    relative (``/courses/...``) forms, with optional trailing path segments
    (``/download``, ``/preview``) and query/fragment. Also matches:

    - Canvas's question-bank URL shape
      ``/assessment_questions/<aq_id>/files/<file_id>/download``.
    - Canvas's media-iframe URL shape
      ``/media_attachments_iframe/<file_id>?type=video&embedded=true``
      (Studio/Kaltura attachments embedded in question HTML and pages).

    All three resolve to the same ``attachments.id`` value, just owned by
    different contexts (``Course`` / ``AssessmentQuestion`` / media).
    """
    if not url:
        return None
    for pat in _ALL_FILE_ID_PATTERNS:
        m = pat.match(url)
        if m:
            return m.group(1)
    return None


def extract_referenced_file_ids(bundle: CourseBundle) -> set[str]:
    """Walk every string in ``bundle`` and return the union of file ids
    referenced by any of the three Canvas URL patterns.

    Implemented as a recursive walk over the dataclass / dict / list tree so
    new ``CourseBundle`` fields are picked up automatically. The bundle's
    JSON-encoded sub-blobs (e.g. ``quiz_questions[].question_data``) are
    decoded on the fly so URLs nested inside them are still scanned.
    """
    import dataclasses
    import json

    found: set[str] = set()

    def _scan_string(s: str) -> None:
        # Cheap pre-filter: if no candidate substring is present, skip the
        # regex altogether. Each regex hit in a real bundle is rare relative
        # to the volume of plain text we walk.
        if "/files/" not in s and "/media_attachments_iframe/" not in s:
            return
        for pat in _FILE_ID_SCAN_RES:
            for m in pat.finditer(s):
                found.add(m.group(1))

    def _walk(obj: Any) -> None:
        if obj is None:
            return
        if isinstance(obj, str):
            # Some CD2 string columns are themselves JSON-encoded blobs (for
            # example ``assessment_questions.question_data``). If a string
            # looks JSON-shaped, decode and recurse — otherwise treat as
            # plain text. Cheap heuristic: leading ``{`` or ``[``.
            stripped = obj.lstrip()
            if stripped[:1] in ("{", "["):
                try:
                    decoded = json.loads(obj)
                except (ValueError, TypeError):
                    _scan_string(obj)
                    return
                _walk(decoded)
                return
            _scan_string(obj)
            return
        if isinstance(obj, dict):
            for v in obj.values():
                _walk(v)
            return
        if isinstance(obj, (list, tuple, set)):
            for v in obj:
                _walk(v)
            return
        if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
            for f in dataclasses.fields(obj):
                _walk(getattr(obj, f.name))
            return
        # Other scalars (int, float, bool, datetime, Decimal, UUID, bytes…)
        # can't carry URLs. Skip silently.

    _walk(bundle)
    return found


def attachment_rel_path(
    att: Attachment,
    folders_by_id: dict[str, Folder],
    *,
    use_filename: bool = False,
) -> str | None:
    """Compute the ``web_resources/``-relative path for a cd2 attachment.

    Returns ``None`` when the attachment has no folder, or its folder isn't
    in ``folders_by_id``.
    """
    if att.folder_id is None:
        return None
    folder = folders_by_id.get(att.folder_id)
    if folder is None:
        return None
    full = folder.full_name.strip()
    if full == _CANVAS_ROOT_FOLDER:
        rel_dir = ""
    elif full.startswith(_CANVAS_ROOT_FOLDER + "/"):
        rel_dir = full[len(_CANVAS_ROOT_FOLDER) + 1 :]
    else:
        # Foreign root (rare; preserved as-is so we at least log the miss).
        rel_dir = full
    name = att.filename if use_filename else att.display_name
    return f"{rel_dir}/{name}" if rel_dir else name


def resolve_canvas_url_to_rel_path(
    url: str,
    *,
    attachments_by_id: dict[str, Attachment],
    folders_by_id: dict[str, Folder],
    aq_attachments_by_id: dict[str, Attachment] | None = None,
    use_filename: bool = False,
) -> str | None:
    """Map a Canvas-style URL in HTML to a ``web_resources/`` rel-path.

    Recognised shapes:

    - ``$IMS-CC-FILEBASE$/<url-encoded rel_path>`` — direct lookup; produced
      by Canvas's IMSCC export inside ``wiki_content/*.html``.
    - ``[https://host]/courses/<id>/files/<file_id>[/...][?...]`` — Canvas
      absolute or relative URL, the form cd2 Page bodies use. Resolves the
      file id through cd2 attachments + folders to a rel_path.
    - ``[https://host]/assessment_questions/<aq_id>/files/<file_id>/download[?...]``
      — Canvas's question-bank file URL, embedded in Classic Quiz question
      HTML. The referenced ``attachments`` row has
      ``context_type='AssessmentQuestion'``, not ``Course``, so it lives in
      ``aq_attachments_by_id`` rather than the main ``attachments_by_id``
      map. The IMSCC bundles the blob under
      ``web_resources/assessment_questions/<filename>`` regardless of any
      folder on the attachment row, so we ignore ``folder_id`` here.

    Returns the rel_path within ``web_resources/`` if recognisable, else
    ``None`` (caller leaves the URL untouched).
    """
    if not url:
        return None
    if url.startswith(_IMSCC_TOKEN_PREFIX):
        encoded = url[len(_IMSCC_TOKEN_PREFIX) :]
        # Strip Canvas's query suffix (?canvas_download=1&...) before decoding.
        encoded = encoded.split("?", 1)[0].split("#", 1)[0]
        return urllib.parse.unquote(encoded)
    m = _CANVAS_FILE_URL_RE.match(url)
    if m:
        file_id = m.group(1)
        att = attachments_by_id.get(file_id)
        if att is None:
            return None
        return attachment_rel_path(att, folders_by_id, use_filename=use_filename)
    m = _CANVAS_AQ_FILE_URL_RE.match(url)
    if m:
        if aq_attachments_by_id is None:
            return None
        file_id = m.group(1)
        att = aq_attachments_by_id.get(file_id)
        if att is None:
            return None
        name = att.filename if use_filename else att.display_name
        return f"{AQ_RESOURCES_PREFIX}/{name}"
    return None
