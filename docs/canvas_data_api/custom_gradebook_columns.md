# custom_gradebook_columns

Contains configuration information for custom Gradebook columns defined for specific courses.

**PK:** `id`

## Columns

- `created_at` (datetime) — Timestamp of when a custom_gradebook_columns record was created.
- `updated_at` (datetime) — Timestamp of when a custom_gradebook_columns record was updated.
- `workflow_state` (custom_gradebook_columns__workflow_state) — Life-cycle state for the custom gradebook column.
  - values: `active`, `hidden`, `deleted`
- `course_id` (courses) — The ID of the course that defines this column.
- `teacher_notes` (bool) — True if this column represents the predefined Notes column in Gradebook.
- `position` (int32) — The ordering of this column among the columns defined for this course.
- `id` (int64) — The unique identifier for a custom Gradebook column data definition.
- `read_only` (bool) — If true, the contents of this column cannot be edited from Gradebook.
- `title` (Annotated[str, MaxLength(255)]) — The title of the column, as displayed in Gradebook.
