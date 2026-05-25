# outcome_calculation_methods

Outcome calculation methods define how outcome scores are calculated for a context (account or course).

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for an outcome calculation method record.
- `context_type` (outcome_calculation_methods__context_type) — The type of the object represented by context_id.
  - values: `Account`, `Course`
- `context_id` (int64) — The unique identifier for the context of the outcome calculation method.
- `calculation_int` (int16 | None) — An integer parameter used in certain calculation methods.
- `calculation_method` (learning_outcomes__calculation_method) — The method used to calculate the outcome score.
- `workflow_state` (outcome_calculation_methods__workflow_state) — Workflow status of the outcome calculation method.
  - values: `active`, `deleted`
- `created_at` (datetime) — Timestamp of when an outcome_calculation_methods record was created.
- `updated_at` (datetime) — Timestamp of when an outcome_calculation_methods record was updated.
