# quizzes

Stores attributes for quizzes. Quizzes can also be assignments ( assignment_id field will have a value).

**PK:** `id`

## Columns

- `deleted_at` (datetime | None) — Timestamp when the quiz was deleted.
- `created_at` (datetime) — Time when the quiz was created.
- `updated_at` (datetime) — Time when the quiz was last updated.
- `workflow_state` (quizzes__workflow_state) — Denotes where the quiz is in the workflow. Possible values are unpublished , published and deleted . Defaults to unpublished .
  - values: `created`, `edited`, `unpublished`, `deleted`, `available`
- `due_at` (datetime | None) — when the quiz is due.
- `unlock_at` (datetime | None) — when to unlock the quiz.
- `lock_at` (datetime | None) — when to lock the quiz.
- `points_possible` (float64 | None) — The total point value given to the quiz.
- `assignment_group_id` (assignment_groups | None) — the ID of the quizzes assignment group.
- `context_id` (courses) — The ID of the context (account or course) this group belongs too. See also: context_type .
- `context_type` (quizzes__context_type) — The type of the context object (typically Course ).
  - values: `Course`
- `assignment_id` (assignments | None) — Identifies the assignment the quiz belongs to (NULL if not an assignment).
- `could_be_locked` (bool) — Dictates if the quiz can be locked or not. Possible values are allow_locking and disallow_locking . Defaults to disallow_locking .
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported the quiz.
- `only_visible_to_overrides` (bool) — This indicates the quiz is not visible to everyone in the course, but only to those with an override.
- `allowed_attempts` (int32 | None) — how many times a student can take the quiz -1 = unlimited attempts.
- `published_at` (datetime | None) — whether the quiz has a published or unpublished draft state.
- `shuffle_answers` (bool) — shuffle answers for students.
- `show_correct_answers` (bool) — show which answers were correct when results are shown? only valid if hide_results is NULL.
- `time_limit` (int32 | None) — quiz time limit in minutes.
- `scoring_policy` (Annotated[str, MaxLength(255)] | None) — which quiz score to keep (only if allowed_attempts != 1) possible values: keep_highest , keep_latest .
- `quiz_type` (quizzes__quiz_type | None) — type of quiz.
  - values: `assignment`, `practice_quiz`, `graded_survey`, `survey`
- `access_code` (Annotated[str, MaxLength(255)] | None) — access code to restrict quiz access.
- `question_count` (int32 | None) — the number of questions in the quiz.
- `anonymous_submissions` (bool) — Dictates whether students are allowed to submit the quiz anonymously.
- `hide_results` (Annotated[str, MaxLength(255)] | None) — let students see their quiz responses? possible values: NULL, always , until_after_last_attempt .
- `ip_filter` (Annotated[str, MaxLength(255)] | None) — IP address or range that quiz access is limited to.
- `require_lockdown_browser` (bool) — Dictates whether the browser has locked-down when the quiz is being taken. Possible values are required and not_required . Defaults to not_required .
- `require_lockdown_browser_for_results` (bool) — Dictates whether the browser has to be locked-down to display the results. Is valid only if hide_results is set to never or until_after_last_attempt (for the results to be displayed after the last attempt). Possible values are required and not_required . Defaults to not_required .
- `one_question_at_a_time` (bool) — show one question at a time?
- `cant_go_back` (bool) — lock questions after answering? only valid if one_question_at_a_time is true.
- `show_correct_answers_at` (datetime | None) — when should the correct answers be visible by students? only valid if show_correct_answers is true.
- `hide_correct_answers_at` (datetime | None) — prevent the students from seeing correct answers after the specified date has passed. only valid if show_correct_answers is true.
- `require_lockdown_browser_monitor` (bool) — Dictates whether a browser lockdown monitor is required. Possible values are required and not_required . Defaults to not_required .
- `one_time_results` (bool) — prevent the students from seeing their results more than once (right after they submit the quiz).
- `show_correct_answers_last_attempt` (bool) — restrict the show_correct_answers option above to apply only to the last submitted attempt of a quiz that allows multiple attempts. only valid if show_correct_answers is true and allowed_attempts > 1.
- `unpublished_question_count` (int32 | None) — The number of questions that have not been published.
- `description` (bounded_str | None) — the description of the quiz.
- `id` (int64) — the ID of the quiz.
- `title` (Annotated[str, MaxLength(255)] | None) — the title of the quiz.
