# enrollment_dates_overrides

Supports allowing certain roles to have access to a term outside of term date boundaries.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for an enrollment date override record.
- `created_at` (datetime) — Timestamp of when a enrollment_dates_overrides record was created.
- `updated_at` (datetime) — Timestamp of when an enrollment_dates_overrides record was updated.
- `context_id` (accounts) — The unique ID of main Canvas account, always a root account ID in this table.
- `context_type` (enrollment_dates_overrides__context_type | None) — The type of the object represented by context_id.
  - values: `Account`
- `start_at` (datetime | None) — The start time of the enrollment.
- `end_at` (datetime | None) — The end datetime for the enrollment date override, if applicable.
- `enrollment_term_id` (enrollment_terms | None) — The unique identifier for the enrollment term.
- `enrollment_type` (enrollment_dates_overrides__enrollment_type | None) — The enrollment type. One of StudentEnrollment, TeacherEnrollment, TaEnrollment, DesignerEnrollment, ObserverEnrollment.
  - values: `DesignerEnrollment`, `StudentEnrollment`, `TaEnrollment`, `TeacherEnrollment`
