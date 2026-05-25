# access_tokens

Stores the access tokens for a user and developer tools. This table in Canvas Data 2 will only share developer tool specific token metadata. All users have an option to create an access token based on their role and level of data access.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for an access token record.
- `developer_key_id` (developer_keys) — The unique identifier of a developer key.
- `user_id` (users | None) — The unique ID of the user the token acts as.
- `real_user_id` (users | None) — If the token was created while masquerading, this is the real user doing the masquerading. Used for auditing.
- `last_used_at` (datetime | None) — Timestamp of last access using this access token.
- `expires_at` (datetime | None) — The expiration date/time for this token. This may be a NULL value.
- `purpose` (Annotated[str, MaxLength(255)] | None) — For user-generated tokens, purpose can be manually set. For app-generated tokens, this should be generated based on the scope defined in the authentication process.
- `created_at` (datetime) — Timestamp of when an access_tokens record was created.
- `updated_at` (datetime) — Timestamp of when an access_tokens record was updated.
- `scopes` (json | None) — A list of scopes that can be applied to access tokens. i.e.: courses.
- `workflow_state` (access_tokens__workflow_state) — The current state of the access token record.
  - values: `active`, `deleted`, `pending`
