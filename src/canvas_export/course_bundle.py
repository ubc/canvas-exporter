"""The per-course in-memory bundle returned by every fetcher.

A ``CourseBundle`` is a flat container of raw rows (one ``dict`` per row)
from Canvas Data 2 tables. Emitters consume it; fetchers (Postgres, on-disk
bundle files) produce it. New fields are appended at the end with sensible
defaults so test fixtures keep working.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from canvas_export.model.new_quiz import (
    NewQuizItemBankItemRow,
    NewQuizItemBankRow,
    NewQuizItemRow,
    NewQuizRow,
)
from canvas_export.model.rows import (
    AssignmentRow,
    CourseRow,
    ModuleItemRow,
    ModuleRow,
    PageRow,
    QuizRow,
)


class CourseNotFound(Exception):
    """Raised when a course id has no corresponding row in the source."""


@dataclass
class CourseBundle:
    course: CourseRow
    pages: list[PageRow] = field(default_factory=list)
    assignments: list[AssignmentRow] = field(default_factory=list)
    assignment_groups: list[dict[str, Any]] = field(default_factory=list)
    quizzes: list[QuizRow] = field(default_factory=list)
    quiz_questions: list[dict[str, Any]] = field(default_factory=list)
    quiz_groups: list[dict[str, Any]] = field(default_factory=list)
    discussions: list[dict[str, Any]] = field(default_factory=list)
    modules: list[ModuleRow] = field(default_factory=list)
    module_items: list[ModuleItemRow] = field(default_factory=list)
    attachments: list[dict[str, Any]] = field(default_factory=list)
    folders: list[dict[str, Any]] = field(default_factory=list)
    rubrics: list[dict[str, Any]] = field(default_factory=list)
    rubric_associations: list[dict[str, Any]] = field(default_factory=list)
    assignment_overrides: list[dict[str, Any]] = field(default_factory=list)
    external_tools: list[dict[str, Any]] = field(default_factory=list)
    course_sections: list[dict[str, Any]] = field(default_factory=list)
    enrollment_term: dict[str, Any] | None = None
    grading_standards: list[dict[str, Any]] = field(default_factory=list)
    outcome_links: list[dict[str, Any]] = field(default_factory=list)
    learning_outcomes: list[dict[str, Any]] = field(default_factory=list)
    learning_outcome_groups: list[dict[str, Any]] = field(default_factory=list)
    # Single row scalar — the wiki container for this course. Carries
    # ``front_page_url`` (a wiki_pages.url slug) so the index can surface the
    # course home page when ``courses.default_view = 'wiki'``.
    wiki: dict[str, Any] | None = None
    # Course-scoped question banks (Canvas ``assessment_question_banks``) and
    # the questions inside them. Quizzes can pull questions from banks two
    # ways: ``quiz_questions.assessment_question_id`` (direct reference) and
    # ``quiz_groups.assessment_question_bank_id`` (random pull of N questions).
    assessment_question_banks: list[dict[str, Any]] = field(default_factory=list)
    assessment_questions: list[dict[str, Any]] = field(default_factory=list)
    # Files attached to bank questions (context_type='AssessmentQuestion'),
    # which are out of scope for ``attachments`` (course-only). Canvas's
    # IMSCC export packages these blobs under
    # ``web_resources/assessment_questions/<filename>``; this list is what
    # maps the ``/assessment_questions/<aq_id>/files/<file_id>/download``
    # URLs in question HTML back to that rel-path.
    assessment_question_attachments: list[dict[str, Any]] = field(default_factory=list)
    # New Quizzes (Quiz LTI / Quizzes.Next) content fetched from Canvas's
    # ``/api/quiz/v1/`` REST API. Not available via CD2/DAP; populated by the
    # canvas-api-export path's sidecar fetcher. Empty when the sidecar is
    # absent — emitters degrade to today's behaviour (NQ shows as an
    # external-tool assignment with no question content).
    new_quizzes: list[NewQuizRow] = field(default_factory=list)
    new_quiz_items: list[NewQuizItemRow] = field(default_factory=list)
    new_quiz_item_banks: list[NewQuizItemBankRow] = field(default_factory=list)
    new_quiz_item_bank_items: list[NewQuizItemBankItemRow] = field(default_factory=list)
    # Attachments referenced by HTML in this course but owned by a different
    # context — typically the Blueprint master course. CD2 has the rows
    # globally; we fetch them in a second pass after scanning the bundle's
    # HTML for ``/courses/X/files/Y``, ``/assessment_questions/X/files/Y``,
    # and ``/media_attachments_iframe/Y`` URLs whose Y isn't in
    # ``attachments`` or ``assessment_question_attachments``. The IMSCC
    # ships the binaries (under ``web_resources/``); the rewriter matches
    # them by content hash (CD2's ``md5`` column, which is MD5 for older
    # rows and SHA512 for newer ones).
    foreign_attachments: list[dict[str, Any]] = field(default_factory=list)


def count_bundle(b: CourseBundle) -> dict[str, int]:
    return {
        "pages": len(b.pages),
        "assignments": len(b.assignments),
        "quizzes": len(b.quizzes),
        "discussions": len(b.discussions),
        "modules": len(b.modules),
        "files": len(b.attachments),
        "rubrics": len(b.rubrics),
        "question_banks": len(b.assessment_question_banks),
        "bank_questions": len(b.assessment_questions),
        "new_quizzes": len(b.new_quizzes),
        "new_quiz_items": len(b.new_quiz_items),
    }
