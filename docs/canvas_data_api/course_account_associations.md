# course_account_associations

An explicit place to keep track of all the the accounts in the account hierarchy that a course belongs to.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a course account association record.
- `course_id` (courses) — Identifies the course.
- `created_at` (datetime) — Timestamp of when the record was created.
- `updated_at` (datetime) — Timestamp of when the record was updated.
- `account_id` (accounts) — Identifies the accounts dataset. Points to the account associated with the course. Could be Canvas root account or sub-account ID.
- `course_section_id` (course_sections | None) — Identifies the course section.
- `depth` (int32) — How many steps in the account chain are between the courses' direct account ( course . account_id ) and the account_id of the association.
