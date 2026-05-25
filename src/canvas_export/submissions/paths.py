from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

_BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

_MAX_NAME_LEN = 120


def _truncate_bytes(s: str, max_bytes: int) -> str:
    encoded = s.encode("utf-8")
    if len(encoded) <= max_bytes:
        return s
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def _truncate_name(name: str, max_len: int) -> str:
    if len(name.encode("utf-8")) <= max_len:
        return name
    stem, dot, ext = name.rpartition(".")
    if dot and stem and len(ext) <= 10:
        keep = max_len - len(ext) - 1
        if keep > 0:
            return f"{_truncate_bytes(stem, keep)}.{ext}"
    return _truncate_bytes(name, max_len)


def safe_name(value: str, fallback: str = "unnamed", max_len: int = _MAX_NAME_LEN) -> str:
    if value is None:
        return fallback
    cleaned = _BAD_CHARS.sub("_", str(value)).strip().strip(".")
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = _truncate_name(cleaned, max_len).strip().strip(".")
    return cleaned or fallback


def format_canvas_ts(value: str | None) -> str:
    if not value:
        return "no_date"
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ"):
        try:
            return datetime.strptime(value, fmt).strftime("%Y%m%d_%H%M%S")
        except ValueError:
            continue
    return "invalid_date"


def course_dir(base: Path, course: dict) -> Path:
    identifier = course.get("_export_identifier")
    if identifier:
        return base / safe_name(identifier)
    name = safe_name(course.get("name") or course.get("course_code") or "course")
    return base / f"{name}_{course['id']}"


def assignment_dir(course_root: Path, assignment: dict) -> Path:
    name = safe_name(assignment.get("name") or "assignment")
    return course_root / "assignments" / f"{name}_{assignment['id']}"


def discussion_dir(course_root: Path, topic: dict) -> Path:
    name = safe_name(topic.get("title") or "topic")
    return course_root / "discussions" / f"{name}_{topic['id']}"


def classic_quiz_dir(course_root: Path, quiz: dict) -> Path:
    name = safe_name(quiz.get("title") or "quiz")
    return course_root / "classic_quizzes" / f"{name}_{quiz['id']}"


def new_quiz_dir(course_root: Path, assignment: dict) -> Path:
    name = safe_name(assignment.get("name") or "new_quiz")
    return course_root / "new_quizzes" / f"{name}_{assignment['id']}"


def group_submission_dir(course_root: Path, assignment: dict, group: dict, is_nq: bool = False) -> Path:
    a_dir = new_quiz_dir(course_root, assignment) if is_nq else assignment_dir(course_root, assignment)
    gname = safe_name(group.get("name") or f"group_{group.get('id')}")
    return a_dir / f"group_{group['id']}_{gname}"
