# favorites

A record of items that a user has favorited, such as a Course. This affects how items are displayed in places like the Dashboard.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a favorite record.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime) — Timestamp of when a favorites record was created.
- `updated_at` (datetime) — Timestamp of when a favorites record was updated.
- `context_id` (None | courses | groups) — The unique identifier for the favorites's context (account, course, user).
- `context_type` (favorites__context_type | None) — The type of the object represented by context_id , typically Course or Account or User .
  - values: `Course`, `Group`
