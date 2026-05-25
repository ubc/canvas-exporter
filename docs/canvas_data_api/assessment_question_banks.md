# assessment_question_banks

Stores data about question banks. Question Banks are a place to house questions that can be added to quizzes across courses or accounts.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for the question bank.
- `deleted_at` (datetime | None) — The time the question bank was deleted. If the question bank has not been deleted the value will be NULL.
- `created_at` (datetime) — The time the question bank was created.
- `updated_at` (datetime) — The time the question bank was last updated.
- `workflow_state` (assessment_question_banks__workflow_state) — Life-cycle state for the question bank.
  - values: `active`, `deleted`
- `context_id` (None | accounts | courses) — The unique identifier for the question bank's context (account or course).
- `context_type` (assessment_question_banks__context_type | None) — The type of context the question bank is associated with.
  - values: `Account`, `Course`
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported this question bank.
- `title` (bounded_str | None) — The title for the question bank.
