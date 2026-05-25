# enrollment_terms

Stores enrollment term records that describe the term or semester associated with courses (e.g. Fall 2013). Use the dates in this table as a proxy for the course start/end dates if the start_at and end_at fields in the courses table are NULL.

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)] | None) — The name of the term.
- `id` (int64) — The unique identifier for the enrollment term.
- `integration_id` (Annotated[str, MaxLength(255)] | None) — The ID of the enrollment term in the external tools or SIS, this ID usually gets populated via API or SIS import.
- `created_at` (datetime) — Timestamp of when the enrollment term was created.
- `updated_at` (datetime) — Timestamp of when the enrollment term was last updated.
- `workflow_state` (enrollment_terms__workflow_state) — Life-cycle state for the term.
  - values: `active`, `deleted`
- `sis_batch_id` (sis_batches | None) — The unique identifier for the SIS import. This field is only included if the user has permission to manage SIS information.
- `start_at` (datetime | None) — The datetime of the start of the term. Set up by the administrator. Enrollment term dates, course dates, and course section dates flow together in all aspects of Canvas; various dates allow different users to participate in the course. The hierarchy of dates are: course section dates override course dates, course dates override term dates.
- `end_at` (datetime | None) — The datetime of the end of the term. Set up by the administrator.
- `sis_source_id` (Annotated[str, MaxLength(255)] | None) — The SIS ID of the term. Only included if the user has permission to view SIS information.
- `term_code` (Annotated[str, MaxLength(255)] | None) — Enrollment term code as viewed in the UI.
- `grading_period_group_id` (grading_period_groups | None) — Identifies the grading period group.
