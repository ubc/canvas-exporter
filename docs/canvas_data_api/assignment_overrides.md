# assignment_overrides

Stores records for assignment due date overrides. There may be many records in this table for each assignment. Use the data in this table to calculate actual due, all day, lock and unlock dates/times.

**PK:** `id`

## Columns

- `id` (int64) — The ID of the assignment_override .
- `created_at` (datetime) — Timestamp of when the assignment_override was created.
- `updated_at` (datetime) — Timestamp of when the assignment_override was last updated.
- `workflow_state` (assignment_overrides__workflow_state) — Gives the workflow state of this record.
  - values: `active`, `deleted`
- `due_at` (datetime | None) — The new due at date-time for this group of users.
- `unlock_at` (datetime | None) — The new unlock at date-time for this group of users.
- `lock_at` (datetime | None) — The new lock at date-time for this group of users.
- `all_day` (bool | None) — Indicates if the all_day field overrides the original all_day field in the table assignment for this group of users.
- `assignment_version` (int32 | None) — The version of the assignment this override is applied to.
- `set_type` (assignment_overrides__set_type | None) — Used in conjunction with set_id , this field tells us what type of foreign relation is used.
  - values: `Group`, `CourseSection`, `ADHOC`, `Noop`, `Course`
- `set_id` (None | groups | course_sections) — The primary key for the object type described in set_id .
- `due_at_overridden` (bool) — Indicates if the unlock_at field overrides the original.
- `unlock_at_overridden` (bool) — Indicates if the unlock_at field overrides the original unlock_at field in the table assignment for this group of users.
- `lock_at_overridden` (bool) — Indicates if the lock_at field overrides the original lock_at field in the table assignment for this group of users.
- `quiz_id` (quizzes | None) — Identifies the quiz the override is associated with.
- `quiz_version` (int32 | None) — The version of the quiz this override is applied to.
- `assignment_id` (assignments | None) — Identifies the assignment the override is associated with.
- `all_day_date` (date | None) — The new date version of the due date if the all_day flag is true.
- `title` (Annotated[str, MaxLength(255)]) — The title for this assignment_override .
