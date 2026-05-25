# learning_outcome_results

Learning outcome results are a student's mastery score on a given outcome. This table contains dimensions for learning outcome results.

**PK:** `id`

## Columns

- `user_id` (users | None) — The unique ID of a user who made the submission.
- `created_at` (datetime) — Timestamp of when a learning_outcome_results record was created.
- `updated_at` (datetime) — Timestamp of when a learning_outcome_results record was updated.
- `workflow_state` (learning_outcome_results__workflow_state) — The current state of a learning outcome result record.
  - values: `active`, `deleted`
- `context_id` (courses | None) — The unique identifier for the learning_outcome_results's context (account, course, user).
- `context_type` (learning_outcome_results__context_type | None) — The type of the object represented by context_id , typically Course or Account or User .
  - values: `Course`
- `context_code` (Annotated[str, MaxLength(255)] | None) — Alternate specification of learning outcome result context as single string.
- `learning_outcome_id` (learning_outcomes | None) — Identifies the learning outcome this result is associated with.
- `associated_asset_id` (None | assessment_questions | live_assessments_assessments | assignments | quizzes) — Polymorphic foreign key to the associated asset this result is associated with.
- `associated_asset_type` (learning_outcome_results__associated_asset_type | None) — Type of the associated asset this result is associated with.
  - values: `AssessmentQuestion`, `LiveAssessments::Assessment`, `Assignment`, `Quizzes::Quiz`
- `score` (float64 | None) — The student's score.
- `possible` (float64 | None) — Total number of points possible.
- `mastery` (bool | None) — Boolean indicating whether user achieved mastery.
- `attempt` (int32 | None) — The total number of attempts, or submissions.
- `original_score` (float64 | None) — Score on the first attempt.
- `original_possible` (float64 | None) — Possible points on the first attempt.
- `original_mastery` (bool | None) — Boolean indicating whether user achieved mastery.
- `assessed_at` (datetime | None) — Time when the result was assessed.
- `submitted_at` (datetime | None) — Time when the submission was submitted.
- `association_id` (None | assignments | quizzes | rubric_associations) — Polymorphic foreign key to the aligned learning object this result is associated with.
- `association_type` (learning_outcome_results__association_type | None) — Type of the aligned learning object this result is associated with.
  - values: `Assignment`, `Quizzes::Quiz`, `RubricAssociation`
- `content_tag_id` (content_tags | None) — Foreign key to the content tag representing the learning outcome alignment this result is associated with.
- `user_uuid` (Annotated[str, MaxLength(255)] | None) — The uuid of the user who made the submission.
- `artifact_id` (None | live_assessments_submissions | quiz_submissions | rubric_assessments | submissions) — Polymorphic foreign key to the assessed artifact this result is associated with.
- `artifact_type` (learning_outcome_results__artifact_type | None) — Type of the assessed artifact this result is associated with.
  - values: `LiveAssessments::Submission`, `Quizzes::QuizSubmission`, `RubricAssessment`, `Submission`
- `hide_points` (bool) — Boolean indicating if outcome result points should be hidden in the Learning Mastery Gradebook and reports. If enabled, replace points with the description of the highest scoring outcome criterion rating.
- `hidden` (bool) — Boolean indicating if outcome result should be hidden from the Learning Mastery Gradebook and reports.
- `id` (int64) — The unique identifier for a learning outcome result record.
- `percent` (float64 | None) — Percent of maximum points possible for an outcome, scaled to reflect any custom mastery levels that differ from the learning outcome.
- `title` (Annotated[str, MaxLength(255)] | None) — Title for identifying the result.
