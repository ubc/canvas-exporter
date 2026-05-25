from __future__ import annotations

import csv
import logging
import os
from pathlib import Path

from canvas_export.canvas_api.rest_client import CanvasClient, CanvasError

from ..manifest import Manifest

log = logging.getLogger(__name__)


def _assignment_col(name: str | None, a_id) -> str:
    base = (name or "").strip() or "Untitled"
    return f"{base} ({a_id})"


def _section_names(enr: dict, sections_by_id: dict[str, str]) -> str:
    sid = enr.get("course_section_id")
    if sid is None:
        return ""
    return sections_by_id.get(str(sid), "")


def _read_grades_csv(grades_csv: Path) -> dict[tuple[str, str], dict]:
    out: dict[tuple[str, str], dict] = {}
    if not grades_csv.exists():
        return out
    with grades_csv.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            uid = (row.get("user_id") or "").strip()
            aid = (row.get("assignment_id") or "").strip()
            if not uid or not aid:
                continue
            out[(uid, aid)] = row
    return out


def export_course_gradebook(
    client: CanvasClient,
    course: dict,
    course_root: Path,
    manifest: Manifest,
    *,
    dry_run: bool = False,
) -> int:
    """Write a wide-format gradebook.csv mirroring the Canvas instructor export."""
    course_id = course["id"]
    manifest_key = str(course_id)
    if manifest.is_done("gradebook", manifest_key) and (course_root / "gradebook.csv").exists():
        return 0

    grades_csv = course_root / "grades.csv"
    if not grades_csv.exists():
        log.info("course %s: grades.csv missing — skipping gradebook", course_id)
        return 0

    try:
        assignments = list(client.list_course_assignments(course_id))
    except CanvasError as e:
        log.warning("course %s: assignments list failed for gradebook: %s", course_id, e)
        return 0

    assignments.sort(
        key=lambda a: (
            a.get("position") if isinstance(a.get("position"), int) else 9_999_999,
            a.get("id") or 0,
        )
    )
    columns: list[tuple[str, str]] = []
    points_by_aid: dict[str, float | None] = {}
    for a in assignments:
        a_id = a.get("id")
        if a_id is None:
            continue
        a_id_s = str(a_id)
        columns.append((_assignment_col(a.get("name"), a_id), a_id_s))
        pp = a.get("points_possible")
        try:
            points_by_aid[a_id_s] = float(pp) if pp is not None else None
        except (TypeError, ValueError):
            points_by_aid[a_id_s] = None

    try:
        sections = list(client.list_course_sections(course_id))
    except CanvasError as e:
        log.warning("course %s: sections list failed: %s", course_id, e)
        sections = []
    sections_by_id = {str(s.get("id")): s.get("name") or "" for s in sections if s.get("id") is not None}

    try:
        enrollments = list(client.list_course_enrollments(course_id))
    except CanvasError as e:
        log.warning("course %s: enrollments list failed: %s", course_id, e)
        return 0

    grades = _read_grades_csv(grades_csv)

    by_user: dict[str, dict] = {}
    user_section_map: dict[str, set[str]] = {}
    for enr in enrollments:
        user = enr.get("user") or {}
        uid = enr.get("user_id") or user.get("id")
        if uid is None:
            continue
        uid_s = str(uid)
        entry = by_user.setdefault(uid_s, {
            "name": user.get("sortable_name") or user.get("name") or "",
            "id": uid_s,
            "sis_user_id": user.get("sis_user_id") or "",
            "sis_login_id": user.get("sis_login_id") or "",
            "login_id": user.get("login_id") or "",
            "current_score": enr.get("grades", {}).get("current_score") if isinstance(enr.get("grades"), dict) else None,
            "final_score": enr.get("grades", {}).get("final_score") if isinstance(enr.get("grades"), dict) else None,
        })
        gr = enr.get("grades") if isinstance(enr.get("grades"), dict) else None
        if gr:
            if gr.get("current_score") is not None:
                entry["current_score"] = gr.get("current_score")
            if gr.get("final_score") is not None:
                entry["final_score"] = gr.get("final_score")
        sec_name = _section_names(enr, sections_by_id)
        if sec_name:
            user_section_map.setdefault(uid_s, set()).add(sec_name)

    for (uid, _aid) in grades:
        if uid not in by_user:
            row = grades[(uid, _aid)]
            by_user[uid] = {
                "name": row.get("user_name") or "",
                "id": uid,
                "sis_user_id": "",
                "sis_login_id": "",
                "login_id": "",
                "current_score": None,
                "final_score": None,
            }

    header = [
        "Student", "ID", "SIS User ID", "SIS Login ID", "Section",
    ] + [c for (c, _) in columns] + ["Current Score", "Final Score"]

    if dry_run:
        log.info("DRY would write gradebook.csv: %d students × %d assignments", len(by_user), len(columns))
        return len(by_user)

    dst = course_root / "gradebook.csv"
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    n_rows = 0
    with tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        pp_row = ["    Points Possible", "", "", "", ""]
        for _col, a_id in columns:
            pp = points_by_aid.get(a_id)
            pp_row.append("" if pp is None else (f"{pp:g}"))
        pp_row += ["(read only)", "(read only)"]
        writer.writerow(pp_row)

        sorted_users = sorted(by_user.items(), key=lambda kv: kv[1]["name"].lower())
        for uid, info in sorted_users:
            sections_joined = ", ".join(sorted(user_section_map.get(uid, set())))
            row = [
                info["name"], info["id"], info["sis_user_id"], info["sis_login_id"],
                sections_joined,
            ]
            for _col, a_id in columns:
                g = grades.get((uid, a_id))
                if g is None:
                    row.append("")
                else:
                    val = g.get("grade")
                    if val in (None, ""):
                        val = g.get("score") or ""
                    row.append(val)
            row.append("" if info.get("current_score") is None else info["current_score"])
            row.append("" if info.get("final_score") is None else info["final_score"])
            writer.writerow(row)
            n_rows += 1

    os.replace(tmp, dst)
    manifest.mark("gradebook", manifest_key, path=str(dst), rows=n_rows)
    log.info("course %s: wrote gradebook.csv (%d students, %d assignments)",
             course_id, n_rows, len(columns))
    return n_rows
