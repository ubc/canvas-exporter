# content_shares

Provides a link to a content export from a sender to a receiver. The receiver can use this link to import the content export into any of their courses.

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)]) — Name of the content item being shared.
- `id` (int64) — The unique identifier of a content share.
- `type` (content_shares__type) — Type of content share.
  - values: `SentContentShare`, `ReceivedContentShare`
- `user_id` (users) — The ID of the user who owns the content share.
- `created_at` (datetime) — Timestamp showing when a content_share record was created.
- `updated_at` (datetime) — Timestamp showing when a content_share record was updated.
- `content_export_id` (content_exports) — The ID of the ContentExport containing the content of the share.
- `sender_id` (users | None) — The ID of the user who sent the content share. Only populated for ReceivedContentShare.
- `read_state` (content_shares__read_state) — State of the content shared.
  - values: `read`, `unread`
