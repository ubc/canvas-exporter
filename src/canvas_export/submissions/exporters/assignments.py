from __future__ import annotations

import concurrent.futures
import logging
import threading
from collections.abc import Iterable, Iterator
from pathlib import Path

from canvas_export.canvas_api.rest_client import CanvasClient, CanvasError

from ..config import SubmissionsConfig
from ..csvs import CourseCsvs
from ..downloader import DownloadJob, FileDownloader, write_json_atomic, write_text_atomic
from ..manifest import Manifest
from ..paths import (
    assignment_dir,
    format_canvas_ts,
    group_submission_dir,
    new_quiz_dir,
    safe_name,
)

log = logging.getLogger(__name__)

_ANNOTATED_URL_WORKERS = 8


def _submission_has_annotations(sub: dict, att: dict) -> bool:
    if (sub.get("annotations_count") or 0) > 0:
        return True
    if att.get("canvadoc_document_id"):
        return True
    if att.get("submission_annotation_url") or att.get("submission_annotations_url"):
        return True
    return bool(sub.get("workflow_state") == "graded" and (sub.get("grader_id") or sub.get("graded_at")))


def _user_label(user: dict | None, user_id: int) -> str:
    if user and (user.get("sortable_name") or user.get("name")):
        return safe_name(user.get("sortable_name") or user.get("name"))
    return f"user_{user_id}"


def _since_ok(since: str | None, submitted_at: str | None) -> bool:
    if not since:
        return True
    if not submitted_at:
        return False
    return submitted_at[: len(since)] >= since


def _rubric_lookup(rubric: list | None) -> dict:
    out: dict = {}
    for c in rubric or []:
        cid = c.get("id")
        if cid is None:
            continue
        out[str(cid)] = {
            "description": c.get("description"),
            "ratings": {
                str(r.get("id")): r.get("description")
                for r in (c.get("ratings") or [])
                if r.get("id") is not None
            },
        }
    return out


def _iter_submissions(client: CanvasClient, course_id: int) -> tuple[Iterable[dict], bool]:
    bulk_iter = client.bulk_course_submissions(course_id)
    first: dict | None = None
    bulk_failed = False
    try:
        first = next(bulk_iter)
    except StopIteration:
        pass
    except CanvasError as e:
        log.warning("course %s: bulk submissions failed: %s", course_id, e)
        bulk_failed = True

    if first is None:
        if not bulk_failed:
            log.warning(
                "course %s: bulk submissions endpoint returned 0 records — "
                "falling back to per-assignment loop", course_id,
            )

        def _fallback() -> Iterator[dict]:
            try:
                assignments = list(client.list_course_assignments(course_id))
            except CanvasError as e:
                log.warning("course %s: assignments list failed: %s", course_id, e)
                return
            for a in assignments:
                a_id = a.get("id")
                if a_id is None:
                    continue
                try:
                    for sub in client.list_assignment_submissions(course_id, a_id):
                        sub.setdefault("assignment", a)
                        yield sub
                except CanvasError as e:
                    log.warning(
                        "course %s: per-assignment submissions failed for %s: %s",
                        course_id, a_id, e,
                    )

        return _fallback(), True

    def _chain() -> Iterator[dict]:
        yield first
        yield from bulk_iter

    return _chain(), False


def _comment_dedup_key(c: dict) -> tuple:
    return (c.get("id"), c.get("created_at"), c.get("comment"))


def _version_has_content(version: dict) -> bool:
    return any(version.get(k) for k in ("attachments", "body", "url", "media_comment"))


def _pick_submitter(group_subs: list[dict]) -> dict | None:
    best: dict | None = None
    best_attempt = -1
    for sub in group_subs:
        history = sub.get("submission_history") or [sub]
        if not any(_version_has_content(v) for v in history):
            continue
        attempt = sub.get("attempt") or 0
        if attempt > best_attempt:
            best = sub
            best_attempt = attempt
    return best


