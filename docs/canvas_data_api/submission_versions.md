# submission_versions

This table stores information describing previous versions of individual submission objects.

**PK:** `id`

## Columns

- `id` (int64) — The ID of this version object.
- `user_id` (users | None) — The ID of the submitter.
- `context_id` (courses | None) — The ID of the course this submission belongs to.
- `context_type` (submission_versions__context_type | None) — The type of the context object (typically Course ).
  - values: `Course`
- `assignment_id` (assignments | None) — The ID of the associated assignment.
- `version_id` (versions | None) — The ID of the corresponding object in the versions table.
