# conversation_participants

The participants in a Conversation.

**PK:** `id`

## Columns

- `user_id` (users) — The unique ID of a user.
- `updated_at` (datetime | None) — Timestamp of when a conversation_participants record was updated.
- `workflow_state` (conversation_participants__workflow_state) — The workflow state of the message.
  - values: `read`, `unread`, `archived`, `deleted`
- `has_attachments` (bool) — If the conversation has attachments.
- `has_media_objects` (bool) — If the conversation has media objects associated.
- `last_message_at` (datetime | None) — The timestamp of the latest message.
- `subscribed` (bool | None) — Indicates whether the current user is subscribed to the conversation.
- `message_count` (int32 | None) — The number of messages in the conversation.
- `label` (Annotated[str, MaxLength(255)] | None) — Any label applied to the conversation, such as starred .
- `id` (int64) — The unique identifier for a conversation message participants record.
- `tags` (bounded_str | None) — Tags used to identify multiple contexts such as course, group, etc.
