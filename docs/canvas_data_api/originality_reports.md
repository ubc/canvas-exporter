# originality_reports

Represents an "originality score" for a submission. Rows in this table are managed solely by LTI 2 tool providers that leverage the Canvas plagiarism detection platform.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for an originality report record.
- `error_message` (bounded_str | None) — The error message provided by the tool provider. Only set if there was an error processing the submission.
- `attachment_id` (attachments | None) — The is of the attachment associated with the originality report.
- `submission_id` (submissions) — ID of the submission associated with the originality report.
- `created_at` (datetime) — Timestamp of when an originality_reports record was created.
- `updated_at` (datetime) — Timestamp of when an originality_reports record was updated.
- `workflow_state` (originality_reports__workflow_state) — Workflow state of the originality report.
  - values: `error`, `pending`, `scored`
- `originality_score` (float64 | None) — A number ranging from 0-100 indicating the level of potential plagiarism.
- `originality_report_url` (bounded_str | None) — The url pointing to the originality report from the tool provider.
- `originality_report_lti_url` (bounded_str | None) — The LTI launch URL that allows a user to view the originality report in the tool.
- `link_id` (bounded_str | None) — Resource link ID of the assignment associated with the submission.
- `submission_time` (datetime | None) — Time the submission was submitted.
