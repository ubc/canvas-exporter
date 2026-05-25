# master_courses_master_content_tags

Links blueprint course content to the template and keeps track of their locked status.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a master courses master content tag record.
- `content_id` (assessment_question_banks | assignments | assignment_groups | attachments | calendar_events | context_external_tools | context_modules | content_tags | discussion_topics | learning_outcomes | rubrics | wikis | wiki_pages | quizzes) — The ID of an associated content object.
- `migration_id` (bounded_str | None) — An identifier used by the Blueprint system to match with associated content.
- `restrictions` (json | None) — The locked status of the associated content object.
- `use_default_restrictions` (bool) — Whether the content is using defaults set by the course or has been individually configured.
- `master_template_id` (master_courses_master_templates) — The ID of a template belonging to the blueprint course.
- `content_type` (master_courses_master_content_tags__content_type) — The class of the associated content object.
  - values: `AssessmentQuestionBank`, `Assignment`, `AssignmentGroup`, `Attachment`, `CalendarEvent`, `ContextExternalTool`, `ContextModule`, `ContentTag`, `CoursePace`, `DiscussionTopic`, `LearningOutcome`, `Rubric`, `Wiki`, `WikiPage`, `Quizzes::Quiz`, `MediaTrack`
