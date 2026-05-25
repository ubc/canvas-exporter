# learning_outcome_groups

Learning outcome groups organize outcomes hierarchically within a context, such as an account, course or the global context. This table contains dimensions for learning outcome groups.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a learning outcome group record.
- `created_at` (datetime) — Timestamp of when a learning_outcome_groups record was created.
- `updated_at` (datetime) — Timestamp of when a learning_outcome_groups record was updated.
- `workflow_state` (learning_outcome_groups__workflow_state) — Workflow status of the learning outcome.
  - values: `active`, `deleted`
- `context_id` (None | accounts | courses) — The unique identifier for the learning_outcome_groups's context (account, course).
- `context_type` (learning_outcome_groups__context_type | None) — The type of the object represented by context_id.
  - values: `Account`, `Course`, `College`, `Department`
- `migration_id` (Annotated[str, MaxLength(255)] | None) — A GUID used to resolve outcomes during import and migration.
- `learning_outcome_group_id` (learning_outcome_groups | None) — ID associated with the parent of this group (NULL if it does not have parent). Refers to a learning_outcome_group record.
- `root_learning_outcome_group_id` (learning_outcome_groups | None) — ID associated with the root group in the group hierarchy (NULL if it is the root). Refers to a learning_outcome_group record.
- `vendor_guid` (Annotated[str, MaxLength(255)] | None) — A custom GUID for the learning standard.
- `outcome_import_id` (outcome_imports | None) — Foreign key to the outcome import associated with this outcome group, if this group was imported.
- `source_outcome_group_id` (learning_outcome_groups | None) — Foreign key to the learning outcome group that the group was copied from.
- `description` (bounded_str | None) — Description of the learning outcome group.
- `title` (Annotated[str, MaxLength(255)]) — Title of the learning outcome group.
