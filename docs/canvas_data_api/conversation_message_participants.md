# conversation_message_participants

The participants in a certain message in a Conversation.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a conversation recipients record.
- `deleted_at` (datetime | None) — Timestamp when this record was deleted. If the record has not been deleted the value will be NULL.
- `user_id` (users | None) — The unique ID of a user.
- `workflow_state` (conversation_message_participants__workflow_state | None) — The workflow state of the conversation participants.
  - values: `active`, `deleted`
- `conversation_message_id` (conversation_messages | None) — Identifies the messages dataset for the associated message.
- `conversation_participant_id` (conversation_participants | None) — Identifies the conversations dataset for the associated conversation.
- `tags` (bounded_str | None) — Tags used to identify multiple contexts such as course, group, etc.
