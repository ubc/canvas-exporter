# users

This table stores attributes for users. Some users are from other Canvas instances ( id column being > 10000000000000). Not all users are displayed in users list on UI.

**PK:** `id`

## Columns

- `deleted_at` (datetime | None) — Timestamp that shows when a user was deleted at.
- `storage_quota` (int64 | None) — The storage quota for the users.
- `lti_context_id` (Annotated[str, MaxLength(255)] | None) — UUID of the Canvas context in LTI standard. secondary ID for this context, could be used in API to identify resource as well.
- `created_at` (datetime) — Timestamp when the user was created in the Canvas system.
- `updated_at` (datetime) — Timestamp that shows the last time the record was updated.
- `workflow_state` (users__workflow_state) — Workflow status indicating the status of the user.
  - values: `creation_pending`, `deleted`, `pending_approval`, `pre_registered`, `registered`
- `sortable_name` (Annotated[str, MaxLength(255)] | None) — The name of the user that is should be used for sorting groups of users, such as in the gradebook. Format: "lastname, firstname".
- `avatar_image_url` (Annotated[str, MaxLength(255)] | None) — If avatars are enabled, this field will be included and contain a url to retrieve the user's avatar.
- `avatar_image_source` (Annotated[str, MaxLength(255)] | None) — The source of a user avatar image.
- `avatar_image_updated_at` (datetime | None) — Timestamp that shows the last time the avatar image was updated.
- `short_name` (Annotated[str, MaxLength(255)] | None) — A short name the user has selected, for use in conversations or other less formal places through the site.
- `last_logged_out` (datetime | None) — The last time the user explicitly logged out of Canvas.
- `pronouns` (bounded_str | None) — stores a list of preferred gender pronouns i.e.: she/her; he/him; they/them.
- `merged_into_user_id` (users | None) — If this user was merged into another one, this is the foreign key to that other user.
- `locale` (Annotated[str, MaxLength(255)] | None) — The user's locale. This is an optional field and may not be entered by the user.
- `name` (Annotated[str, MaxLength(255)] | None) — The name of the user ("firstname lastname" format).
- `id` (int64) — The ID of the user.
- `time_zone` (Annotated[str, MaxLength(255)] | None) — This field is only returned in certain API calls, and will return the IANA time zone name of the user's preferred timezone.
- `uuid` (Annotated[str, MaxLength(255)] | None) — UUID of the user.
- `school_name` (Annotated[str, MaxLength(255)] | None) — Used in Trial Versions of Canvas, the school the user is associated with.
- `school_position` (Annotated[str, MaxLength(255)] | None) — Used in Trial Versions of Canvas, the position the user has at the school. E.g. Admin
- `public` (bool | None) — Used in Trial Versions of Canvas, the type of school the user is associated with.
