# context_external_tools

Stores data about installed LTI 1 and 1.3 tools.

**PK:** `id`

## Columns

- `developer_key_id` (developer_keys | None) — The client ID of the tool provider. LTI 1.3 only.
- `created_at` (datetime) — Timestamp when the activation was created.
- `updated_at` (datetime) — The time at which the tool was last updated.
- `workflow_state` (context_external_tools__workflow_state) — Workflow state for activation (active, deleted).
  - values: `anonymous`, `deleted`, `disabled`, `email_only`, `name_only`, `public`
- `context_id` (None | accounts | courses) — The ID of the context the tool is deployed to. Identifies either a course ( courses . id if context_type is Course ) or an account ( accounts . id if context_type is Account ).
- `context_type` (context_external_tools__context_type | None) — The type of object the tool was activated in.
  - values: `Account`, `Course`
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported the tool.
- `consumer_key` (bounded_str) — A key used by the tool for validation at launch time. This value is set by the Canvas user who installs the tool.
- `cloned_item_id` (int64 | None) — The Id of the item in which this context_external_tool was cloned from.
- `tool_id` (Annotated[str, MaxLength(255)] | None) — The tool ID received from the external tool. May be missing if the tool does not send an ID.
- `not_selectable` (bool | None) — true - tool is selectable in all scenarios. false - not selectable for assignment or module selection menu.
- `app_center_id` (Annotated[str, MaxLength(255)] | None) — The tool ID from eduappcenter.com arrow-up-right .
- `allow_membership_service_access` (bool) — Indicates that the tool has access to the legacy membership service. LTI 1 only. This setting is set by the Canvas user who installs the tool.
- `description` (bounded_str | None) — The description of the tool activation as entered by the user.
- `name` (Annotated[str, MaxLength(255)]) — The name of tool activation as entered by the user.
- `id` (int64) — Primary key for this record in the context_external_tools table in the Canvas database.
- `domain` (Annotated[str, MaxLength(255)] | None) — The domain for the tool launch URL (optional field). Canvas uses this domain to lookup the correct tool to launch when the tool ID is unknown.
- `url` (Annotated[str, MaxLength(4096)] | None) — The URL to where the tool may launch to (if this value is NULL, use the domain field).
- `settings` (Annotated[ context_external_tools__settings , YamlStringToJsonObject()] | None) — LTI application settings, such as placements, links, etc.
- `unified_tool_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the tool.
