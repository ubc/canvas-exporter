# canvadocs_annotation_contexts

Launch context associated with DocViewer when assignment is of type Annotated_Document .

**PK:** `id`

## Columns

- `created_at` (datetime) — When this record was created.
- `updated_at` (datetime) — When this record was last updated.
- `attachment_id` (attachments) — The attachment that this DocViewer launch is owned by.
- `submission_id` (submissions) — The submission this DocViewer launch is associated with.
- `launch_id` (bounded_str) — The ID that differentiates a DocViewer launch from another using the same attachment.
- `submission_attempt` (int32 | None) — The submission attempt associated with the launch_id.
- `id` (int64) — The ID of this record.
