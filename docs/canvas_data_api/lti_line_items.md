# lti_line_items

Represents a line item from the IMS Assignment and Grade service. LTI 1.3 tools that have been authorized by an admin may manage this table. See Learning Tools Interoperability (LTI) Assignment and Grade Services Specification arrow-up-right .

**PK:** `id`

## Columns

- `created_at` (datetime) — Timestamp of when a lti_line_items record was created.
- `updated_at` (datetime) — Timestamp of when a lti_line_items record was updated.
- `workflow_state` (lti_line_items__workflow_state) — The workflow state of the line item.
  - values: `active`, `deleted`
- `assignment_id` (assignments) — The ID of the assignment associated with the line item.
- `client_id` (int64) — The client ID used to create the line item (developer key global id).
- `coupled` (bool) — True if the line item is the default one created when a user created an assignment; false if the line item was created via the API (regardless if it is the default line item or not).
- `score_maximum` (float64) — The maximum score for the line item.
- `resource_id` (bounded_str | None) — A Tool Provider specified ID for the Line Item. Multiple line items may share the same resourceId within a given context.
- `lti_resource_link_id` (lti_resource_links | None) — The resource link ID associated with the line item. This ID matches the associated assignments "lti_context_id".
- `label` (bounded_str) — The label of the line item.
- `id` (int64) — The unique identifier for an lti line item record.
- `extensions` (Annotated[bounded_str, JsonStringToJsonObject()] | None) — Contains canvas-specific line item extensions. For example: submission_type.
- `tag` (bounded_str | None) — A value used to qualify a line Item beyond its ids. Line Items may be queried by this value in the List endpoint. Multiple line items can share the same tag within a given context.
