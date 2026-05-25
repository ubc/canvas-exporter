# rubrics

List of criteria that describe how an assignment should be graded.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a rubric record.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime) — Timestamp showing when a rubrics record was created.
- `updated_at` (datetime) — Timestamp showing when a rubrics record was updated.
- `workflow_state` (rubrics__workflow_state) — Current state of row.
  - values: `active`, `deleted`, `archived`, `draft`
- `points_possible` (float64 | None) — Total points possible for the rubric.
- `context_id` (accounts | courses) — The unique identifier of a rubric's context (account, course).
- `context_type` (rubrics__context_type) — The type of the object represented by context_id.
  - values: `Account`, `Course`
- `migration_id` (Annotated[str, MaxLength(255)] | None) — An identifier used by the Blueprint system to match with the blueprint content.
- `hide_score_total` (bool | None) — Whether or not the score total is displayed within the rubric. This option is only available if the rubric is not used for grading.
- `association_count` (int32 | None) — The number of associated objects (accounts, courses, assignments).
- `free_form_criterion_comments` (bool | None) — Whether or not you can write custom comments in the ratings field for a rubric.
- `title` (Annotated[str, MaxLength(255)] | None) — The Rubric name or title.
- `data` (json | None) — The data containing all the information for the rubric including each criterion.
