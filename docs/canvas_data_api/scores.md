# scores

This table stores assignment group and course grades for students enrolled in a course.

**PK:** `id`

## Columns

- `id` (int64) — The ID of the score.
- `created_at` (datetime | None) — Time when the score was created.
- `updated_at` (datetime | None) — Time when the score was updated.
- `workflow_state` (scores__workflow_state) — Life-cycle state for the score.
  - values: `active`, `deleted`
- `assignment_group_id` (assignment_groups | None) — The ID of the assignment group this score refers to, or NULL if it does not refer to a particular assignment group.
- `enrollment_id` (enrollments) — The ID of the enrollment object this score refers to.
- `grading_period_id` (grading_periods | None) — The ID of the grading period covered by this score, or NULL if it does not apply to a specific grading period. If this is NULL, this is the overall score for the course.
- `current_score` (float64 | None) — The current score for the assignments represented by this Score object.
- `final_score` (float64 | None) — The final score for the assignments represented by this Score object, calculated by treating ungraded assignments as though they received zero points.
- `course_score` (bool) — True if this score does not refer to a particular grading period or assignment group (in other words, if it represents the overall score for the course referred to in the enrollment).
- `unposted_current_score` (float64 | None) — The current score, with muted/unposted assignments included.
- `unposted_final_score` (float64 | None) — The final score, with muted/unposted assignments included.
- `current_points` (float64 | None) — The number of points earned over all assignments covered by this score, with dropped assignments excluded.
- `unposted_current_points` (float64 | None) — The total number of points earned over all assignments covered by this score, including muted/unposted assignments.
- `final_points` (float64 | None) — The number of points earned over all assignments covered by this score, with dropped assignments excluded and unposted submissions treated as 0.
- `unposted_final_points` (float64 | None) — The number of points earned over all assignments covered by this score, with dropped assignments excluded and unposted submissions treated as 0, including muted/unposted assignments.
- `override_score` (float64 | None) — The override score, if one has been set.
