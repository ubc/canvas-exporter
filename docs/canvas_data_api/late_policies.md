# late_policies

Contains late/missing policy configurations for courses.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a late policy record.
- `course_id` (courses) — The ID of the course this late policy references.
- `created_at` (datetime) — Timestamp of when a late_policies record was created.
- `updated_at` (datetime) — Timestamp of when a late_policies record was updated.
- `missing_submission_deduction_enabled` (bool) — Whether to apply a deduction for submissions that have not been submitted as of their due date.
- `missing_submission_deduction` (Annotated[Decimal, Precision(5, 2)]) — The amount to award for a missing submission, expressed as a percentage (from 0 to 100) of the assignment's possible points.
- `late_submission_deduction_enabled` (bool) — Whether to apply a deduction for submissions submitted late.
- `late_submission_deduction` (Annotated[Decimal, Precision(5, 2)]) — The amount to deduct from the submission for each interval it is late, expressed as a percentage (from 0 to 100) of the assignment's possible points.
- `late_submission_interval` (Annotated[str, MaxLength(16)]) — The interval at which points should be deducted: valid values are day and hour .
- `late_submission_minimum_percent_enabled` (bool) — True if the points deducted for lateness should be capped.
- `late_submission_minimum_percent` (Annotated[Decimal, Precision(5, 2)]) — If late_submission_minimum_percent_enabled is true, prevents late deductions from bringing a submission below this percentage of the total points. A value between 0 and 100.
