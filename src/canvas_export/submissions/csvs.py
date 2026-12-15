from __future__ import annotations

import csv
import threading
from pathlib import Path

GRADES_HEADER = [
    "course_id", "assignment_id", "assignment_name", "assignment_type",
    "user_id", "user_name",
    "group_id", "group_name",
    "score", "grade", "workflow_state", "late", "missing", "excused",
    "submitted_at", "graded_at", "grader_id",
    "attempt", "submission_type",
]

COMMENTS_HEADER = [
    "course_id", "assignment_id", "assignment_name",
    "user_id", "user_name",
    "group_id", "group_name",
    "comment_author_id", "comment_author", "author_role",
    "created_at", "comment",
]

RUBRIC_SCORES_HEADER = [
    "course_id", "assignment_id", "assignment_name",
    "user_id", "user_name",
    "group_id", "group_name",
    "criterion_id", "criterion_description",
    "points", "rating_description", "criterion_comment",
]

ATTACHMENTS_HEADER = [
    "course_id", "assignment_id", "assignment_name", "assignment_type",
    "user_id", "user_name",
    "group_id", "group_name",
    "version", "attempt",
    "attachment_id", "original_filename", "local_path",
    "size", "content_type",
    "is_annotated", "annotated_local_path",
]

QUIZ_RESPONSES_HEADER = [
    "course_id", "quiz_id", "quiz_name",
    "user_id", "attempt",
    "question_id", "question_name", "question_type",
    "points_possible", "points_awarded", "correct", "answer_text",
]

DISCUSSION_TOPICS_HEADER = [
    "course_id", "topic_id", "title",
    "author_id", "author_name", "posted_at",
    "is_announcement", "is_graded", "assignment_id",
    "discussion_type", "lock_at", "delayed_post_at",
    "points_possible", "allow_rating", "only_graders_can_rate",
    "entry_count",
]

DISCUSSION_ENTRIES_HEADER = [
    "course_id", "topic_id", "topic_title",
    "entry_id", "parent_entry_id", "depth",
    "user_id", "user_name",
    "created_at", "updated_at",
    "rating_count", "rating_sum", "deleted",
    "has_attachment", "message_path",
]

DISCUSSION_ATTACHMENTS_HEADER = [
    "course_id", "topic_id", "topic_title",
    "entry_id", "user_id", "user_name",
    "attachment_id", "original_filename",
    "local_path", "size", "content_type",
]

PEER_REVIEWS_HEADER = [
    "course_id", "assignment_id", "assignment_name",
    "reviewer_id", "reviewer_name",
    "reviewee_id", "reviewee_name",
    "workflow_state", "asset_type",
]

GROUP_MEMBERSHIP_HEADER = [
    "course_id", "group_id", "group_name",
    "group_category_id", "group_category_name",
    "user_id", "user_name", "user_email",
]


class CourseCsvs:
    """Thread-safe append-only CSV writers anchored at a course root."""

    def __init__(self, course_root: Path):
        self.course_root = course_root
        self.lock = threading.Lock()
        self._headers_written: set[str] = set()
        self._graded: set[tuple[str, str]] = set()

    def _append(self, name: str, header: list[str], row: dict) -> None:
        path = self.course_root / name
        with self.lock:
            need_header = (
                name not in self._headers_written
                and not (path.exists() and path.stat().st_size > 0)
            )
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
                if need_header:
                    w.writeheader()
                self._headers_written.add(name)
                w.writerow(row)

    def grade(self, row: dict) -> None:
        self._append("grades.csv", GRADES_HEADER, row)
        self._graded.add((str(row.get("assignment_id")), str(row.get("user_id"))))

    def has_grade(self, assignment_id, user_id) -> bool:
        """Whether this run has written the student's grade for the assignment."""
        return (str(assignment_id), str(user_id)) in self._graded

    def comment(self, row: dict) -> None:
        self._append("comments.csv", COMMENTS_HEADER, row)

    def rubric_score(self, row: dict) -> None:
        self._append("rubric_scores.csv", RUBRIC_SCORES_HEADER, row)

    def attachment(self, row: dict) -> None:
        self._append("attachments.csv", ATTACHMENTS_HEADER, row)

    def quiz_response(self, row: dict) -> None:
        self._append("classic_quiz_responses.csv", QUIZ_RESPONSES_HEADER, row)

    def discussion_topic(self, row: dict) -> None:
        self._append("discussion_topics.csv", DISCUSSION_TOPICS_HEADER, row)

    def discussion_entry(self, row: dict) -> None:
        self._append("discussion_entries.csv", DISCUSSION_ENTRIES_HEADER, row)

    def discussion_attachment(self, row: dict) -> None:
        self._append("discussion_attachments.csv", DISCUSSION_ATTACHMENTS_HEADER, row)

    def peer_review(self, row: dict) -> None:
        self._append("peer_reviews.csv", PEER_REVIEWS_HEADER, row)

    def group_membership(self, row: dict) -> None:
        self._append("group_membership.csv", GROUP_MEMBERSHIP_HEADER, row)