def _grade_row(course_id: int, assignment: dict, assignment_type: str, sub: dict,
               user_id, user_name_display: str, group: dict | None) -> dict:
    return {
        "course_id": course_id,
        "assignment_id": assignment.get("id"),
        "assignment_name": assignment.get("name"),
        "assignment_type": assignment_type,
        "user_id": user_id,
        "user_name": user_name_display,
        "group_id": (group or {}).get("id"),
        "group_name": (group or {}).get("name"),
        "score": sub.get("score"),
        "grade": sub.get("grade"),
        "workflow_state": sub.get("workflow_state"),
        "late": sub.get("late"),
        "missing": sub.get("missing"),
        "excused": sub.get("excused"),
        "submitted_at": sub.get("submitted_at"),
        "graded_at": sub.get("graded_at"),
        "grader_id": sub.get("grader_id"),
        "attempt": sub.get("attempt"),
        "submission_type": sub.get("submission_type"),
    }


def _classify_comment_author(c: dict, submission_user_id, peer_reviewers: set) -> str:
    author_id = c.get("author_id")
    if author_id is None:
        return "instructor"
    if submission_user_id is not None and str(author_id) == str(submission_user_id):
        return "self"
    if str(author_id) in peer_reviewers:
        return "peer"
    return "instructor"


def _comment_row(course_id: int, assignment: dict, user_id, user_name_display: str,
                 group: dict | None, c: dict, author_role: str) -> dict:
    return {
        "course_id": course_id,
        "assignment_id": assignment.get("id"),
        "assignment_name": assignment.get("name"),
        "user_id": user_id,
        "user_name": user_name_display,
        "group_id": (group or {}).get("id"),
        "group_name": (group or {}).get("name"),
        "comment_author_id": c.get("author_id"),
        "comment_author": c.get("author_name") or (c.get("author") or {}).get("display_name"),
        "author_role": author_role,
        "created_at": c.get("created_at"),
        "comment": c.get("comment"),
    }


def _rubric_row(course_id: int, assignment: dict, user_id, user_name_display: str,
                group: dict | None, crit_id, entry: dict, rub_lookup: dict) -> dict:
    crit = rub_lookup.get(str(crit_id), {})
    rating_id = (entry or {}).get("rating_id")
    return {
        "course_id": course_id,
        "assignment_id": assignment.get("id"),
        "assignment_name": assignment.get("name"),
        "user_id": user_id,
        "user_name": user_name_display,
        "group_id": (group or {}).get("id"),
        "group_name": (group or {}).get("name"),
        "criterion_id": crit_id,
        "criterion_description": crit.get("description"),
        "points": (entry or {}).get("points"),
        "rating_description": (crit.get("ratings") or {}).get(str(rating_id)) if rating_id is not None else None,
        "criterion_comment": (entry or {}).get("comments"),
    }


def _attachment_row(course_id: int, assignment: dict, assignment_type: str,
                    user_id, user_name_display: str, group: dict | None,
                    version_idx: int, version: dict, sub: dict,
                    att: dict, local_path: str,
                    annotated_local_path: str | None = None) -> dict:
    return {
        "course_id": course_id,
        "assignment_id": assignment.get("id"),
        "assignment_name": assignment.get("name"),
        "assignment_type": assignment_type,
        "user_id": user_id,
        "user_name": user_name_display,
        "group_id": (group or {}).get("id"),
        "group_name": (group or {}).get("name"),
        "version": version_idx,
        "attempt": version.get("attempt") or sub.get("attempt"),
        "attachment_id": att.get("id"),
        "original_filename": att.get("filename") or att.get("display_name") or "unnamed",
        "local_path": local_path,
        "size": att.get("size"),
        "content_type": att.get("content-type") or att.get("content_type"),
        "is_annotated": "true" if annotated_local_path else "",
        "annotated_local_path": annotated_local_path or "",
    }


def _save_link(version: dict, dest_dir: Path, base: str) -> None:
    """Write the link a student submitted, for a submission that is one."""
    link = None
    if version.get("submission_type") == "online_url":
        link = version.get("url")
    elif version.get("submission_type") == "basic_lti_launch":
        # What the student handed in through a tool. `url` is Canvas's way into the tool.
        link = version.get("external_tool_url") or version.get("url")
    if link:
        write_text_atomic(dest_dir / f"{base}_link.txt", f"{link}\n")


