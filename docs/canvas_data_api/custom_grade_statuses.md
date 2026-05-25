# custom_grade_statuses

Stores custom grade status definitions for accounts. Custom grade statuses allow accounts to define custom labels and colors for submission statuses.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for the custom grade status.
- `color` (Annotated[str, MaxLength(7)]) — The hex color code for the status (e.g., #FF0000).
- `name` (Annotated[str, MaxLength(14)]) — The display name for the status.
- `workflow_state` (custom_grade_statuses__workflow_state) — The current state of the custom grade status.
  - values: `active`, `deleted`
- `created_by_id` (users) — The ID of the user who created this status.
- `deleted_by_id` (users | None) — The ID of the user who deleted this status.
- `created_at` (datetime) — Timestamp when the status was created.
- `updated_at` (datetime) — Timestamp when the status was last updated.
- `applies_to_submissions` (bool) — Whether this status can be applied to submissions.
- `applies_to_final_grade` (bool) — Whether this status affects final grades.
- `allow_final_grade_value` (bool) — Whether to allow a final grade value when this status is applied.
