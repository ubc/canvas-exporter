# content_migrations

Saves data about what and when was added to a course through a course copy or import.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a content migration record.
- `attachment_id` (attachments | None) — The unique ID of the package being imported.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime) — Timestamp showing when a content_migrations record was created.
- `updated_at` (datetime) — Timestamp of when a content_migrations record was updated.
- `workflow_state` (content_migrations__workflow_state) — Current state of the content migration.
  - values: `created`, `exported`, `exporting`, `failed`, `imported`, `importing`, `pre_process_error`, `pre_processed`, `pre_processing`, `queued`
- `context_id` (courses | accounts | groups | users) — The unique identifier of a content_migrations context.
- `context_type` (content_migrations__context_type | None) — The type of the object represented by context_id .
  - values: `Course`, `Account`, `Group`, `User`
- `overview_attachment_id` (attachments | None) — The unique ID of the packages overview.json file.
- `exported_attachment_id` (attachments | None) — The unique ID of the resulting exported package.
- `source_course_id` (courses | None) — The course to copy from for a course copy migration (required if doing course copy).
- `migration_type` (Annotated[str, MaxLength(255)] | None) — The type of the migration. Use the Migrator endpoint to see all available migrators. Examples include: academic_benchmark_importer , angel_exporter , blackboard_exporter , canvas_cartridge_importer , common_cartridge_importer , course_copy_importer , d2l_exporter , master_course_import , moodle_converter , qti_converter , webct_scraper , zip_file_importer , context_external_tool_1234 .
- `child_subscription_id` (master_courses_child_subscriptions | None) — The unique ID of the master_courses_child_subscription record indicating a blueprint association.
- `migration_settings` (json | None) — Ruby hash of settings that determine what data will get imported for this migration.
- `started_at` (datetime | None) — Timestamp showing when a content migration started.
- `finished_at` (datetime | None) — Timestamp showing when a content migration finished.
- `progress` (float64 | None) — Current migration progress. 100 indicates done at 100%.
