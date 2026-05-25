# submission_comments

This table contains attributes related to the submission comments feature in Canvas.

**PK:** `id`

## Columns

- `id` (int64) — The ID of this submission comment.
- `comment` (bounded_str | None) — The text of the submission comment.
- `submission_id` (submissions | None) — The ID of the associated submission.
- `created_at` (datetime) — The date this comment was created.
- `updated_at` (datetime) — The date this comment was updated.
- `context_id` (courses | None) — The ID of the course this comment is associated with.
- `context_type` (submission_comments__context_type | None) — The type of the object represented by context_id , typically Course .
  - values: `Course`
- `author_id` (users | None) — The ID of the commenting user.
- `media_comment_id` (Annotated[str, MaxLength(255)] | None) — For media comments, the ID of the associated media object.
- `media_comment_type` (submission_comments__media_comment_type | None) — For media comments, the type of the associated media object.
  - values: `audio`, `video`, `audio/aac`, `audio/amr`, `audio/flac`, `audio/mp4`, `audio/mpeg`, `audio/ogg`, `audio/vnd.dlna.adts`, `audio/wav`, `audio/webm`, `audio/x-m4a`, `audio/x-ms-wma`, `audio/x-wav`, `video/3gpp`, `video/avi`, `video/mp4`, `video/mpeg`, `video/ogg`, `video/quicktime`, `video/webm`, `video/x-m4v`, `video/x-matroska`, `video/x-ms-asf`, `video/x-ms-wmv`, `video/x-msvideo`
- `attachment_ids` (bounded_str | None) — A comma-separated list of attachment IDs associated with this comment.
- `attempt` (int32 | None) — The particular attempt (on the associated submission) that this comment pertains to.
- `hidden` (bool | None) — True if this comment is not visible to the owner of the submission.
- `author_name` (Annotated[str, MaxLength(255)] | None) — The name of the commenting user.
- `group_comment_id` (Annotated[str, MaxLength(255)] | None) — For group assignments, a value that is unique for all copies of this comment on submissions in the same group.
- `assessment_request_id` (assessment_requests | None) — For peer-reviewed assignments, the ID of the Assessment Request this comment is associated with.
- `anonymous` (bool | None) — True if this is a peer-reviewed comment for an assignment with anonymous peer reviews enabled. Does not apply to instructor comments for anonymously-graded assignments.
- `teacher_only_comment` (bool | None) — Indicates whether the comment was provided by a teacher.
- `provisional_grade_id` (moderated_grading_provisional_grades | None) — For moderated assignments, the provisional grade this comment is tied to.
- `draft` (bool) — True if this comment was saved as a draft.
- `edited_at` (datetime | None) — The date this comment was last edited.
