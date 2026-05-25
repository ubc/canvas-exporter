# content_participation_counts

Shows students a count of the number of submissions they have that have something unread.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a content participation count record.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime) — Timestamp showing when a content_participation_counts record was created.
- `updated_at` (datetime) — Timestamp showing when a content_participation_counts record was updated.
- `context_id` (courses | None) — The unique identifier of a content_participation_counts's context (course).
- `context_type` (content_participation_counts__context_type | None) — The type of the object represented by context_id.
  - values: `Course`
- `unread_count` (int32 | None) — The number of unread actions for this user on this course.
- `content_type` (content_participation_counts__content_type | None) — The type of content.
  - values: `Submission`
