# grading_periods

Stores attributes for grading period. A Grading period is like a "term", essentially used for splitting up the grade book into "periods".

**PK:** `id`

## Columns

- `created_at` (datetime) — Timestamp when record was created.
- `updated_at` (datetime) — Timestamp when record was last updated.
- `workflow_state` (grading_periods__workflow_state) — Life-cycle state for the grading periods.
  - values: `active`, `deleted`
- `grading_period_group_id` (grading_period_groups) — Surrogate ID to the grading period group dataset.
- `start_date` (datetime) — The start date of the grading period.
- `end_date` (datetime) — The end date of the grading period.
- `close_date` (datetime | None) — Grades can only be changed before this close date of the grading period.
- `id` (int64) — The unique identifier for the grading period.
- `title` (Annotated[str, MaxLength(255)] | None) — The title for the grading period.
- `weight` (float64 | None) — A weight value that contributes to the overall weight of a grading period set, used to calculate how much assignments in this period contribute to the total grade.
