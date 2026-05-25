# grading_standards

Contains data for grading schemes defined for a course or account.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a grading standard record.
- `version` (int32 | None) — Either 1 or 2, as noted in the definition of data .
- `context_code` (Annotated[str, MaxLength(255)] | None) — A value in string form representing the associated context (e.g., course_5 ).
- `user_id` (users | None) — The ID of the user who created this grading standard.
- `created_at` (datetime) — Timestamp of when a grading_standards record was created.
- `updated_at` (datetime) — Timestamp of when a grading_standards record was updated.
- `workflow_state` (grading_standards__workflow_state) — Life-cycle state for the grading standard.
  - values: `active`, `deleted`, `archived`
- `context_id` (accounts | courses) — The ID of the account or course to which this grading standard belongs.
- `context_type` (grading_standards__context_type) — The type of the object represented by context_id , either Account or Course.
  - values: `Account`, `Course`
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The ID of the associated migration, if this grading standard was created via a content migration.
- `title` (Annotated[str, MaxLength(255)] | None) — The name for this grading standard.
- `data` (json | None) — A stringified array representing the content of this grading standard. If the version column is 1, each element is a tuple containing a letter grade and the maximum value for that letter grade. If the version column is 2, each element is a tuple containing a letter grade and the minimum value for that letter grade.
