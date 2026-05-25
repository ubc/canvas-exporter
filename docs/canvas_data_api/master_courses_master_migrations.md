# master_courses_master_migrations

Represents a blueprint course sync event.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a master courses master migrations record.
- `comment` (bounded_str | None) — An optional message to be displayed with the sync event.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime) — Timestamp showing when a master_courses_master_migrations record was created.
- `updated_at` (datetime) — Timestamp showing when a master_courses_master_migrations record was updated.
- `workflow_state` (master_courses_master_migrations__workflow_state) — Current state of the sync event.
  - values: `completed`, `created`, `exporting`, `exports_failed`, `imports_failed`, `imports_queued`, `queued`
- `migration_settings` (json | None) — Optional settings for the sync event (such as whether to include course settings).
- `export_results` (json | None) — Record of which associated courses received full exports and which ones received partial (selective) ones.
- `exports_started_at` (datetime | None) — Timestamp showing when exports started being generated from the blueprint course.
- `imports_queued_at` (datetime | None) — Timestamp showing when imports started being queued into the associated courses.
- `imports_completed_at` (datetime | None) — Timestamp showing when all imports into associated courses completed.
- `send_notification` (bool) — Whether to generate notifications around the sync event.
- `master_template_id` (master_courses_master_templates) — The ID of a template that belongs to the blueprint course.
