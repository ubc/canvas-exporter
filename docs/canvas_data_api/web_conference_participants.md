# web_conference_participants

Links users to conferences they are invited to join.

**PK:** `id`

## Columns

- `id` (int64) — The ID of the web conference participant.
- `web_conference_id` (web_conferences | None) — Foreign key to the web_conferences page.
- `user_id` (users | None) — Identifies the user who is the conference participant.
- `created_at` (datetime) — Timestamp when record was created.
- `updated_at` (datetime) — Timestamp when record was updated.
- `participation_type` (web_conference_participants__participation_type | None) — Type of participation e.g.: invitee or attendee.
  - values: `attendee`, `initiator`, `invitee`
