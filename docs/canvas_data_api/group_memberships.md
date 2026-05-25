# group_memberships

A join table of users and groups. Like enrollments, but for groups instead of courses.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a group membership record.
- `user_id` (users) — The ID of the user object to which the membership belongs.
- `created_at` (datetime) — Timestamp of when a group_memberships record was created.
- `updated_at` (datetime) — Timestamp of when a group_memberships record was updated.
- `workflow_state` (group_memberships__workflow_state) — The current state of the membership.
  - values: `accepted`, `deleted`, `invited`, `rejected`, `requested`
- `sis_batch_id` (sis_batches | None) — The ID of the SIS import if created through SIS. Only included if the user has permission to manage SIS information.
- `group_id` (groups) — The ID of the group object to which the membership belongs.
- `moderator` (bool | None) — Whether or not the user is a moderator of the group (the must also be an active member of the group to moderate).
- `uuid` (Annotated[str, MaxLength(255)]) — UUID for a membership record.
