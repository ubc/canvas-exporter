# content_participations

Stores data related to students submission updates or feedback. Examples include new grade, new excused status, or new score.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a content participation record.
- `user_id` (users) — The unique ID of a user.
- `workflow_state` (content_participations__workflow_state) — Current state of the record.
  - values: `read`, `unread`
- `content_id` (submissions) — The unique identifier of a content record.
- `content_type` (content_participations__content_type) — The type of the object represented by content_id .
  - values: `Submission`
