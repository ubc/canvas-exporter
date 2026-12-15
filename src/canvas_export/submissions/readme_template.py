"""The README.txt content written into each course's submissions folder."""

README_TEMPLATE = """Canvas Course Submissions Export
================================

Everything for one course lives in this folder. The CSVs at the top are the
instructor-facing surface — open them in Excel and filter to taste.

Top-level CSVs
--------------
grades.csv
    One row per submission. The `assignment_type` column is one of
    `assignment`, `classic_quiz`, or `new_quiz` — filter on it to separate
    the three. A classic quiz's row has the grade Canvas counts, which
    isn't always the latest attempt's. Columns: course_id, assignment_id, assignment_name,
    assignment_type, user_id, user_name, group_id, group_name, score,
    grade, workflow_state, late, missing, excused, submitted_at, graded_at,
    grader_id, attempt, submission_type.

comments.csv
    One row per comment on a submission. The `author_role` column is one of
    `self` (the student commenting on their own work), `peer` (another
    student via a peer review), or `instructor` (anyone else — staff,
    grader, TA). Columns: course_id, assignment_id, assignment_name,
    user_id, user_name, group_id, group_name, comment_author_id,
    comment_author, author_role, created_at, comment.

rubric_scores.csv
    One row per (student × rubric criterion). The criterion description and
    rating description are looked up from the assignment's rubric so the
    row is readable on its own. Columns: course_id, assignment_id,
    assignment_name, user_id, user_name, group_id, group_name,
    criterion_id, criterion_description, points, rating_description,
    criterion_comment.

attachments.csv
    Index of every student file written to disk. `local_path` is relative
    to this folder. If the attachment was annotated in SpeedGrader and the
    DocViewer/Canvadocs export was available, `is_annotated` is "true" and
    `annotated_local_path` points at a sibling `<file>.annotated.pdf`.
    Columns: course_id, assignment_id, assignment_name, assignment_type,
    user_id, user_name, group_id, group_name, version, attempt,
    attachment_id, original_filename, local_path, size, content_type,
    is_annotated, annotated_local_path.

gradebook.csv
    Wide-format gradebook mirroring the instructor download. One row per
    enrolled student, one column per assignment (`<Assignment Name> (<id>)`),
    plus Current Score and Final Score from Canvas's own rollup. A
    "Points Possible" pseudo-row sits between the header and the student
    rows to match Canvas's format. SIS columns are included here because
    instructors expect them in this file (unlike the quiz analysis CSVs).

classic_quiz_responses.csv
    One row per (student × classic-quiz question × attempt). All classic
    quizzes share this one file — filter on quiz_id or quiz_name. For
    complex answer shapes (matching, multi-answer) the `answer_text` cell
    holds a compact JSON string. Columns: course_id, quiz_id, quiz_name,
    user_id, attempt, question_id, question_name, question_type,
    points_possible, points_awarded, correct, answer_text.

    NEW QUIZZES ARE NOT IN THIS FILE. Per-question student responses for
    New Quizzes cannot be retrieved via the Canvas REST API — the
    necessary endpoint is on the Quizzes LTI service and only accepts
    LTI 1.3 JWTs, not Canvas API tokens. Submission-level NQ data (score,
    attempt, status, comments) is in the other top-level CSVs; for
    per-question NQ answers the supported alternative is Canvas Data 2
    (`new_quizzes_quiz_results`, `new_quizzes_quiz_item_results`).

discussion_topics.csv
    One row per discussion topic. `is_graded` and `assignment_id` let you
    join graded discussions back to grades.csv. Columns: course_id,
    topic_id, title, author_id, author_name, posted_at, is_announcement,
    is_graded, assignment_id, discussion_type, lock_at, delayed_post_at,
    points_possible, allow_rating, only_graders_can_rate, entry_count.

discussion_entries.csv
    One row per discussion post or reply. `parent_entry_id` and `depth`
    reconstruct the reply tree; `message_path` points at the HTML body
    written under discussions/<topic>/. Columns: course_id, topic_id,
    topic_title, entry_id, parent_entry_id, depth, user_id, user_name,
    created_at, updated_at, rating_count, rating_sum, deleted,
    has_attachment, message_path.

discussion_attachments.csv
    Index of files attached to discussion entries (one row per file).
    Columns: course_id, topic_id, topic_title, entry_id, user_id,
    user_name, attachment_id, original_filename, local_path, size,
    content_type.

peer_reviews.csv
    One row per assigned peer review on a peer-review-enabled assignment.
    Cross-reference with comments.csv (author_role=peer) for the actual
    text feedback. Per-criterion peer rubric scores are NOT exported —
    Canvas only returns the instructor rubric assessment via the
    submissions endpoint. Columns: course_id, assignment_id,
    assignment_name, reviewer_id, reviewer_name, reviewee_id,
    reviewee_name, workflow_state, asset_type.

group_membership.csv
    One row per (group × member). Useful for interpreting `group_id` /
    `group_name` on grades.csv, comments.csv, etc. Empty groups appear as
    one row with null user fields. Columns: course_id, group_id,
    group_name, group_category_id, group_category_name, user_id,
    user_name, user_email.

Folders
-------
assignments/<name>_<id>/
    rubric.json                       rubric definition (criteria + ratings)
    <student>_..._<file>              student-submitted file
    <student>_..._body.html           text-entry submission body, if any
    <student>_..._link.txt            website address submitted, if any
    <student>_..._<recording>.mp4     audio or video recording, if any
    group_<id>_<name>/<file>          shared files for group submissions

classic_quizzes/<name>_<id>/
    quiz.json                         quiz metadata
    student_analysis.csv              Canvas "Student Analysis" Quiz Report,
                                      one row per (student × attempt) with
                                      per-question columns. SIS columns
                                      stripped. Written when Reports API
                                      access is available.
    (Per-question student answers are also in ../classic_quiz_responses.csv.)

new_quizzes/<name>_<id>/
    assignment.json                   NQ assignment metadata
    student_analysis.csv              Best-effort: the New Quizzes Service
                                      student_analysis report (SIS columns
                                      stripped). Written only when the
                                      New Quizzes API accepts the token.
    <student>_..._<file>              any uploaded files (rare; only for
                                      file-upload NQ items)
    Submission-level data (score, attempt, status, comments) is in the
    top-level CSVs — filter on assignment_type=new_quiz.

discussions/<topic>_<id>/
    topic.json                        discussion topic metadata
    topic_message.html                topic prompt body
    entries.json                      raw discussion view (full reply tree)
    <user>_<uid>_<entry>_<ts>_body.html
                                      per-entry HTML body (one per post/reply)
    <user>_<uid>_<entry>_<ts>_<file>  files attached to a reply

Bookkeeping
-----------
_course.json     Canvas course metadata.
manifest.jsonl   Resume bookkeeping. Records which downloads have completed
                 so a re-run with --resume skips finished files.
failed.log      Any download failures, and quiz attempts or answers that couldn't be
                fetched, one per line, with HTTP status.
README.txt      This file.
"""
