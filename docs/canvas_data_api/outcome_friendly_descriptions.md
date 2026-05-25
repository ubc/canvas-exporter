# outcome_friendly_descriptions

Outcome friendly descriptions provide user-friendly descriptions for learning outcomes within a context.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for an outcome friendly description record.
- `context_type` (outcome_friendly_descriptions__context_type) — The type of the object represented by context_id.
  - values: `Account`, `Course`
- `context_id` (int64) — The unique identifier for the context of the outcome friendly description.
- `workflow_state` (outcome_friendly_descriptions__workflow_state) — Workflow status of the outcome friendly description.
  - values: `active`, `deleted`
- `description` (bounded_str) — The friendly description text for the learning outcome.
- `created_at` (datetime) — Timestamp of when an outcome_friendly_descriptions record was created.
- `updated_at` (datetime) — Timestamp of when an outcome_friendly_descriptions record was updated.
- `learning_outcome_id` (learning_outcomes) — The ID of the learning outcome this description is associated with.