def _submit_recording(
    *,
    version: dict,
    dest_dir: Path,
    base: str,
    manifest_key: str,
    settings: SubmissionsConfig,
    downloader: FileDownloader,
) -> tuple[dict, Path] | None:
    """Queue the download of a media recording. Returns it in the shape of an attachment,
    with where it goes, or None when the version has no recording."""
    media = version.get("media_comment") or {}
    media_id = media.get("media_id")
    if not media_id:
        return None
    name = safe_name(media.get("display_name") or f"recording_{media_id}", max_len=70)
    # Canvas converts every recording, audio too, to MP4.
    if not name.lower().endswith(".mp4"):
        name += ".mp4"
    dest = dest_dir / f"{base}_{name}"
    downloader.submit(DownloadJob(
        url=media.get("url"), dest=dest,
        manifest_kind="media", manifest_key=f"{manifest_key}:{media_id}",
        excluded_ext=settings.excluded_extensions,
        refuse_html=True,
    ))
    return {"id": media_id, "filename": name, "content-type": media.get("content-type")}, dest


def _assignment_type(assignment: dict) -> str:
    if assignment.get("is_quiz_lti_assignment"):
        return "new_quiz"
    if "online_quiz" in (assignment.get("submission_types") or []):
        return "classic_quiz"
    return "assignment"


_PREFETCH_MISS = object()


def _new_annotated_state() -> dict:
    return {"_lock": threading.Lock()}


def _mark_annotated_state(annotated_state: dict, *, success: bool) -> None:
    lock = annotated_state.get("_lock")
    if lock is not None:
        with lock:
            if success:
                annotated_state["any_success"] = True
            elif not annotated_state.get("any_success"):
                annotated_state["unavailable"] = True
    else:
        if success:
            annotated_state["any_success"] = True
        elif not annotated_state.get("any_success"):
            annotated_state["unavailable"] = True


def _eligible_for_annotated(settings: SubmissionsConfig, sub: dict, att: dict, annotated_state: dict) -> bool:
    if not getattr(settings, "do_annotated_pdfs", True):
        return False
    if annotated_state.get("unavailable"):
        return False
    if not att.get("preview_url"):
        return False
    if sub.get("id") is None or att.get("id") is None:
        return False
    return _submission_has_annotations(sub, att)


def _prefetch_annotated_sessions(
    client: CanvasClient,
    pairs: list[tuple[dict, dict]],
    annotated_state: dict,
) -> dict[tuple, object]:
    if not pairs:
        return {}

    def _lookup(pair: tuple[dict, dict]) -> tuple[tuple, object]:
        sub, att = pair
        sub_id = sub.get("id")
        att_id = att.get("id")
        try:
            session = client.resolve_canvadocs_session(att.get("preview_url"))
        except CanvasError as e:
            log.info("canvadoc session error sub=%s att=%s: %s", sub_id, att_id, e)
            session = None
        return (sub_id, att_id), session

    results: dict[tuple, object] = {}
    with concurrent.futures.ThreadPoolExecutor(
        max_workers=min(_ANNOTATED_URL_WORKERS, len(pairs)),
        thread_name_prefix="anno-sess",
    ) as ex:
        for key, session in ex.map(_lookup, pairs):
            results[key] = session

    _mark_annotated_state(
        annotated_state,
        success=any(s is not None for s in results.values()),
    )
    return results


def _maybe_submit_annotated_pdf(
    *,
    client: CanvasClient,
    settings: SubmissionsConfig,
    sub: dict,
    att: dict,
    dest: Path,
    course_root: Path,
    downloader: FileDownloader,
    annotated_state: dict,
    session_cache: dict | None = None,
) -> str | None:
    if not _eligible_for_annotated(settings, sub, att, annotated_state):
        return None
    sub_id = sub.get("id")
    att_id = att.get("id")

    if session_cache is not None:
        session = session_cache.get((sub_id, att_id), _PREFETCH_MISS)
        if session is _PREFETCH_MISS:
            try:
                session = client.resolve_canvadocs_session(att.get("preview_url"))
            except CanvasError as e:
                log.info("canvadoc session error sub=%s att=%s: %s", sub_id, att_id, e)
                session = None
    else:
        try:
            session = client.resolve_canvadocs_session(att.get("preview_url"))
        except CanvasError as e:
            log.info("canvadoc session error sub=%s att=%s: %s", sub_id, att_id, e)
            return None

    if not session:
        return None

    annotated_dest = dest.with_name(dest.name + ".annotated.pdf")

    def _factory() -> str | None:
        if annotated_state.get("unavailable"):
            return None
        try:
            return client.get_merged_document_url(session)
        except CanvasError as e:
            log.info("merged-documents error sub=%s att=%s: %s", sub_id, att_id, e)
            return None

    downloader.submit(DownloadJob(
        url=None,
        dest=annotated_dest,
        manifest_kind="annotated",
        manifest_key=f"{sub_id}:{att_id}",
        excluded_ext=set(),
        headers={"Authorization": None},
        url_factory=_factory,
    ))
    try:
        return str(annotated_dest.relative_to(course_root))
    except ValueError:
        return str(annotated_dest)


