# conversation_messages

The messages that belong to a certain Conversation, these are in the Inbox .

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a conversation message record.
- `created_at` (datetime | None) — Timestamp of when a conversation_messages record was created.
- `context_id` (accounts | None) — The unique identifier for the context of conversation_messages (account, course, user).
- `context_type` (conversation_messages__context_type | None) — The type of the object represented by context_id , typically Course or Account or User .
  - values: `Account`
- `conversation_id` (conversations | None) — The unique identifier for the conversation.
- `author_id` (users | None) — User ID of the author of the message.
- `generated` (bool | None) — This attribute is true if the system generated this message (e.g. "John was added to this conversation").
- `forwarded_message_ids` (bounded_str | None) — The IDs of any messages that were created as a forward of the current message.
- `media_comment_id` (Annotated[str, MaxLength(255)] | None) — Media comment ID of an audio of video file to be associated with this message.
- `media_comment_type` (conversation_messages__media_comment_type | None) — Type of the associated media file.
  - values: `audio`, `audio/*`, `video`, `video/*`, `audio/aac`, `audio/amr`, `audio/flac`, `audio/mp4`, `audio/mpeg`, `audio/ogg`, `audio/vnd.dlna.adts`, `audio/wav`, `audio/webm`, `audio/x-m4a`, `audio/x-ms-wma`, `audio/x-wav`, `video/3gpp`, `video/avi`, `video/mp4`, `video/mpeg`, `video/ogg`, `video/quicktime`, `video/webm`, `video/x-m4v`, `video/x-matroska`, `video/x-ms-asf`, `video/x-ms-wmv`, `video/x-msvideo`
- `asset_id` (submissions | None) — The ID of an attached asset, such as a submission.
- `asset_type` (conversation_messages__asset_type | None) — The type of an attached asset.
  - values: `Submission`
- `attachment_ids` (bounded_str | None) — Comma-separated list of attachments ids. These must be files that have been previously uploaded to the sender's "conversation attachments" folder.
- `has_attachments` (bool | None) — True if the message has attachments.
- `has_media_objects` (bool | None) — True if the message has media objects.
- `body` (bounded_str | None) — The HTML content of the message.
