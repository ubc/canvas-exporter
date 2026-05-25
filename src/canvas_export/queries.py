"""SQL templates for fetching one course's worth of data from Canvas Data 2.

Every query lives here. If your CD2 / DAP layout uses different table names
(e.g. `modules` instead of `context_modules`), edit this file — nothing
elsewhere needs to change.

All queries take one parameter: `%(course_id)s` (psycopg pyformat). The
`{db}` placeholder is interpolated with `.format(db=...)` *before* parameter
substitution, so never accept untrusted input for the schema name.

Workflow filter: `workflow_state != 'deleted'` (or `file_state != 'deleted'`
for attachments). Published, unpublished, draft, and archived rows are all
included.
"""

from __future__ import annotations

COURSE_SQL = """
SELECT *
FROM {db}.courses
WHERE id = %(course_id)s
"""

PAGES_SQL = """
SELECT *
FROM {db}.wiki_pages
WHERE context_type = 'Course' AND context_id = %(course_id)s
  AND workflow_state != 'deleted'
"""

# Single row (or zero) — the wiki container that owns this course's pages.
# We need ``front_page_url`` (a wiki_pages.url slug) to know which page is the
# course's home page when ``courses.default_view = 'wiki'``. CD2 has no
# ``wiki_pages.front_page`` flag the way the Canvas API exposes; the
# authoritative pointer lives on ``wikis``.
WIKI_SQL = """
SELECT w.*
FROM {db}.wikis w
JOIN {db}.courses c ON c.wiki_id = w.id
WHERE c.id = %(course_id)s
"""

ASSIGNMENTS_SQL = """
SELECT *
FROM {db}.assignments
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND workflow_state != 'deleted'
"""

ASSIGNMENT_GROUPS_SQL = """
SELECT *
FROM {db}.assignment_groups
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND workflow_state != 'deleted'
"""

QUIZZES_SQL = """
SELECT *
FROM {db}.quizzes
WHERE context_id = %(course_id)s AND workflow_state != 'deleted'
"""

# `workflow_state` on quiz_questions is NULL for the majority of rows in CD2
# (~8M NULL vs ~1.5M 'active' as of 2026-05). Plain `!= 'deleted'` would drop
# every NULL row because `NULL != 'deleted'` evaluates to NULL, not TRUE — that
# wiped out all questions for some courses. `IS DISTINCT FROM` keeps NULLs.
QUIZ_QUESTIONS_SQL = """
SELECT qq.*
FROM {db}.quiz_questions qq
JOIN {db}.quizzes q ON q.id = qq.quiz_id
WHERE q.context_id = %(course_id)s
  AND qq.workflow_state IS DISTINCT FROM 'deleted'
ORDER BY qq.quiz_id, qq.position
"""

QUIZ_GROUPS_SQL = """
SELECT qg.*
FROM {db}.quiz_groups qg
JOIN {db}.quizzes q ON q.id = qg.quiz_id
WHERE q.context_id = %(course_id)s
ORDER BY qg.quiz_id, qg.position
"""

DISCUSSIONS_SQL = """
SELECT *
FROM {db}.discussion_topics
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND workflow_state != 'deleted'
"""

MODULES_SQL = """
SELECT *
FROM {db}.context_modules
WHERE context_id = %(course_id)s AND workflow_state != 'deleted'
ORDER BY position
"""

MODULE_ITEMS_SQL = """
SELECT *
FROM {db}.content_tags
WHERE context_module_id IN (
  SELECT id FROM {db}.context_modules
  WHERE context_id = %(course_id)s AND workflow_state != 'deleted'
)
AND workflow_state != 'deleted'
ORDER BY context_module_id, position
"""

ATTACHMENTS_SQL = """
SELECT *
FROM {db}.attachments
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND file_state != 'deleted'
"""

FOLDERS_SQL = """
SELECT *
FROM {db}.folders
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND workflow_state != 'deleted'
"""