def export_course_assignments(
    client: CanvasClient,
    settings: SubmissionsConfig,
    course: dict,
    course_root: Path,
    downloader: FileDownloader,
    manifest: Manifest,
    csvs: CourseCsvs,
    peer_review_index: dict | None = None,
) -> tuple[int, int, bool]:
    """Buffer the submissions stream and emit CSV rows + downloads, group-aware.

    Returns (n_assignments_seen, n_submissions_seen, fallback_used).
    """
    course_id = course["id"]
    n_subs = 0
    peer_review_index = peer_review_index or {}
    annotated_state: dict = _new_annotated_state()

    subs_iter, fallback_used = _iter_submissions(client, course_id)

    by_assignment: dict[int, dict] = {}
    for sub in subs_iter:
        a = sub.get("assignment") or {}
        a_id = a.get("id")
        if a_id is None:
            continue
        bucket = by_assignment.setdefault(a_id, {"assignment": a, "subs": []})
        bucket["subs"].append(sub)

    for a_id, bucket in by_assignment.items():
        assignment = bucket["assignment"]
        subs = bucket["subs"]
        is_nq = bool(assignment.get("is_quiz_lti_assignment"))
        assignment_type = _assignment_type(assignment)
        a_dir = new_quiz_dir(course_root, assignment) if is_nq else assignment_dir(course_root, assignment)

        if settings.verbose:
            log.info("assignment: %s (%s, %s, %d subs)",
                     assignment.get("name"), a_id, assignment_type, len(subs))

        rubric = assignment.get("rubric")
        rub_lookup = _rubric_lookup(rubric) if rubric else {}
        if rubric and not is_nq:
            write_json_atomic(a_dir / "rubric.json", {
                "assignment_id": a_id,
                "assignment_name": assignment.get("name"),
                "rubric": rubric,
                "rubric_settings": assignment.get("rubric_settings"),
                "use_rubric_for_grading": assignment.get("use_rubric_for_grading"),
            })

        groups: dict[int | None, list[dict]] = {}
        for sub in subs:
            g = sub.get("group") or {}
            groups.setdefault(g.get("id"), []).append(sub)

        per_assignment_reviewers = peer_review_index.get(a_id, {})

        session_cache: dict[tuple, object] = {}
        if not annotated_state.get("unavailable"):
            eligible_pairs: list[tuple[dict, dict]] = []
            seen: set[tuple] = set()
            for sub in subs:
                if not _since_ok(settings.since, sub.get("submitted_at")):
                    continue
                history = sub.get("submission_history") or [sub]
                if settings.latest_only:
                    history = history[-1:]
                for version in history:
                    for att in version.get("attachments") or []:
                        if not _eligible_for_annotated(settings, sub, att, annotated_state):
                            continue
                        key = (sub.get("id"), att.get("id"))
                        if key in seen:
                            continue
                        seen.add(key)
                        eligible_pairs.append((sub, att))
            if eligible_pairs:
                session_cache = _prefetch_annotated_sessions(
                    client, eligible_pairs, annotated_state,
                )

        for group_key, group_subs in groups.items():
            if group_key is None:
                _process_individual_subs(
                    client=client,
                    course_id=course_id,
                    settings=settings,
                    assignment=assignment,
                    assignment_type=assignment_type,
                    a_dir=a_dir,
                    course_root=course_root,
                    downloader=downloader,
                    csvs=csvs,
                    rub_lookup=rub_lookup,
                    subs=group_subs,
                    reviewers_by_user=per_assignment_reviewers,
                    annotated_state=annotated_state,
                    session_cache=session_cache,
                )
            else:
                _process_group_subs(
                    client=client,
                    course_id=course_id,
                    settings=settings,
                    assignment=assignment,
                    assignment_type=assignment_type,
                    is_nq=is_nq,
                    course_root=course_root,
                    downloader=downloader,
                    csvs=csvs,
                    rub_lookup=rub_lookup,
                    group_subs=group_subs,
                    reviewers_by_user=per_assignment_reviewers,
                    annotated_state=annotated_state,
                    session_cache=session_cache,
                )
            n_subs += len(group_subs)

    return (len(by_assignment), n_subs, fallback_used)


