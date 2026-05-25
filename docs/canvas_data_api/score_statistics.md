# score_statistics

This table stores aggregate statistics for scores on individual assignments.

**PK:** `id`

## Columns

- `created_at` (datetime) — The date this statistics object was created.
- `updated_at` (datetime) — The date this statistics object was updated.
- `assignment_id` (assignments) — The ID of the assignment referred to by this object.
- `mean` (float64) — The mean score for all graded submissions on this assignment.
- `count` (int32) — The number of submissions that have been graded for this assignment, excluding excused submissions.
- `minimum` (float64) — The lowest score for any graded submission on this assignment.
- `id` (int64) — The ID of the statistics object.
- `maximum` (float64) — The highest score for any graded submission on this assignment.
