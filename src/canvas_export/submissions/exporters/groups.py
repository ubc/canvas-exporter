from __future__ import annotations

import logging
from pathlib import Path

from canvas_export.canvas_api.rest_client import CanvasClient, CanvasError

from ..csvs import CourseCsvs

log = logging.getLogger(__name__)


def export_course_groups(
    client: CanvasClient,
    course: dict,
    course_root: Path,
    csvs: CourseCsvs,
) -> int:
    course_id = course["id"]
    n_rows = 0

    try:
        groups = list(client.list_course_groups(course_id))
    except CanvasError as e:
        log.warning("course %s: groups list failed: %s", course_id, e)
        return 0

    for g in groups:
        gid = g.get("id")
        gname = g.get("name")
        category = g.get("group_category") or {}
        cat_id = category.get("id") or g.get("group_category_id")
        cat_name = category.get("name")
        users = g.get("users") or []

        if not users:
            csvs.group_membership({
                "course_id": course_id,
                "group_id": gid,
                "group_name": gname,
                "group_category_id": cat_id,
                "group_category_name": cat_name,
                "user_id": None,
                "user_name": None,
                "user_email": None,
            })
            n_rows += 1
            continue

        for u in users:
            csvs.group_membership({
                "course_id": course_id,
                "group_id": gid,
                "group_name": gname,
                "group_category_id": cat_id,
                "group_category_name": cat_name,
                "user_id": u.get("id"),
                "user_name": u.get("name") or u.get("display_name") or u.get("sortable_name"),
                "user_email": u.get("email") or u.get("login_id"),
            })
            n_rows += 1

    return n_rows
