# lti_resource_links

Joins context_external_tools to other resources in Canvas (assignments for example). Only used with LTI 1.3 context_external_tools .

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for an lti resource link record.
- `created_at` (datetime) — Timestamp of when a lti_resource_links record was created.
- `updated_at` (datetime) — Timestamp of when a lti_resource_links record was updated.
- `workflow_state` (lti_resource_links__workflow_state) — The workflow state of the line item.
  - values: `active`, `deleted`
- `context_id` (accounts | assignments | courses) — The context the LTI resource link belongs to.
- `context_type` (lti_resource_links__context_type) — The type of the context the LTI resource link belongs to.
  - values: `Account`, `Assignment`, `Course`, `Group`
- `context_external_tool_id` (context_external_tools) — The ID of the context_external_tool associated to the resource.
- `custom` (bounded_str | None) — Custom parameters that will be added to the LTI launch. These are custom parameters returned from a Deep Linking response. These are merged with tool/placement-level custom parameters, if any.
- `resource_link_uuid` (UUID) — A UUID identifying the resource link.
- `lookup_uuid` (UUID) — Used to identify the resource link to use in order to lookup custom parameters in some scenarios, such as a link added from Deep Linking into a Rich Content Editor.
