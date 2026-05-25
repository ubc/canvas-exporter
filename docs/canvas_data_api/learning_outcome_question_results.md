# learning_outcome_question_results

Attributes for the results of answered questions which have been associated with a learning outcome.

**PK:** `id`

## Columns

- `created_at` (datetime) — Timestamp of when a learning_outcome_question_results record was created.
- `updated_at` (datetime) — Timestamp of when a learning_outcome_question_results record was updated.
- `learning_outcome_id` (learning_outcomes | None) — Foreign key to the learning outcome this record is associated with.
- `associated_asset_id` (assessment_questions | None) — Polymorphic foreign key to the associated asset (currently always Assessment Question) used to generate this result.
- `associated_asset_type` (learning_outcome_question_results__associated_asset_type | None) — Type of the associated asset (currently always Assessment Question).
  - values: `AssessmentQuestion`
- `learning_outcome_result_id` (learning_outcome_results | None) — Identifies the learning outcome result.
- `score` (float64 | None) — The student's score.
- `possible` (float64 | None) — Total number of points possible.
- `mastery` (bool | None) — Boolean indicating whether user achieved mastery.
- `attempt` (int32 | None) — The total number of attempts, or submissions.
- `original_score` (float64 | None) — Score on the first attempt.
- `original_possible` (float64 | None) — Possible points on the first attempt.
- `original_mastery` (bool | None) — Boolean indicating whether user achieved mastery.
- `assessed_at` (datetime | None) — Time when answer was assessed.
- `submitted_at` (datetime | None) — Time when answer was submitted.
- `id` (int64) — The unique identifier for a learning outcome question result record.
- `percent` (float64 | None) — Score's percent of maximum points possible for outcome, scaled to reflect any custom mastery levels that differ from the learning outcome.
- `title` (bounded_str | None) — Title for identifying the question result.
