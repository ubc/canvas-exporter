# pseudonyms

This table stores user pseudonyms. Pseudonyms are login profiles associated with users. Contains user / account relationship (may contain multiple records per user_id if that user_id is associated with multiple accounts); note: not all users can be found in the pseudonyms table.

**PK:** `id`

## Columns

- `id` (int64) — Primary key for this pseudonym in the the Canvas database.
- `deleted_at` (datetime | None) — Timestamp when the pseudonym was deleted (NULL if the pseudonym is still active).
- `integration_id` (Annotated[str, MaxLength(255)] | None) — The integration_id associated with the user.
- `user_id` (users) — Id for the user associated with this pseudonym.
- `created_at` (datetime) — Timestamp when this pseudonym was created in Canvas.
- `updated_at` (datetime) — Timestamp when this pseudonym was last updated in Canvas.
- `workflow_state` (pseudonyms__workflow_state) — Life-cycle state for the pseudonym.
  - values: `active`, `deleted`, `suspended`
- `account_id` (accounts) — Identifies the account associated with this pseudonym. Typically root account ID unless account user belongs to trust/consortium based Canvas accounts.
- `sis_batch_id` (sis_batches | None) — The ID of the SIS import.
- `unique_id` (Annotated[str, MaxLength(255)]) — The unique login ID for the user. This is what the user uses to log in to Canvas.
- `login_count` (int32) — The count of all user logins.
- `failed_login_count` (int32) — Only applies to accounts that use Canvas authentication settings.
- `last_request_at` (datetime | None) — Timestamp of when the user last logged in with this pseudonym.
- `last_login_at` (datetime | None) — Timestamp of last time a user logged in with this pseudonym.
- `current_login_at` (datetime | None) — Timestamp of when the user logged in.
- `last_login_ip` (Annotated[str, MaxLength(255)] | None) — IP address recorded the last time a user logged in with this pseudonym.
- `current_login_ip` (Annotated[str, MaxLength(255)] | None) — IP address of user's previous login id, this value could be the same as last_login_ip.
- `sis_user_id` (Annotated[str, MaxLength(255)] | None) — The SIS ID associated with the user.
- `authentication_provider_id` (authentication_providers | None) — The authentication provider this login is associated with. This can be the integer ID of the provider, or the type of the provider (in which case, it will find the first matching provider).
- `position` (int32 | None) — Position of user's login credentials.
- `is_inst_id` (bool | None) — Whether this pseudonym belongs to a Canvas Identity (Inst ID) user. Helps filter out non-Canvas login records.
