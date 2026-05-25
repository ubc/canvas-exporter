# accessibility_resource_scans

Stores data about accessibility scans performed on course resources. Each scan represents an accessibility check performed on a wiki page, assignment, or attachment.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for the accessibility resource scan.
- `course_id` (courses) — The ID of the course containing the scanned resource.
- `wiki_page_id` (wiki_pages | None) — The ID of the wiki page that was scanned.
- `assignment_id` (assignments | None) — The ID of the assignment that was scanned.
- `attachment_id` (attachments | None) — The ID of the attachment that was scanned.
- `error_message` (Annotated[str, MaxLength(255)] | None) — Error message if the scan failed.
- `workflow_state` (accessibility_resource_scans__workflow_state) — The current state of the scan process.
  - values: `completed`, `failed`, `in_progress`, `queued`
- `created_at` (datetime) — Timestamp when the scan was created.
- `updated_at` (datetime) — Timestamp when the scan was last updated.
- `resource_name` (Annotated[str, MaxLength(255)] | None) — The name of the scanned resource.
- `resource_workflow_state` (accessibility_resource_scans__resource_workflow_state) — The workflow state of the scanned resource.
  - values: `published`, `unpublished`
- `issue_count` (int32) — The number of accessibility issues found in the scan.
- `resource_updated_at` (datetime | None) — Timestamp when the resource was last updated.
