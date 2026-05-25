"""Light typed views over the dict rows that make up a CourseBundle.

These are intentionally thin: they wrap a row dict and expose the fields
the emitters use, with type/None coercion and JSON-string parsing where
appropriate. Everything else stays on `.raw` for the emitter to reach into.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from canvas_export.model.rows import (
    AssignmentRow,
    CourseRow,
    ModuleItemRow,
    ModuleRow,
    PageRow,
)


def _parse_maybe_json(value: Any) -> Any:
    """CD2 columns may arrive as JSON strings, dicts, lists, or None.

    Normalise to the parsed Python object; pass through dicts/lists/None.
    """
    if value is None or isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        try:
            return json.loads(s)
        except ValueError, TypeError:
            return value
    return value


def _parse_submission_types(value: Any) -> list[str]:
    """Canvas stores submission_types as a comma-string, JSON array, or Postgres
    array literal.

    CD2 returns the column as a user-defined enum array
    (``canvas.assignments__submission_types[]``); psycopg has no registered
    loader for it and falls back to the raw text repr ``'{online_quiz}'``.
    Strip the curly braces so the shadow-assignment filter in _plan.py can
    actually match ``online_quiz`` / ``discussion_topic``.
    """
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return []
        if s.startswith("["):
            parsed = _parse_maybe_json(s)
            if isinstance(parsed, list):
                return [str(v) for v in parsed]
        if s.startswith("{") and s.endswith("}"):
            s = s[1:-1]
        return [t.strip().strip('"') for t in s.split(",") if t.strip()]
    return [str(value)]


@dataclass
class Course:
    raw: CourseRow

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def name(self) -> str:
        return self.raw.get("name") or f"Course {self.id}"

    @property
    def code(self) -> str | None:
        return self.raw.get("course_code")

    @property
    def syllabus_body(self) -> str | None:
        return self.raw.get("syllabus_body")


@dataclass
class Page:
    raw: PageRow

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def title(self) -> str:
        return self.raw.get("title") or "Untitled Page"

    @property
    def url(self) -> str | None:
        return self.raw.get("url")

    @property
    def body(self) -> str:
        return self.raw.get("body") or ""

    @property
    def published(self) -> bool:
        if "published" in self.raw and self.raw["published"] is not None:
            return bool(self.raw["published"])
        return self.raw.get("workflow_state") == "active"

    @property
    def front_page(self) -> bool:
        return bool(self.raw.get("front_page"))


@dataclass
class Assignment:
    raw: AssignmentRow

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def title(self) -> str:
        return self.raw.get("title") or f"Assignment {self.id}"

    @property
    def description(self) -> str:
        return self.raw.get("description") or ""

    @property
    def submission_types(self) -> list[str]:
        return _parse_submission_types(self.raw.get("submission_types"))

    @property
    def assignment_group_id(self) -> str | None:
        v = self.raw.get("assignment_group_id")
        return str(v) if v is not None else None


@dataclass
class Discussion:
    raw: dict[str, Any]

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def title(self) -> str:
        return self.raw.get("title") or f"Discussion {self.id}"

    @property
    def message(self) -> str:
        return self.raw.get("message") or ""

    @property
    def is_announcement(self) -> bool:
        # Canvas API v1 exposes a boolean ``is_announcement``; CD2 doesn't
        # have that column and instead encodes it as ``type='Announcement'``
        # on the discussion_topics row.
        if self.raw.get("is_announcement"):
            return True
        t = self.raw.get("type")
        return isinstance(t, str) and t.lower() == "announcement"


@dataclass
class Module:
    raw: ModuleRow

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def name(self) -> str:
        return self.raw.get("name") or f"Module {self.id}"

    @property
    def position(self) -> int:
        return int(self.raw.get("position") or 0)

    @property
    def prerequisite_module_ids(self) -> list[str]:
        v = _parse_maybe_json(self.raw.get("prerequisite_module_ids"))
        if isinstance(v, list):
            return [str(x) for x in v]
        return []

    @property
    def completion_requirements(self) -> list[dict[str, Any]]:
        v = _parse_maybe_json(self.raw.get("completion_requirements"))
        if isinstance(v, list):
            return v
        return []


@dataclass
class ModuleItem:
    raw: ModuleItemRow

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def module_id(self) -> str:
        v = self.raw.get("context_module_id") or self.raw.get("context_id")
        return str(v) if v is not None else ""

    @property
    def content_type(self) -> str | None:
        return self.raw.get("content_type")

    @property
    def content_id(self) -> str | None:
        v = self.raw.get("content_id")
        return str(v) if v is not None else None

    @property
    def title(self) -> str:
        return self.raw.get("title") or "Untitled"

    @property
    def position(self) -> int:
        return int(self.raw.get("position") or 0)

    @property
    def indent(self) -> int:
        return int(self.raw.get("indent") or 0)

    @property
    def url(self) -> str | None:
        return self.raw.get("url")

    @property
    def new_tab(self) -> bool:
        return bool(self.raw.get("new_tab"))

    @property
    def completion_requirement(self) -> dict[str, Any] | None:
        v = _parse_maybe_json(self.raw.get("completion_requirement"))
        if isinstance(v, dict):
            return v
        return None


@dataclass
class Attachment:
    raw: dict[str, Any]

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def display_name(self) -> str:
        return self.raw.get("display_name") or self.raw.get("filename") or f"file_{self.id}"

    @property
    def filename(self) -> str:
        return self.raw.get("filename") or self.display_name

    @property
    def folder_id(self) -> str | None:
        v = self.raw.get("folder_id")
        return str(v) if v is not None else None


@dataclass
class Folder:
    raw: dict[str, Any]

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def full_name(self) -> str:
        return self.raw.get("full_name") or self.raw.get("name") or ""


@dataclass
class Rubric:
    raw: dict[str, Any]

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def title(self) -> str:
        return self.raw.get("title") or f"Rubric {self.id}"

    @property
    def points_possible(self) -> float:
        v = self.raw.get("points_possible")
        return float(v) if v is not None else 0.0

    @property
    def criteria(self) -> list[dict[str, Any]]:
        v = _parse_maybe_json(self.raw.get("data"))
        if isinstance(v, list):
            return v
        return []


@dataclass
class RubricAssociation:
    raw: dict[str, Any]

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def rubric_id(self) -> str:
        return str(self.raw["rubric_id"])

    @property
    def association_id(self) -> str:
        return str(self.raw["association_id"])

    @property
    def association_type(self) -> str | None:
        return self.raw.get("association_type")
