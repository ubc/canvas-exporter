# user_account_associations

Stores data about user and account relationship, how "close" a user is related to an account.

**PK:** `id`

## Columns

- `id` (int64) — The ID of a record.
- `user_id` (users) — The foreign key for the users dataset.
- `created_at` (datetime) — Timestamp of when the user association with an account was created.
- `updated_at` (datetime) — Timestamp that shows the last time the record was updated.
- `account_id` (accounts) — Identifies the account associated with this user.
- `depth` (int32 | None) — How "close" a user is related to an account. 1 if you have a pseudonym or enrollment in a course in that account. 2 if it's the parent account of a course you're enrolled in, etc.
