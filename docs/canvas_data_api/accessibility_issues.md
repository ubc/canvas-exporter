# accessibility_issues

Stores data about accessibility issues detected in course content. Each issue represents a specific accessibility problem found in a wiki page, assignment, or attachment.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for the accessibility issue.
- `course_id` (courses) — The ID of the course containing the content with the issue.
- `wiki_page_id` (wiki_pages | None) — The ID of the wiki page with the accessibility issue.
- `assignment_id` (assignments | None) — The ID of the assignment with the accessibility issue.
- `attachment_id` (attachments | None) — The ID of the attachment with the accessibility issue.
- `rule_type` (accessibility_issues__rule_type) — The type of accessibility rule that was violated.
  - values: `adjacent-links`, `headings-sequence`, `headings-start-at-h2`, `img-alt`, `img-alt-filename`, `img-alt-length`, `large-text-contrast`, `list-structure`, `paragraphs-for-headings`, `small-text-contrast`, `table-caption`, `table-header`, `table-header-scope`
- `node_path` (Annotated[str, MaxLength(1024)] | None) — The path to the DOM node where the issue was found.
- `metadata` (Annotated[str, JsonStringToJsonObject()]) — Additional metadata about the accessibility issue.
- `workflow_state` (accessibility_issues__workflow_state) — The current state of the accessibility issue.
  - values: `active`, `closed`, `dismissed`, `resolved`
- `updated_by_id` (users | None) — The ID of the user who last updated the issue.
- `created_at` (datetime) — Timestamp when the accessibility issue was created.
- `updated_at` (datetime) — Timestamp when the accessibility issue was last updated.
- `accessibility_resource_scan_id` (accessibility_resource_scans) — The ID of the resource scan that detected this issue.
