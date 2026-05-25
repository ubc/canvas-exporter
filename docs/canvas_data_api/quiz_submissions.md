# quiz_submissions

Stores attributes for the last submitted quiz. This tables persists one record per user_id and quiz_id .

**PK:** `id`

## Columns

- `id` (int64) — The ID of the quiz submission.
- `submission_id` (submissions | None) — The ID of the Submission the quiz submission represents.
- `user_id` (users | None) — The ID of the Student that made the quiz submission.
- `created_at` (datetime) — Time when the quiz submission was created.
- `updated_at` (datetime) — Time when the quiz submission was last updated.
- `workflow_state` (quiz_submissions__workflow_state) — Life-cycle state for the quiz submission.
  - values: `complete`, `pending_review`, `preview`, `settings_only`, `untaken`
- `quiz_id` (quizzes) — The ID of the Quiz the quiz submission belongs to.
- `quiz_version` (int32 | None) — The version of the quiz this submission is related to.
- `started_at` (datetime | None) — The time at which the student started the quiz submission.
- `finished_at` (datetime | None) — The time at which the student submitted the quiz submission.
- `end_at` (datetime | None) — The time at which the quiz submission will be overdue, and be flagged as a late submission.
- `score` (float64 | None) — The score of the quiz submission, if graded.
- `attempt` (int32 | None) — For quizzes that allow multiple attempts, this field specifies the quiz submission attempt number.
- `submission_data` (Annotated[bounded_str, YamlStringToJsonObject(), SpecialConversion()] | None) — Student answers to quiz, it shares JSON array of answers for only graded quiz submissions, it has NULL if quiz hasn't been graded yet. Contains the question_id , whether the question was answered correctly, the answer_id and answer text.
- `kept_score` (float64 | None) — For quizzes that allow multiple attempts, this is the score that will be used, which might be the score of the latest, or the highest, quiz submission.
- `fudge_points` (float64) — Number of points the quiz submissions score was fudged by.
- `quiz_points_possible` (float64 | None) — The amount of points possible for the quiz.
- `extra_attempts` (int32 | None) — Number of times the student was allowed to retake the quiz over the multiple-attempt limit.
- `temporary_user_code` (Annotated[str, MaxLength(255)] | None) — Construct for previewing a quiz.
- `extra_time` (int32 | None) — Amount of extra time allowed for the quiz submission, in minutes.
- `manually_scored` (bool | None) — Indicates if this submission was graded by the teacher.
- `manually_unlocked` (bool | None) — The student can take the quiz even if it's locked for everyone else.
- `was_preview` (bool | None) — Indicates if this submission was created from a teacher preview.
- `score_before_regrade` (float64 | None) — The original score of the quiz submission prior to any re-grading.
- `has_seen_results` (bool | None) — Whether the student has viewed their results to the quiz.
