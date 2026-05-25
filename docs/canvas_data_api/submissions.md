# submissions

This table stores submission records for an assignment.

**PK:** `id`

## Columns

- `id` (int64) — Primary key of this record in the Canvas submissions dataset.
- `attachment_id` (attachments | None) — The ID of an attachment belonging to this submission if submission_type is online_url . Generally superseded by attachment_ids .
- `course_id` (courses) — The ID of the associated assignment's course.
- `user_id` (users) — The ID of the user who created the submission.
- `created_at` (datetime | None) — Timestamp of when the submission was created.
- `updated_at` (datetime | None) — Timestamp of when the submission was last updated.
- `workflow_state` (submissions__workflow_state) — Life-cycle state for the submission.
  - values: `graded`, `pending_review`, `submitted`, `unsubmitted`, `deleted`
- `assignment_id` (assignments) — The ID of the associated assignment.
- `media_comment_id` (Annotated[str, MaxLength(255)] | None) — For media comments, the ID of the media object associated with this comment, as a string.
- `media_comment_type` (submissions__media_comment_type | None) — For media comments, the type of the media object associated with this comment.
  - values: `audio`, `audio/*`, `video`, `video/*`, `audio/aac`, `audio/amr`, `audio/flac`, `audio/mp4`, `audio/mpeg`, `audio/ogg`, `audio/vnd.dlna.adts`, `audio/wav`, `audio/webm`, `audio/x-m4a`, `audio/x-ms-wma`, `audio/x-wav`, `video/3gpp`, `video/avi`, `video/mp4`, `video/mpeg`, `video/ogg`, `video/quicktime`, `video/webm`, `video/x-m4v`, `video/x-matroska`, `video/x-ms-asf`, `video/x-ms-wmv`, `video/x-msvideo`
- `attachment_ids` (bounded_str | None) — A comma-delimited string representing the IDs of attachments belonging to this submission.
- `posted_at` (datetime | None) — The date this submission was posted to the student, or NULL if it has not been posted.
- `group_id` (groups | None) — Foreign key to the groups table.
- `score` (float64 | None) — The raw score.
- `attempt` (int32 | None) — The number of attempts made including this one.
- `submitted_at` (datetime | None) — The timestamp when the assignment was submitted. Note: this date may be missing even though the assignment was submitted and graded (example scenarios: paper assignments, submissions through external tools, no submission required, etc.); additionally, if the student failed to submit an assignment by the due date, the assignment can be graded by the instructor (and will be missing a submitted_at date).
- `quiz_submission_id` (quiz_submissions | None) — Foreign key to the quiz_submissions dataset (if submission_type is online_quiz ). If this field contains a value it means that the assignment is a quiz.
- `extra_attempts` (int32 | None) — Extra submission attempts allowed for the given user and assignment.
- `grading_period_id` (grading_periods | None) — The ID of the grading period that this submission's assignment belongs to.
- `grade` (Annotated[str, MaxLength(255)] | None) — Letter grade mapped from the score by the grading scheme.
- `submission_type` (submissions__submission_type | None) — The type of submission.
  - values: `basic_lti_launch`, `discussion_topic`, `external_tool`, `media_recording`, `online_file_upload`, `online_quiz`, `online_text_entry`, `online_upload`, `online_url`, `student_annotation`
- `processed` (bool | None) — Valid only when there is a file/attachment associated with the submission. By default, this attribute is set to false when making the assignment submission. When a submission has a file/attachment associated with it, upon submitting the assignment a snapshot is saved and its value is set to true . Defaults to NULL.
- `grade_matches_current_submission` (bool | None) — A boolean flag which is false if the student has re-submitted since the submission was last graded. Valid only when a score has been assigned to a submission. This is set to false if a student makes a new submission to an already graded assignment. This is done to indicate that the current grade given by the teacher is not for the most recent submission by the student. It is set to true if a score has been given and there is no new submission. Defaults to NULL.
- `published_score` (float64 | None) — The raw score (identical to score).
- `published_grade` (Annotated[str, MaxLength(255)] | None) — Valid only for a graded submission. The values are strings that reflect the grading type used. For example, a scoring method of points will show 4 if given a 4 out of 5 , and a scoring method of letter grade will show B for the same score (assuming a grading scale where 80-90% is a B ). Defaults to NULL.
- `graded_at` (datetime | None) — Timestamp of when the submission was graded.
- `student_entered_score` (float64 | None) — A "what-if" score that the student has entered for this submission.
- `grader_id` (users | None) — The ID of the user who graded the submission. This will be NULL for submissions that haven't been graded yet. It will be a positive number if a real user has graded the submission and a negative number if the submission was graded by a process (e.g. Quiz auto-grader and auto-grading LTI tools). Specifically auto-graded quizzes set grader_id to the negative of the quiz ID. Submissions auto-graded by LTI tools set grader_id to the negative of the tool ID.
- `submission_comments_count` (int32 | None) — A count of the number of comments made on this submission.
- `media_object_id` (media_objects | None) — The ID of the associated MediaObject.
- `turnitin_data` (json | None) — A YAML string representing plagiarism data associated with this submission.
- `cached_due_date` (datetime | None) — The de-normalized cached due date for this submission.
- `excused` (bool | None) — Whether the assignment is excused. Excused assignments have no impact on a user's grade.
- `graded_anonymously` (bool | None) — Denotes how the grading has been performed. Possible values are graded_anonymously and not_graded_anonymously .
- `late_policy_status` (Annotated[str, MaxLength(16)] | None) — The status of the submission in relation to the late policy. Only reflects statuses manually applied by a grader. Can be late, missing, none, or NULL.
- `points_deducted` (Annotated[Decimal, Precision(12, 2)] | None) — The amount of points automatically deducted from the score by the missing/late policy for a late or missing assignment.
- `seconds_late_override` (int64 | None) — For late submissions, the amount of time (in seconds) the submission is late by.
- `lti_user_id` (bounded_str | None) — The LTI context ID of the submitter.
- `anonymous_id` (Annotated[str, MaxLength(5)] | None) — A unique short ID identifying this submission without reference to the owning user.
- `last_comment_at` (datetime | None) — The date of the last non-draft comment on this submission by a user other than the submitter.
- `cached_quiz_lti` (bool) — True if the associated assignment is a Quizzes.Next assignment.
- `cached_tardiness` (Annotated[str, MaxLength(16)] | None) — (deprecated) The status of the submission in relation to the late policy, including automatically-applied statuses. Can be late , missing or NULL. This column is deprecated and will never be populated.
- `custom_grade_status_id` (custom_grade_statuses | None) — Foreign key to the custom_grade_statuses table, indicating the custom grade status applied to this submission.
- `resource_link_lookup_uuid` (UUID | None) — When the submission is from an LTI tool, the resource link lookup ID is assigned to the submission in order to recover the custom parameters.
- `redo_request` (bool) — True if the assignment has been reassigned to the student for resubmission.
- `body` (bounded_str | None) — The content of the submission, if it was submitted directly in a text field.
- `url` (Annotated[str, MaxLength(255)] | None) — URL content for the submission.