RUBRICS_SQL = """
SELECT *
FROM {db}.rubrics
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND workflow_state != 'deleted'
"""

RUBRIC_ASSOCIATIONS_SQL = """
SELECT *
FROM {db}.rubric_associations
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND workflow_state != 'deleted'
"""

# Per-section / per-group due-date exceptions on assignments. ADHOC overrides
# (set_type='ADHOC') reference per-student set_ids and are excluded — these
# courses are exported into a new system before any students are enrolled.
ASSIGNMENT_OVERRIDES_SQL = """
SELECT ao.*
FROM {db}.assignment_overrides ao
JOIN {db}.assignments a ON a.id = ao.assignment_id
WHERE a.context_id = %(course_id)s AND a.context_type = 'Course'
  AND ao.workflow_state != 'deleted'
  AND ao.set_type != 'ADHOC'
ORDER BY ao.assignment_id, ao.id
"""

# LTI tool configurations scoped to this course. Account-level tools that
# course module items reference are out of scope.
EXTERNAL_TOOLS_SQL = """
SELECT *
FROM {db}.context_external_tools
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND workflow_state != 'deleted'
"""

# Section shells. Section ids are referenced by assignment_overrides where
# set_type='CourseSection'. No enrolment join.
COURSE_SECTIONS_SQL = """
SELECT *
FROM {db}.course_sections
WHERE course_id = %(course_id)s AND workflow_state != 'deleted'
"""

# Single row (or zero) — the term this course belongs to.
ENROLLMENT_TERM_SQL = """
SELECT et.*
FROM {db}.enrollment_terms et
JOIN {db}.courses c ON c.enrollment_term_id = et.id
WHERE c.id = %(course_id)s
  AND et.workflow_state != 'deleted'
"""

# Custom grading scales attached to the course.
GRADING_STANDARDS_SQL = """
SELECT *
FROM {db}.grading_standards
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND workflow_state != 'deleted'
"""

# Course-level outcome alignment tags (the rows that link outcomes to this
# course). Per-assignment outcome alignments live in content_tags too but
# under different context_type values; that's tier-2.
OUTCOME_LINKS_SQL = """
SELECT *
FROM {db}.content_tags
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND tag_type = 'learning_outcome_association'
  AND workflow_state != 'deleted'
"""

# The outcome definitions that this course's content_tags reference.
LEARNING_OUTCOMES_SQL = """
SELECT lo.*
FROM {db}.learning_outcomes lo
WHERE lo.id IN (
  SELECT content_id FROM {db}.content_tags
  WHERE context_id = %(course_id)s AND context_type = 'Course'
    AND tag_type = 'learning_outcome_association'
    AND content_type = 'LearningOutcome'
    AND workflow_state != 'deleted'
)
"""

LEARNING_OUTCOME_GROUPS_SQL = """
SELECT *
FROM {db}.learning_outcome_groups
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND workflow_state != 'deleted'
"""

# Course-scoped question banks. Account-scoped banks (context_type='Account')
# are out of scope: scoping bank questions to a single account is meaningless
# when restoring a single course, and the bank's ownership wouldn't translate.
ASSESSMENT_QUESTION_BANKS_SQL = """
SELECT *
FROM {db}.assessment_question_banks
WHERE context_id = %(course_id)s AND context_type = 'Course'
  AND workflow_state != 'deleted'
"""

# Questions inside this course's banks. Filter on the bank's context, not
# assessment_questions.context_* (which the Canvas docs mark as a deprecated
# delegation field). workflow_state can be NULL the same way quiz_questions
# is — use IS DISTINCT FROM to keep NULL rows.
ASSESSMENT_QUESTIONS_SQL = """
SELECT aq.*
FROM {db}.assessment_questions aq
JOIN {db}.assessment_question_banks aqb ON aqb.id = aq.assessment_question_bank_id
WHERE aqb.context_id = %(course_id)s AND aqb.context_type = 'Course'
  AND aqb.workflow_state != 'deleted'
  AND aq.workflow_state IS DISTINCT FROM 'deleted'
ORDER BY aq.assessment_question_bank_id, aq.position, aq.id
"""

