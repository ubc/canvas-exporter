from __future__ import annotations

import logging
from pathlib import Path

from canvas_export.canvas_api.rest_client import CanvasClient, CanvasError

from ..config import SubmissionsConfig
from ..csvs import CourseCsvs

log = logging.getLogger(__name__)


def export_course_peer_reviews(
    client: CanvasClient,
    settings: SubmissionsConfig,
    course: dict,
    course_root: Path,
    csvs: CourseCsvs,
) -> tuple[int, dict]:
    """Walk peer-review-enabled assignments and emit peer_reviews.csv.

    Returns (n_rows, index) where ``index`` is
    ``{assignment_id: {reviewee_user_id_str: set(reviewer_user_id_str)}}``.
    """
    course_id = course["id"]
    n_rows = 0
    index: dict = {}

    name_by_id: dict = {}

    try:
        assignments = list(client.list_course_assignments(course_id))
    except CanvasError as e:
        log.warning("course %s: assignments list failed for peer reviews: %s", course_id, e)
        return (0, index)

    for a in assignments:
        if not a.get("peer_reviews"):
            continue
        a_id = a.get("id")
        if a_id is None:
            continue

        try:
            reviews = list(client.list_assignment_peer_reviews(course_id, a_id))
        except CanvasError as e:
            log.warning("course %s assignment %s: peer reviews fetch failed: %s",
                        course_id, a_id, e)
            continue

        per_assignment = index.setdefault(a_id, {})

        for r in reviews:
            reviewer_id = r.get("assessor_id") or (r.get("assessor") or {}).get("id")
            reviewee_id = r.get("user_id") or (r.get("user") or {}).get("id")
            reviewer_user = r.get("assessor") or {}
            reviewee_user = r.get("user") or {}
            reviewer_name = reviewer_user.get("display_name") or reviewer_user.get("name")
            reviewee_name = reviewee_user.get("display_name") or reviewee_user.get("name")

            if reviewer_id is not None and reviewer_name:
                name_by_id.setdefault(str(reviewer_id), reviewer_name)
            if reviewee_id is not None and reviewee_name:
                name_by_id.setdefault(str(reviewee_id), reviewee_name)

            if reviewee_id is not None and reviewer_id is not None:
                per_assignment.setdefault(str(reviewee_id), set()).add(str(reviewer_id))

            csvs.peer_review({
                "course_id": course_id,
                "assignment_id": a_id,
                "assignment_name": a.get("name"),
                "reviewer_id": reviewer_id,
                "reviewer_name": reviewer_name,
                "reviewee_id": reviewee_id,
                "reviewee_name": reviewee_name,
                "workflow_state": r.get("workflow_state"),
                "asset_type": r.get("asset_type"),
            })
            n_rows += 1

    return (n_rows, index)
