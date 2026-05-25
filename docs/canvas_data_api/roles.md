# roles

A user is assigned a role which grants all the permissions associated with that role. Roles have a few implicit permissions and a large set of default permissions, which can be customized with RoleOverrides.

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)]) — The name of the role.
- `id` (int64) — The unique identifier for a user role record.
- `deleted_at` (datetime | None) — Timestamp when this record was deleted. If the record has not been deleted the value will be NULL.
- `created_at` (datetime) — Timestamp of when a roles record was created.
- `updated_at` (datetime) — Timestamp of when a roles record was updated.
- `workflow_state` (roles__workflow_state) — The state of the role.
  - values: `active`, `built_in`, `deleted`, `inactive`
- `account_id` (accounts | None) — Points to the account associated with the course. Could be Canvas root account or sub-account ID.
- `base_role_type` (roles__base_role_type) — The role type that is being used as a base for this role. For account-level roles, this is AccountMembership . For course-level roles, it is an enrollment type.
  - values: `AccountAdmin`, `AccountMembership`, `DesignerEnrollment`, `NoPermissions`, `ObserverEnrollment`, `StudentEnrollment`, `TaEnrollment`, `TeacherEnrollment`
