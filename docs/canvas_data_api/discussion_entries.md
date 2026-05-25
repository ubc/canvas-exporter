# discussion_entries

Stores attributes for discussion entries. Discussion entries are replies in a discussion topic.

**PK:** `id`

## Columns

- `message` (bounded_str | None) — The content of the entry. Contains html tags.
- `id` (int64) — The unique identifier for the entry.
- `attachment_id` (attachments | None) — Representation of the attachment for the entry, if any. Present only if there is an attachment.
- `deleted_at` (datetime | None) — Timestamp when the discussion entry was deleted.
- `user_id` (users | None) — The unique identifier for the author of the entry.
- `created_at` (datetime) — The creation time of the entry.
- `updated_at` (datetime) — The updated time of the entry, in ISO8601 format.
- `workflow_state` (discussion_entries__workflow_state | None) — Life-cycle state for the discussion message.
  - values: `active`, `deleted`
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported the entry.
- `discussion_topic_id` (discussion_topics | None) — The ID of the discussion topic that this entry is part of.
- `parent_id` (discussion_entries | None) — The parent discussion entry ID of this discussion entry. Has a value if the entry is a reply to another entry.
- `editor_id` (users | None) — The unique user ID of the person to last edit the entry, if different than user_id.
- `root_entry_id` (discussion_entries | None) — The root discussion entry ID that this entry is a part of. Has a value if the entry is a reply to another entry.
- `depth` (int32 | None) — Reply depth for this entry.
- `rating_count` (int32 | None) — Rating count is the amount of people who have submitted a rating on a given discussion with the only rating being "like".
- `rating_sum` (int32 | None) — The rating sum is the sum of the ratings which occurred.
