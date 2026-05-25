# role_overrides

A customization to the default permissions granted by a role.

**PK:** `id`

## Columns

- `id` (int64) — unique identifier of a role permission.
- `permission` (Annotated[str, MaxLength(255)] | None) — Permission assigned to a role, see the dictionary of permissions keyed by name in Canvas Roles API documentation.
- `created_at` (datetime | None) — Timestamp of when this record was created.
- `updated_at` (datetime | None) — Timestamp of last update to this record.
- `role_id` (roles) — Unique ID of a role.
- `context_id` (accounts) — The unique identifier for the folders's context (account, course, user).
- `context_type` (role_overrides__context_type) — The type of the object represented by context_id.
  - values: `Account`
- `locked` (bool) — Whether the permission is locked by this role.
- `enabled` (bool) — Whether the role has the permission.
- `applies_to_self` (bool) — Whether the permission applies to the account this role is in. Only present if enabled is true.
- `applies_to_descendants` (bool) — Whether the permission cascades down to sub accounts of the account this role is in. Only present if enabled is true.
