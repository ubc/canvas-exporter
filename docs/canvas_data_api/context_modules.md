# context_modules

Modules in Canvas. A place to link items so that students can proceed through course content in order.

**PK:** `id`

## Columns

- `name` (bounded_str | None) — The name of the module that shows up in the UI.
- `id` (int64) — The unique identifier of a module record.
- `deleted_at` (datetime | None) — Timestamp showing when this record was deleted. If the record has not been deleted, the value will be NULL.
- `created_at` (datetime) — Timestamp showing when a context_modules record was created.
- `updated_at` (datetime) — Timestamp showing when a context_modules record was updated.
- `workflow_state` (context_modules__workflow_state) — Current state of the record.
  - values: `active`, `deleted`, `unpublished`
- `unlock_at` (datetime | None) — Module can be locked until this date.
- `context_id` (courses) — The unique identifier for the context of context_modules ( courses . id if context_type is Course ).
- `context_type` (context_modules__context_type) — The type of the object represented by context_id.
  - values: `Course`
- `migration_id` (Annotated[str, MaxLength(255)] | None) — An identifier used by the Blueprint system to match with the blueprint content.
- `prerequisites` (json | None) — An object indicating which module(s) must be completed before accessing this one. Has value if course module has prerequisites; field contains ids (context_modules.id), type and name of prerequisites.
- `completion_requirements` (json | None) — An object indicating the requirements to complete this module. Contains ids and types (the action required). Requirements can be "must_mark_done" , "must_view", or "must_contribute".
- `require_sequential_progress` (bool | None) — Indicates whether requirements must be completed in sequential order.
- `completion_events` (bounded_str | None) — Events that can trigger module completion in CSV format: publish_final_grade.
- `requirement_count` (int32 | None) — The number of requirements to be completed before marking module as complete: can be 1 or NULL for all.
- `position` (int32 | None) — Where the module should fall in the list of modules.
