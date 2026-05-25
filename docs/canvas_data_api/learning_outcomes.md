# learning_outcomes

Learning outcomes are measurable statements that express student knowledge or a student skill. This table contains dimensions for learning outcomes.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a learning outcome record.
- `display_name` (Annotated[str, MaxLength(255)] | None) — Optional friendly name for reporting.
- `context_code` (Annotated[str, MaxLength(255)] | None) — Alternate specification of learning outcome context as single string. Combination of context_type and context_id (e.g. course_34416 ).
- `created_at` (datetime) — Timestamp of when a learning_outcomes record was created.
- `updated_at` (datetime) — Timestamp of when a learning_outcomes record was updated.
- `workflow_state` (learning_outcomes__workflow_state) — Workflow status of the learning outcome.
  - values: `active`, `deleted`, `retired`
- `context_id` (None | accounts | courses) — The unique identifier for the context of learning_outcomes (account, course, user), may be NULL for global outcomes.
- `context_type` (learning_outcomes__context_type | None) — The type of the object represented by context_id .
  - values: `Account`, `Course`
- `migration_id` (Annotated[str, MaxLength(255)] | None) — A GUID used to resolve outcomes during import and migration.
- `vendor_guid` (Annotated[str, MaxLength(255)] | None) — A custom GUID for the learning standard.
- `outcome_import_id` (outcome_imports | None) — Foreign key to the outcome import associated with this outcome, if this outcome was imported.
- `calculation_method` (learning_outcomes__calculation_method | None) — The method used to calculate student score.
  - values: `decaying_average`, `average`, `highest`, `latest`, `n_mastery`, `weighted_average`, `standard_decaying_average`
- `calculation_int` (int16 | None) — Defines the variable value used by the calculation_method. included only if calculation_method uses it.
- `short_description` (Annotated[str, MaxLength(255)]) — Title of the outcome.
- `description` (bounded_str | None) — Description of the outcome.
- `data` (json | None) — YAML data specifying the scoring method and rubric criteria for this outcome.
