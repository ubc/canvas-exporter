# assignment_groups

Stores rules associated with an assignment group.

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)] | None) — The name of the assignment group.
- `id` (int64) — The ID of the assignment group.
- `created_at` (datetime) — The time when the assignment group was created.
- `updated_at` (datetime) — The time when the assignment group was updated.
- `workflow_state` (assignment_groups__workflow_state) — Life-cycle state for the assignment group.
  - values: `available`, `deleted`, `active`
- `context_id` (courses) — The unique identifier for the assignments group context (course).
- `context_type` (assignment_groups__context_type) — The type of object represented by context_id .
  - values: `Course`
- `default_assignment_name` (Annotated[str, MaxLength(255)] | None) — The default title for an assignment when it is created in this assignment group.
- `group_weight` (float64 | None) — The weight of the assignment group.
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported this assignment group.
- `sis_source_id` (Annotated[str, MaxLength(255)] | None) — The Student Information System source ID of the assignment group.
- `position` (int32 | None) — The position of the assignment group.
- `rules` (Annotated[ assignment_groups__rules , YamlStringToJsonObject()] | None) — Assignment group rules.
