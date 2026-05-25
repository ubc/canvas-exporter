# enrollment_states

Stores the state of an enrollment.

**PK:** `enrollment_id`

## Columns

- `updated_at` (datetime | None) — Timestamp of when an enrollment_states record was updated.
- `state_is_current` (bool) — Indicates if the enrollment state is current or needs recalculation.
- `state_started_at` (datetime | None) — Indicates the date that the enrollment state should take effect.
- `state_valid_until` (datetime | None) — Indicates the date that the enrollment state becomes stale.
- `restricted_access` (bool) — Indicates if the enrollment is allowed to view the course.
- `access_is_current` (bool) — Indicates if the state is within the start and valid until bounds.
- `enrollment_id` (int64) — The ID of the enrollment.
- `state` (enrollment_states__state | None) — State of the user enrollment.
  - values: `active`, `invited`, `creation_pending`, `deleted`, `rejected`, `completed`, `inactive`, `current_and_invited`, `current_and_future`, `current_and_concluded`, `pending_active`, `pending_invited`