# Files attached to questions in this course's banks. Canvas stores these
# under context_type='AssessmentQuestion' (not 'Course'), so ATTACHMENTS_SQL
# doesn't see them — that's what leaves
# `/assessment_questions/<aq_id>/files/<file_id>/download` image URLs in
# question HTML unresolvable. The IMSCC export bundles the same blobs as
# ``web_resources/assessment_questions/<filename>``; rewriting needs the
# file row to map file_id → filename. The inner SELECT mirrors
# ASSESSMENT_QUESTIONS_SQL's scoping (joined on the bank's course context).
ASSESSMENT_QUESTION_ATTACHMENTS_SQL = """
SELECT a.*
FROM {db}.attachments a
WHERE a.context_type = 'AssessmentQuestion'
  AND a.file_state != 'deleted'
  AND a.context_id IN (
    SELECT aq.id
    FROM {db}.assessment_questions aq
    JOIN {db}.assessment_question_banks aqb ON aqb.id = aq.assessment_question_bank_id
    WHERE aqb.context_id = %(course_id)s AND aqb.context_type = 'Course'
      AND aqb.workflow_state != 'deleted'
      AND aq.workflow_state IS DISTINCT FROM 'deleted'
  )
"""

# Bulk lookup of attachment rows by id, used by the "foreign attachments"
# second-pass in the orchestrator. Blueprint-synced HTML carries URLs that
# reference master-course attachment ids; the scoped queries above don't see
# them because they filter by ``context_id = %(course_id)s``. The narrow
# column list (no ``SELECT *``) is intentional — these rows go into the
# bundle cache and we want the on-disk footprint kept tight.
#
# Caller passes a ``list[int]`` for ``%(ids)s`` (psycopg adapts to a Postgres
# array literal for ``id = ANY(%s)``). Returns whatever subset of ``ids``
# actually exists in the table; missing ids silently drop out, which is the
# desired behaviour (means the file was deleted or moved out of CD2's reach).
ATTACHMENTS_BY_IDS_SQL = """
SELECT id, display_name, filename, size, md5, content_type
FROM {db}.attachments
WHERE id = ANY(%(ids)s)
  AND file_state != 'deleted'
"""


ALL_QUERIES: dict[str, str] = {
    "course": COURSE_SQL,
    "pages": PAGES_SQL,
    "wiki": WIKI_SQL,
    "assignments": ASSIGNMENTS_SQL,
    "assignment_groups": ASSIGNMENT_GROUPS_SQL,
    "quizzes": QUIZZES_SQL,
    "quiz_questions": QUIZ_QUESTIONS_SQL,
    "quiz_groups": QUIZ_GROUPS_SQL,
    "discussions": DISCUSSIONS_SQL,
    "modules": MODULES_SQL,
    "module_items": MODULE_ITEMS_SQL,
    "attachments": ATTACHMENTS_SQL,
    "folders": FOLDERS_SQL,
    "rubrics": RUBRICS_SQL,
    "rubric_associations": RUBRIC_ASSOCIATIONS_SQL,
    "assignment_overrides": ASSIGNMENT_OVERRIDES_SQL,
    "external_tools": EXTERNAL_TOOLS_SQL,
    "course_sections": COURSE_SECTIONS_SQL,
    "enrollment_term": ENROLLMENT_TERM_SQL,
    "grading_standards": GRADING_STANDARDS_SQL,
    "outcome_links": OUTCOME_LINKS_SQL,
    "learning_outcomes": LEARNING_OUTCOMES_SQL,
    "learning_outcome_groups": LEARNING_OUTCOME_GROUPS_SQL,
    "assessment_question_banks": ASSESSMENT_QUESTION_BANKS_SQL,
    "assessment_questions": ASSESSMENT_QUESTIONS_SQL,
    "assessment_question_attachments": ASSESSMENT_QUESTION_ATTACHMENTS_SQL,
}
