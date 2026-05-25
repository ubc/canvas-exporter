"""``canvas-exporter submissions`` — pull student submission data from Canvas REST API.

Companion to ``canvas-exporter pipeline`` (offline-format course backups). This
subcommand downloads everything a student submitted and everything an
instructor gave back, for one course or many: per-course CSVs (grades,
comments, rubric scores, attachments, classic-quiz responses, discussion
topics/entries, peer reviews, group membership), plus binary attachments and
SpeedGrader-annotated PDFs on disk.

Ported from the standalone ``canvas-assignment-submission-download`` project
(titled "Canvas Submission Export"); behaviour-preserving.
"""

from .config import SubmissionsConfig
from .orchestrator import export_course_submissions

__all__ = ["SubmissionsConfig", "export_course_submissions"]
