# conversations

Conversation threads from the Canvas Inbox.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a conversations record. Links to conversation_messages.conversation_id .
- `updated_at` (datetime | None) — Timestamp of when a conversations record was updated.
- `context_id` (None | accounts | courses | groups) — The unique identifier for the conversations's context (account, course, user). ID associated with the context_type .
- `context_type` (conversations__context_type | None) — The type of the object represented by context_id.
  - values: `Course`, `Group`, `Account`
- `has_attachments` (bool) — If the conversation has attachments.
- `has_media_objects` (bool) — If the conversation has media objects associated.
- `subject` (Annotated[str, MaxLength(255)] | None) — The subject line of the conversation.
- `tags` (bounded_str | None) — Tags used to identify multiple contexts such as course, group, etc. Contains a comma-delimited list of IDs of the course or group if the conversation is associated with a course or group. The format of the values are course_12345 or group_12345 .
