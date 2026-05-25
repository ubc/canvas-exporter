# master_courses_migration_results

Stores results for individual associated courses for a blueprint sync event.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a master courses migration result record.
- `state` (master_courses_migration_results__state) — The state of the import into the associated course ( failed , completed or queued ).
  - values: `failed`, `completed`, `queued`
- `child_subscription_id` (master_courses_child_subscriptions) — The ID of a relevant associated course subscription record.
- `master_migration_id` (master_courses_master_migrations) — The ID of a relevant blueprint migration record (sync event).
- `content_migration_id` (content_migrations) — The ID of a relevant import record on the associated course.
- `import_type` (master_courses_migration_results__import_type) — Whether the blueprint export was for the entire course ( full ) or a partial ( selective ).
  - values: `full`, `selective`
- `results` (json | None) — Relevant results of the import (e.g. items that were not synced because they were modified by the associated course).
