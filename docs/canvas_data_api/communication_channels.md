# communication_channels

Channels through which a user receives Canvas notifications. Examples include an email address, a phone number, a mobile device token for push notifications, etc.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a user communication channel record.
- `path` (Annotated[str, MaxLength(255)]) — The address of the communication channel e.g. an email address or a phone number.
- `path_type` (Annotated[str, MaxLength(255)]) — The type of communication channel being described. This field determines the type of value seen in address .
  - values: `email`, `push`, `slack`, `sms`, `twitter`
- `pseudonym_id` (pseudonyms | None) — The unique ID of a user's pseudonym record.
- `bounce_count` (int32 | None) — The number of times a communication channel has bounced when trying to deliver messages.
- `confirmation_code_expires_at` (datetime | None) — The date-time when the issued confirmation code will expire.
- `confirmation_sent_count` (int32) — The number of confirmations sent for the channel.
- `user_id` (users) — The unique ID of a user.
- `created_at` (datetime) — Timestamp of when a communication_channels record was created.
- `updated_at` (datetime) — Timestamp of when a communication_channels record was updated.
- `workflow_state` (communication_channels__workflow_state) — Current state of the communication channel.
  - values: `unconfirmed`, `active`, `retired`
- `position` (int32 | None) — The position of this communication channel relative to the user's other channels when they are ordered.