def _process_individual_subs(
    *,
    client: CanvasClient,
    course_id: int,
    settings: SubmissionsConfig,
    assignment: dict,
    assignment_type: str,
    a_dir: Path,
    course_root: Path,
    downloader: FileDownloader,
    csvs: CourseCsvs,
    rub_lookup: dict,
    subs: list[dict],
    reviewers_by_user: dict,
    annotated_state: dict,
    session_cache: dict | None = None,
) -> None:
    a_id = assignment.get("id")
    for sub in subs:
        user = sub.get("user") or {}
        user_id = sub.get("user_id") or user.get("id")
        user_name_safe = _user_label(user, user_id)
        user_name_display = user.get("name") or user_name_safe

        csvs.grade(_grade_row(course_id, assignment, assignment_type, sub,
                              user_id, user_name_display, None))

        peer_reviewers = reviewers_by_user.get(str(user_id), set()) if user_id is not None else set()
        for c in sub.get("submission_comments") or []:
            role = _classify_comment_author(c, user_id, peer_reviewers)
            csvs.comment(_comment_row(course_id, assignment, user_id,
                                       user_name_display, None, c, role))

        for crit_id, entry in (sub.get("rubric_assessment") or {}).items():
            csvs.rubric_score(_rubric_row(course_id, assignment, user_id,
                                           user_name_display, None,
                                           crit_id, entry, rub_lookup))

        if not _since_ok(settings.since, sub.get("submitted_at")):
            continue

        history = sub.get("submission_history") or [sub]
        if settings.latest_only:
            history = history[-1:]

        for idx, version in enumerate(history, start=1):
            ts = format_canvas_ts(version.get("submitted_at"))
            base = f"{user_name_safe}_{user_id}_v{idx}_{ts}"

            body = version.get("body")
            if body:
                write_text_atomic(a_dir / f"{base}_body.html", body)
            if assignment_type != "new_quiz":
                _save_link(version, a_dir, base)

            recording = _submit_recording(
                version=version, dest_dir=a_dir, base=base,
                manifest_key=f"{course_id}:{a_id}:{user_id}:{idx}",
                settings=settings, downloader=downloader,
            )
            if recording:
                media, dest = recording
                csvs.attachment(_attachment_row(course_id, assignment, assignment_type,
                                                 user_id, user_name_display, None,
                                                 idx, version, sub, media,
                                                 str(dest.relative_to(course_root))))

            for att in version.get("attachments") or []:
                fname = att.get("filename") or att.get("display_name") or "unnamed"
                dest = a_dir / f"{base}_{safe_name(fname, fallback='unnamed', max_len=80)}"
                url = att.get("url")
                if not url:
                    continue
                downloader.submit(DownloadJob(
                    url=url, dest=dest,
                    manifest_kind="attachment",
                    manifest_key=f"{course_id}:{a_id}:{user_id}:{idx}:{att.get('id')}",
                    excluded_ext=settings.excluded_extensions,
                ))
                try:
                    rel = dest.relative_to(course_root)
                except ValueError:
                    rel = dest
                annotated_rel = _maybe_submit_annotated_pdf(
                    client=client, settings=settings, sub=sub, att=att, dest=dest,
                    course_root=course_root,
                    downloader=downloader, annotated_state=annotated_state,
                    session_cache=session_cache,
                )
                csvs.attachment(_attachment_row(course_id, assignment, assignment_type,
                                                 user_id, user_name_display, None,
                                                 idx, version, sub, att, str(rel),
                                                 annotated_local_path=annotated_rel))


