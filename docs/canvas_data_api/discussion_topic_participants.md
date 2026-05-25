# discussion_topic_participants

Links discussion topics to the users who have posted in them. If a user has posted to a discussion topic, there will be a row in this table.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a discussion topic participants record.
- `user_id` (users) — The unique ID of a user.
- `workflow_state` (discussion_topic_participants__workflow_state) — Current state of the record.
  - values: `read`, `unread`
- `subscribed` (bool | None) — Flag indicating that user is subscribed to discussion and will receive notifications for new comments.
- `unread_entry_count` (int32) — The count of discussion entries that this user has not yet read.
- `discussion_topic_id` (discussion_topics) — The unique identifier of a discussion topic record.
