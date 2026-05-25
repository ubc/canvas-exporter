# post_policies

Contains post policy configurations for courses and individual assignments.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a post policy record.
- `course_id` (courses | None) — The ID of the course referenced by this policy. Note that this is always set even if the policy refers to a specific assignment within a course.
- `created_at` (datetime) — Timestamp of when a post_policies record was created.
- `updated_at` (datetime) — Timestamp of when a post_policies record was updated.
- `assignment_id` (assignments | None) — The ID of the assignment referenced by this policy, or NULL if the policy refers to a course at large.
- `post_manually` (bool) — For post policies associated with an assignment, whether submissions receiving grades or comments should be posted to the student automatically. For post policies associated with a course, this value will be applied by default to assignments created in the course.
