# accounts

Stores data about account objects in the Canvas system. Accounts are most often used to represent a hierarchy of colleges, schools, departments, campuses.

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)] | None) — The display name of the account.
- `id` (int64) — The ID of the Account object.
- `deleted_at` (datetime | None) — Timestamp of when the account was deleted. Will only ever be NULL for end customers.
- `parent_account_id` (accounts | None) — The account's parent ID, or NULL if this is the root account.
- `current_sis_batch_id` (int64 | None) — The ID of the currently processing SIS (Student Information System) batch (if submitted via UI, not API).
- `storage_quota` (int64 | None) — The storage quote for the account, in megabytes.
- `default_storage_quota` (int64 | None) — The storage quota for children accounts in megabytes, if not otherwise specified.
- `default_locale` (Annotated[str, MaxLength(255)] | None) — Language for the account.
- `default_user_storage_quota` (int64 | None) — The default storage quota for users in the account in megabytes, if not otherwise specified.
- `default_group_storage_quota` (int64 | None) — The storage quota for a group in the account in megabytes, if not otherwise specified.
- `integration_id` (Annotated[str, MaxLength(255)] | None) — The account's identifier in the Student Information System.
- `lti_context_id` (Annotated[str, MaxLength(255)] | None) — UUID of the Canvas context in LTI standard. Secondary ID for this context, could be used in API to identify resource as well.
- `consortium_parent_account_id` (int64 | None) — The root account of the consortium account, if this root account is part of a consortium.
- `course_template_id` (int64 | None) — The course selected as a template for new courses created in this account. 0 if a template should not be used, nor inherited.
- `created_at` (datetime) — Timestamp of when the account was created.
- `updated_at` (datetime) — Timestamp of when the account was updated.
- `workflow_state` (accounts__workflow_state) — Life-cycle state for account.
  - values: `active`, `deleted`, `suspended`
- `default_time_zone` (Annotated[str, MaxLength(255)] | None) — The default time zone of the account. Allowed time zones are IANA time zones arrow-up-right or friendlier Ruby on Rails time zones arrow-up-right .
- `uuid` (Annotated[str, MaxLength(255)] | None) — The UUID of the account.
- `sis_source_id` (Annotated[str, MaxLength(255)] | None) — Correlated id for the record for this course in the SIS system (assuming SIS integration is configured)
