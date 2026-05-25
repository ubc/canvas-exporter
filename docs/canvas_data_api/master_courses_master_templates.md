# master_courses_master_templates

Stores blueprint course specific data and links a course with all other blueprint models.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a master courses template record.
- `course_id` (courses) — The ID of a blueprint course record.
- `created_at` (datetime) — Timestamp showing when a master_courses_templates record was created.
- `updated_at` (datetime) — Timestamp showing when a master_courses_templates record was updated.
- `workflow_state` (master_courses_master_templates__workflow_state | None) — Whether the template is active or if it has been deleted (i.e. the course has been unset as a blueprint).
  - values: `active`, `deleted`
- `full_course` (bool) — Whether all blueprint content in the course should be synced (always true for the time being).
- `active_migration_id` (master_courses_master_migrations | None) — The ID of a last migration to be run (used to ensure only one is running at a time).
- `default_restrictions` (json | None) — The default locked status for all blueprint course content (unless using restrictions by type).
- `use_default_restrictions_by_type` (bool) — Whether to use default_restrictions_by_type to determine content locked status.
- `default_restrictions_by_type` (json | None) — The default locked status for all blueprint course content depending on the type of content (unless not using restrictions by type).
