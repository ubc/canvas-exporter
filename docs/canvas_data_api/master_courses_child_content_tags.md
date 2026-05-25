# master_courses_child_content_tags

Links imported course content to the child subscription and keeps track of changes made to content.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a master courses child content tag record.
- `child_subscription_id` (master_courses_child_subscriptions) — The ID of a subscription belonging to the associated course.
- `content_id` (assessment_question_banks | assignments | assignment_groups | attachments | calendar_events | context_external_tools | context_modules | content_tags | discussion_topics | learning_outcomes | learning_outcome_groups | rubrics | wikis | wiki_pages | quizzes) — The ID of an associated content object.
- `migration_id` (bounded_str | None) — An identifier used by the Blueprint system to match with the blueprint content.
- `downstream_changes` (json | None) — The columns changed on the associated content.
- `content_type` (master_courses_child_content_tags__content_type) — The class of the associated content object.
  - values: `AssessmentQuestionBank`, `Assignment`, `AssignmentGroup`, `Attachment`, `CalendarEvent`, `ContextExternalTool`, `ContextModule`, `ContentTag`, `CoursePace`, `DiscussionTopic`, `LearningOutcome`, `LearningOutcomeGroup`, `Rubric`, `Wiki`, `WikiPage`, `Quizzes::Quiz`
