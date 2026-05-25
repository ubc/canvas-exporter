# master_courses_child_subscriptions

Saves data about which child courses are linked to which master blueprint courses.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a master courses child subscription record.
- `created_at` (datetime) — Timestamp showing when a master_courses_child_subscriptions record was created.
- `updated_at` (datetime) — Timestamp showing when a master_courses_child_subscriptions record was updated.
- `workflow_state` (master_courses_child_subscriptions__workflow_state) — Whether the subscription is active or has been deleted.
  - values: `active`, `deleted`
- `use_selective_copy` (bool) — Whether the associated course can receive partial exports from the blueprint course for subsequent sync events.
- `master_template_id` (master_courses_master_templates) — The ID of a template that belongs to the blueprint course.
- `child_course_id` (courses) — The ID of an associated course.
