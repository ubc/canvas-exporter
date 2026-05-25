# quiz_groups

This table stores attributes for quiz group.

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)] | None) — The name of the question group.
- `id` (int64) — The ID of the question group.
- `created_at` (datetime) — Time when the quiz question was created.
- `updated_at` (datetime) — Time when the quiz question was last updated.
- `assessment_question_bank_id` (assessment_question_banks | None) — The ID of the Assessment question bank to pull questions from.
- `quiz_id` (quizzes) — The ID of the Quiz the question group belongs to.
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported the quiz group.
- `pick_count` (int32 | None) — The number of questions to pick from the group to display to the student.
- `question_points` (float64 | None) — The amount of points allotted to each question in the group.
- `position` (int32 | None) — The order in which the question group will be retrieved and displayed.
