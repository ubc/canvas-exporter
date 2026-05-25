# attachment_associations

Links user files to an assignment to allow grader to see the student's submission.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of an attachment associations record.
- `attachment_id` (attachments | None) — The unique identifier of an attachment record.
- `context_id` (None | conversation_messages | submissions | courses | groups) — The unique identifier of the context of this attachment association.
- `context_type` (attachment_associations__context_type | None) — The type of the object represented by context_id .
  - values: `ConversationMessage`, `Submission`, `Course`, `Group`
