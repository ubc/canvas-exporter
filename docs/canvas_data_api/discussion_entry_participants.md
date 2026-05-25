# discussion_entry_participants

Tracks who has read a particular entry.

**PK:** `id`

## Columns

- `id` (int64) — The Id of the discussion entry participant.
- `user_id` (users) — The ID of the user who participated in this discussion entry.
- `workflow_state` (discussion_entry_participants__workflow_state) — Life-cycle state for the entry record, could be "read" if a participant read a discussion.
  - values: `read`, `unread`
- `forced_read_state` (bool | None) — Allows for users to force a discussion entry to be unread.
- `discussion_entry_id` (discussion_entries) — The ID of the discussion entry that this participant participated in.
- `rating` (int32 | None) — It is a number of 0 or 1 that indicates the rating providing to the linked entry.
