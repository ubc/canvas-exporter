# assessment_questions

Stores attributes of a question associated with a quiz. The column question_data stores a variety of question data related points such as: question_type denotes the type of the question. Possible values are: calculated_question essay_question file_upload_question fill_in_multiple_blanks_question matching_question multiple_answers_question multiple_choice_question multiple_dropdowns_question numerical_question short_answer_question text_only_question true_false_question question_text is the text of the question. regrade_option denotes if regrading is available for the question. Possible values are: available and unavailable for question types multiple_answers_question , multiple_choice_question , true_false_question , and NULL for others. Defaults to available for the allowed question types, and NULL for the rest. correct_comments are comments to be displayed if the student answers the question correctly. incorrect_comments are comments to be displayed if the student answers the question incorrectly. neutral_comments are comments to be displayed regardless of how the student answers the question. answers is a JSON array of all possible answers.

**PK:** `id`

## Columns

- `name` (bounded_str | None) — Name of the question.
- `id` (int64) — The unique identifier for the Assessment Question.
- `deleted_at` (datetime | None) — The time the question was deleted. If the question has not been deleted the value will be NULL.
- `created_at` (datetime | None) — Time when the quiz question was created.
- `updated_at` (datetime | None) — Time when the quiz question was last updated.
- `workflow_state` (assessment_questions__workflow_state | None) — Life-cycle state for the quiz question.
  - values: `active`, `independently_edited`, `deleted`
- `context_id` (int64 | None) — The unique identifier for the question bank's context (account or course). No longer used as Canvas delegates to context_id of the associated AssessmentQuestion.
- `context_type` (Annotated[str, MaxLength(255)] | None) — The type of context the question bank is associated with. No longer used as Canvas delegates to the context of the associated AssessmentQuestion.
- `question_data` (json | None) — A variety of question data related points.
- `assessment_question_bank_id` (assessment_question_banks | None) — The unique identifier for the assessment question bank this question is associated with.
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported this assessment question.
- `position` (int32 | None) — The position of the question.
