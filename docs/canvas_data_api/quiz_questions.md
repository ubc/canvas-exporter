# quiz_questions

This table stores attributes of a question associated with a quiz.

**PK:** `id`

## Columns

- `id` (int64) — The ID of the quiz question.
- `created_at` (datetime | None) — Time when the quiz question was created.
- `updated_at` (datetime | None) — Time when the quiz question was last updated.
- `workflow_state` (quiz_questions__workflow_state | None) — Life-cycle state for the quiz question.
  - values: `active`, `deleted`, `generated`
- `quiz_id` (quizzes | None) — The ID of the Quiz the question belongs to.
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported the quiz question.
- `quiz_group_id` (quiz_groups | None) — Identifies the quiz group.
- `assessment_question_id` (assessment_questions | None) — Identifies the assessment question.
- `assessment_question_version` (int32 | None) — Version of the assessment question associated with the quiz question.
- `position` (int32 | None) — The order in which the question will be retrieved and displayed.
- `question_data` (Annotated[ quiz_questions__question_data , YamlStringToJsonObject()] | None) — Question data.
