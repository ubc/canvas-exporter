# grading_period_groups

Stores attributes for grading period groups, which are a group of grading periods.

**PK:** `id`

## Columns

- `account_id` (accounts | None) — Points to the account associated with the group.
- `created_at` (datetime) — Timestamp when record was created.
- `updated_at` (datetime) — Timestamp when record was last updated.
- `workflow_state` (grading_period_groups__workflow_state) — Life-cycle state for the grading period group.
  - values: `active`, `deleted`
- `course_id` (courses | None) — Identifies the course.
- `weighted` (bool | None) — Whether to weight individual grading periods within this grading group.
- `display_totals_for_all_grading_periods` (bool) — If set, shows the option to display the totals for all grading periods within this group on the student grades page and the gradebook.
- `id` (int64) — Primary key for the grading period groups.
- `title` (Annotated[str, MaxLength(255)] | None) — The title for this grading period group.
