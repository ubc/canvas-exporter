# outcome_proficiencies

Outcome proficiencies, or learning mastery proficiency ratings, define a set of ratings, which together create a point scale and a mastery level.

**PK:** `id`

## Columns

- `created_at` (datetime) — Timestamp of when an outcome_proficiencies record was created.
- `updated_at` (datetime) — Timestamp of when an outcome_proficiencies record was updated.
- `workflow_state` (outcome_proficiencies__workflow_state) — Workflow status of the outcome_proficiency. Defaults to active .
  - values: `active`, `deleted`
- `context_id` (accounts | courses) — The unique identifier for the context (account or course) of the outcome proficiency.
- `context_type` (outcome_proficiencies__context_type) — The type of the object represented by context_id.
  - values: `Account`, `Course`
- `id` (int64) — The unique identifier for an outcome proficiency record.
