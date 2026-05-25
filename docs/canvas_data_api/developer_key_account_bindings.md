# developer_key_account_bindings

Joins the accounts table to developer_keys. Describes if the associated developer key is "on" or "off" for the associated account.

**PK:** `id`

## Columns

- `account_id` (accounts) — Points to the account associated with the course. Could be Canvas root account or sub-account ID.
- `created_at` (datetime) — Timestamp of when a developer_key_account_bindings record was created.
- `updated_at` (datetime) — Timestamp of when a developer_key_account_bindings record was updated.
- `workflow_state` (developer_key_account_bindings__workflow_state) — The workflow state of the binding.
  - values: `on`, `allow`, `off`, `deleted`
- `developer_key_id` (developer_keys) — The ID of the associated developer key.
- `id` (int64) — The unique identifier for a developer key and account association record.
