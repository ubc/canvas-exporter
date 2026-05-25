from __future__ import annotations

import concurrent.futures
import logging
from collections.abc import Iterator
from pathlib import Path

from canvas_export.canvas_api.rest_client import CanvasClient

from ..config import SubmissionsConfig
from ..csvs import CourseCsvs
from ..downloader import DownloadJob, FileDownloader, write_json_atomic, write_text_atomic
from ..manifest import Manifest
from ..paths import discussion_dir, format_canvas_ts, safe_name

_VIEW_FETCH_WORKERS = 8

log = logging.getLogger(__name__)


def _walk_entries(view_entries: list, parent_id=None, depth: int = 0) -> Iterator[tuple[dict, object, int]]:
    for entry in view_entries or []:
        yield entry, parent_id, depth
        replies = entry.get("replies") or []
        if replies:
            yield from _walk_entries(replies, parent_id=entry.get("id"), depth=depth + 1)


def _entry_attachments(entry: dict) -> list[dict]:
    atts = entry.get("attachments")
    if atts:
        return atts
    one = entry.get("attachment")
    return [one] if one else []


def _user_label_for_entry(participants_by_id: dict, user_id) -> tuple[str, str]:
    p = participants_by_id.get(user_id) or participants_by_id.get(str(user_id)) or {}
    display = p.get("display_name") or p.get("name") or (f"user_{user_id}" if user_id is not None else "anonymous")
    return display, safe_name(display)


def export_course_discussions(
    client: CanvasClient,
    settings: SubmissionsConfig,
    course: dict,
    course_root: Path,
    downloader: FileDownloader,
    manifest: Manifest,
    csvs: CourseCsvs,
) -> int:
    course_id = course["id"]
    count = 0

    topics = [
        t for t in client.list_discussion_topics(course_id)
        if not (t.get("is_announcement") and not settings.include_announcements)
    ]

    pending: list[dict] = []
    for topic in topics:
        topic_id = topic["id"]
        d_dir = discussion_dir(course_root, topic)
        key = f"{course_id}:{topic_id}"
        if manifest.is_done("discussion", key) and (d_dir / "entries.json").exists():
            count += 1
            continue
        pending.append(topic)

    def _fetch_view(t: dict) -> tuple[int, dict | None]:
        tid = t["id"]
        try:
            return tid, client.get_discussion_view(course_id, tid)
        except Exception as e:
            log.warning("discussion view failed for %s/%s: %s", course_id, tid, e)
            return tid, None

    views: dict[int, dict | None] = {}
    if pending:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(_VIEW_FETCH_WORKERS, len(pending)),
            thread_name_prefix="disc-view",
        ) as ex:
            for tid, view in ex.map(_fetch_view, pending):
                views[tid] = view

    for topic in pending:
        topic_id = topic["id"]
        d_dir = discussion_dir(course_root, topic)
        key = f"{course_id}:{topic_id}"

        write_json_atomic(d_dir / "topic.json", topic)
        if topic.get("message"):
            write_text_atomic(d_dir / "topic_message.html", topic["message"])

        view = views.get(topic_id)
        if view is None:
            continue

        write_json_atomic(d_dir / "entries.json", view)

        participants_by_id: dict = {}
        for p in view.get("participants") or []:
            pid = p.get("id")
            if pid is None:
                continue
            participants_by_id[pid] = p
            participants_by_id[str(pid)] = p

        entry_count = 0
        author = (topic.get("author") or {})
        topic_author_id = author.get("id") or topic.get("user_id")
        topic_author_name = author.get("display_name") or author.get("name")

        for entry, parent_id, depth in _walk_entries(view.get("view") or []):
            entry_count += 1
            entry_id = entry.get("id")
            user_id = entry.get("user_id")
            user_display, user_safe = _user_label_for_entry(participants_by_id, user_id)
            ts = format_canvas_ts(entry.get("created_at"))
            atts = _entry_attachments(entry)

            body_filename = f"{user_safe}_{user_id}_{entry_id}_{ts}_body.html"
            body_path = d_dir / body_filename
            message_html = entry.get("message") or ""
            write_text_atomic(body_path, message_html)
            try:
                body_rel = body_path.relative_to(course_root)
            except ValueError:
                body_rel = body_path

            csvs.discussion_entry({
                "course_id": course_id,
                "topic_id": topic_id,
                "topic_title": topic.get("title"),
                "entry_id": entry_id,
                "parent_entry_id": parent_id,
                "depth": depth,
                "user_id": user_id,
                "user_name": user_display,
                "created_at": entry.get("created_at"),
                "updated_at": entry.get("updated_at"),
                "rating_count": entry.get("rating_count"),
                "rating_sum": entry.get("rating_sum"),
                "deleted": entry.get("deleted"),
                "has_attachment": bool(atts),
                "message_path": str(body_rel),
            })

            for att in atts:
                url = att.get("url")
                if not url:
                    continue
                fname = att.get("filename") or att.get("display_name") or "unnamed"
                dest = d_dir / f"{user_safe}_{user_id}_{entry_id}_{ts}_{safe_name(fname, fallback='unnamed', max_len=80)}"
                att_id = att.get("id")
                downloader.submit(DownloadJob(
                    url=url, dest=dest,
                    manifest_kind="discussion_attachment",
                    manifest_key=f"{course_id}:{topic_id}:{entry_id}:{att_id}",
                    excluded_ext=settings.excluded_extensions,
                ))
                try:
                    rel = dest.relative_to(course_root)
                except ValueError:
                    rel = dest
                csvs.discussion_attachment({
                    "course_id": course_id,
                    "topic_id": topic_id,
                    "topic_title": topic.get("title"),
                    "entry_id": entry_id,
                    "user_id": user_id,
                    "user_name": user_display,
                    "attachment_id": att_id,
                    "original_filename": fname,
                    "local_path": str(rel),
                    "size": att.get("size"),
                    "content_type": att.get("content-type") or att.get("content_type"),
                })

        csvs.discussion_topic({
            "course_id": course_id,
            "topic_id": topic_id,
            "title": topic.get("title"),
            "author_id": topic_author_id,
            "author_name": topic_author_name,
            "posted_at": topic.get("posted_at"),
            "is_announcement": topic.get("is_announcement"),
            "is_graded": topic.get("assignment_id") is not None,
            "assignment_id": topic.get("assignment_id"),
            "discussion_type": topic.get("discussion_type"),
            "lock_at": topic.get("lock_at"),
            "delayed_post_at": topic.get("delayed_post_at"),
            "points_possible": (topic.get("assignment") or {}).get("points_possible"),
            "allow_rating": topic.get("allow_rating"),
            "only_graders_can_rate": topic.get("only_graders_can_rate"),
            "entry_count": entry_count,
        })

        manifest.mark("discussion", key, path=str(d_dir))
        count += 1

    return count