def _process_group_subs(
    *,
    client: CanvasClient,
    course_id: int,
    settings: SubmissionsConfig,
    assignment: dict,
    assignment_type: str,
    is_nq: bool,
    course_root: Path,
    downloader: FileDownloader,
    csvs: CourseCsvs,
    rub_lookup: dict,
    group_subs: list[dict],
    reviewers_by_user: dict,
    annotated_state: dict,
    session_cache: dict | None = None,
) -> None:
    a_id = assignment.get("id")
    group: dict = {}
    for sub in group_subs:
        g = sub.get("group") or {}
        if g.get("id"):
            group = g
            break

    grade_individually = bool(assignment.get("grade_group_students_individually"))

    unioned_comments: list[dict] = []
    group_rubric_assessment: dict = {}
    if not grade_individually:
        seen_keys: set[tuple] = set()
        for sub in group_subs:
            for c in sub.get("submission_comments") or []:
                k = _comment_dedup_key(c)
                if k in seen_keys:
                    continue
                seen_keys.add(k)
                unioned_comments.append(c)
        for sub in group_subs:
            ra = sub.get("rubric_assessment") or {}
            if ra:
                group_rubric_assessment = ra
                break

    submitter = _pick_submitter(group_subs)

    for sub in group_subs:
        user = sub.get("user") or {}
        user_id = sub.get("user_id") or user.get("id")
        user_name_safe = _user_label(user, user_id)
        user_name_display = user.get("name") or user_name_safe

        csvs.grade(_grade_row(course_id, assignment, assignment_type, sub,
                              user_id, user_name_display, group))

        if grade_individually:
            member_comments = sub.get("submission_comments") or []
            member_rubric = sub.get("rubric_assessment") or {}
        else:
            member_comments = unioned_comments
            member_rubric = group_rubric_assessment

        peer_reviewers = reviewers_by_user.get(str(user_id), set()) if user_id is not None else set()
        for c in member_comments:
            role = _classify_comment_author(c, user_id, peer_reviewers)
            csvs.comment(_comment_row(course_id, assignment, user_id,
                                       user_name_display, group, c, role))

        for crit_id, entry in member_rubric.items():
            csvs.rubric_score(_rubric_row(course_id, assignment, user_id,
                                           user_name_display, group,
                                           crit_id, entry, rub_lookup))

    if submitter is None:
        return

    if not _since_ok(settings.since, submitter.get("submitted_at")):
        return

    g_dir = group_submission_dir(course_root, assignment, group, is_nq=is_nq)
    history = submitter.get("submission_history") or [submitter]
    if settings.latest_only:
        history = history[-1:]

    for idx, version in enumerate(history, start=1):
        ts = format_canvas_ts(version.get("submitted_at"))
        base = f"v{idx}_{ts}"

        body = version.get("body")
        if body:
            write_text_atomic(g_dir / f"{base}_body.html", body)
        if not is_nq:
            _save_link(version, g_dir, base)

        recording = _submit_recording(
            version=version, dest_dir=g_dir, base=base,
            manifest_key=f"{course_id}:{a_id}:group_{group.get('id')}:{idx}",
            settings=settings, downloader=downloader,
        )
        if recording:
            media, dest = recording
            for sub in group_subs:
                user = sub.get("user") or {}
                user_id = sub.get("user_id") or user.get("id")
                csvs.attachment(_attachment_row(course_id, assignment, assignment_type,
                                                 user_id,
                                                 user.get("name") or _user_label(user, user_id),
                                                 group, idx, version, sub, media,
                                                 str(dest.relative_to(course_root))))

        for att in version.get("attachments") or []:
            fname = att.get("filename") or att.get("display_name") or "unnamed"
            dest = g_dir / f"{base}_{safe_name(fname, fallback='unnamed')}"
            url = att.get("url")
            if not url:
                continue
            downloader.submit(DownloadJob(
                url=url, dest=dest,
                manifest_kind="attachment",
                manifest_key=f"{course_id}:{a_id}:group_{group.get('id')}:{idx}:{att.get('id')}",
                excluded_ext=settings.excluded_extensions,
            ))
            try:
                rel = dest.relative_to(course_root)
            except ValueError:
                rel = dest

            annotated_rel = _maybe_submit_annotated_pdf(
                client=client, settings=settings, sub=submitter, att=att, dest=dest,
                course_root=course_root,
                downloader=downloader, annotated_state=annotated_state,
                session_cache=session_cache,
            )

            for sub in group_subs:
                user = sub.get("user") or {}
                user_id = sub.get("user_id") or user.get("id")
                user_name_safe = _user_label(user, user_id)
                user_name_display = user.get("name") or user_name_safe
                csvs.attachment(_attachment_row(course_id, assignment, assignment_type,
                                                 user_id, user_name_display, group,
                                                 idx, version, sub, att, str(rel),
                                                 annotated_local_path=annotated_rel))
