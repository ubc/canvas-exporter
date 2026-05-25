# rubric_associations

Links a rubric to an assignment.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a rubric association record.
- `purpose` (Annotated[str, MaxLength(255)]) — Whether or not the association is for grading (and thus linked to an assignment) or if it's to indicate the rubric should appear in its context. Values will be grading or bookmark.
- `created_at` (datetime) — Timestamp showing when a rubric_associations record was created.
- `updated_at` (datetime) — Timestamp showing when a rubric_associations record was updated.
- `workflow_state` (rubric_associations__workflow_state) — The current state of a rubric association record.
  - values: `active`, `deleted`
- `context_id` (courses | accounts) — The unique identifier for the context of rubric_associations (account, course).
- `context_type` (rubric_associations__context_type) — The type of the object represented by context_id .
  - values: `Course`, `Account`
- `association_id` (accounts | courses | assignments) — The unique identifier of an associated object.
- `association_type` (rubric_associations__association_type) — The type of object associated.
  - values: `Account`, `Course`, `Assignment`
- `hide_points` (bool | None) — Flag indication whether to hide points from rubric.
- `rubric_id` (rubrics) — The unique identifier of a rubric tied to this association.
- `use_for_grading` (bool | None) — Whether or not the associated rubric is used for grade calculation.
- `summary_data` (json | None) — Object that stores reusable comments made during assessments.
- `hide_score_total` (bool | None) — Flag indicating whether to hide the score total for assessment results.
- `bookmarked` (bool | None) — Flag indication whether rubric is bookmarked.
- `hide_outcome_results` (bool | None) — Flag indicating to not post Outcomes results to Learning Mastery Gradebook.
- `title` (Annotated[str, MaxLength(255)] | None) — The name of the object this rubric is associated with.
