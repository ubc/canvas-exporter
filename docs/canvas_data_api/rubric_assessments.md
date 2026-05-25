# rubric_assessments

Shows the data that a teacher has entered in to a rubric while grading a student.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a rubric assessment record.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime) — Timestamp showing when a rubric_assessment record was created.
- `updated_at` (datetime) — Timestamp showing when a rubric_assessment record was updated.
- `rubric_association_id` (rubric_associations | None) — The ID of a rubric association (which links the rubric to an assignment that uses the rubric).
- `artifact_id` (submissions | assignments | moderated_grading_provisional_grades) — The submission or assignment identifier.
- `artifact_type` (rubric_assessments__artifact_type) — The artifact type.
  - values: `Submission`, `Assignment`, `ModeratedGrading::ProvisionalGrade`
- `hide_points` (bool) — Flag indicating a non-scoring rubric assessment.
- `score` (float64 | None) — Score of the assessment.
- `rubric_id` (rubrics) — The unique ID of a rubric.
- `assessment_type` (rubric_assessments__assessment_type) — Type of assessment.
  - values: `grading`, `invited_assessment`, `peer_review`
- `assessor_id` (users | None) — The unique ID of a user who assessed the submission.
- `artifact_attempt` (int32 | None) — The current number of attempts made on the object of the assessment.
- `data` (json | None) — Object containing all data related to assessment including score-break down and comments for each criterion.
