# lti_results

Represents a result from the IMS Assignment and Grade service See IMS Global arrow-up-right . LTI 1.3 tools that have been authorized by an admin may read records from this table via API.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for an lti result record.
- `extensions` (bounded_str | None) — Platform-specific extensions for the result.
- `comment` (bounded_str | None) — Comment visible to the student about the result (LTI AGS).
- `submission_id` (submissions | None) — the ID of the associated submission.
- `user_id` (users) — The unique ID of a user.
- `created_at` (datetime) — Timestamp of when a lti_results record was created.
- `updated_at` (datetime) — Timestamp of when a lti_results record was updated.
- `workflow_state` (lti_results__workflow_state) — The workflow state of the result.
  - values: `active`, `deleted`
- `result_score` (float64 | None) — The score given for the the student (LTI AGS).
- `result_maximum` (float64 | None) — The maximum score for the student (LTI AGS).
- `activity_progress` (bounded_str | None) — Indication to Canvas of the status of the user towards the activity's completion. Must be one of Initialized, Started, InProgress, Submitted, Completed (LTI AGS).
- `grading_progress` (bounded_str | None) — Indication to Canvas of the status of the grading process. A value of PendingManual will require intervention by a grader. Values of NotReady, Failed, and Pending will cause the scoreGiven to be ignored. FullyGraded values will require no action. Possible values are NotReady, Failed, Pending, PendingManual, FullyGraded (LTI AGS).
- `lti_line_item_id` (lti_line_items) — The ID of the associated line item.
