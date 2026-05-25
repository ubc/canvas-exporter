"""Course-level constants reused across Moodle emitters."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from canvas_export.emitters.moodle._ids import MoodleIdAllocator


@dataclass(frozen=True)
class CourseRefs:
    canvas_course_id: str
    courseid: int
    course_ctxid: int
    system_ctxid: int
    site_identifier_hash: str

    @classmethod
    def from_canvas(cls, canvas_course_id: str, allocator: MoodleIdAllocator) -> CourseRefs:
        return cls(
            canvas_course_id=str(canvas_course_id),
            courseid=allocator.context_id("course_instance", canvas_course_id),
            course_ctxid=allocator.context_id("course", canvas_course_id),
            system_ctxid=1,
            site_identifier_hash=hashlib.md5(f"canvas:{canvas_course_id}".encode()).hexdigest(),
        )
