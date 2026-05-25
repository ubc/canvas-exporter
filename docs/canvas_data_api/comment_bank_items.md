# comment_bank_items

Stores user comments that have been added to the comment bank.

**PK:** `id`

## Columns

- `user_id` (users) — The ID of the user who created the comment bank item.
- `created_at` (datetime) — Timestamp of when the comment_bank_item record was created.
- `updated_at` (datetime) — Timestamp of when the comment_bank_item record was updated.
- `workflow_state` (comment_bank_items__workflow_state) — Workflow status of the comment bank item.
  - values: `active`, `deleted`
- `course_id` (courses) — Identifies the course.
- `id` (int64) — The ID of the comment bank item.
- `comment` (bounded_str) — The text of the comment bank item.
