# assignment_override_students

Stores measures related to ad hoc users for whom an assignment override exists.

**PK:** `id`

## Columns

- `id` (int64) — The ID of the Assignment Override Student.
- `user_id` (users) — Identifies the user.
- `created_at` (datetime) — Timestamp of when the assignment_override_student record was created.
- `updated_at` (datetime) — Timestamp of when the assignment_override_student was last updated.
- `workflow_state` (assignment_override_students__workflow_state) — Life-cycle state for assignment override students record.
  - values: `active`, `deleted`
- `assignment_id` (assignments | None) — Identifies the assignment the override is associated with.
- `quiz_id` (quizzes | None) — Identifies the quiz the override is associated with.
- `assignment_override_id` (assignment_overrides) — Identifies the assignment override dimension.
