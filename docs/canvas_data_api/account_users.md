# account_users

Join table for accounts, users and roles. Contains users' roles within an account (this table includes the account admins).

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for the users account association record.
- `user_id` (users) — The unique ID of a user.
- `created_at` (datetime) — Timestamp of when an account_users record was created.
- `updated_at` (datetime) — Timestamp of when an account_users record was updated.
- `workflow_state` (account_users__workflow_state) — The current state of the account user record.
  - values: `active`, `deleted`
- `account_id` (accounts) — The unique ID of an account.
- `role_id` (roles) — The unique ID of a role.
