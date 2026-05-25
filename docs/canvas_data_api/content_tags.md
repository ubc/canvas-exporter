# content_tags

In the context of LTI, joins context_external_tools to either assignments or to context_modules . Some of the ways to use this table would be to: identify the external tool that is used to submit an assignment, identify the items that are in modules (the IDs in this table are also referred to as module_item_id ), identify the learning outcome group that an outcome is part of.

**PK:** `id`

## Columns

- `created_at` (datetime) — Timestamp of when a content_tags record was created.
- `updated_at` (datetime) — Timestamp of when a content_tags record was updated.
- `workflow_state` (content_tags__workflow_state) — The workflow state of the content tag.
  - values: `active`, `unpublished`, `deleted`
- `context_id` (courses | learning_outcome_groups | assignments | accounts | quizzes | users) — The unique identifier for the content_tags context (account, course, user). Depends on context_type value: Course : [courses.id](courses.id) , Assignment : [assignments.id](assignments.id) .
- `context_type` (content_tags__context_type) — The type of the object represented by context_id , typically Course or Account or User .
  - values: `Account`, `Assignment`, `Course`, `LearningOutcomeGroup`, `Quizzes::Quiz`, `User`
- `context_code` (Annotated[str, MaxLength(255)] | None) — An asset string describing the content tag context (for example: assignment_3 ).
- `comments` (bounded_str | None) — Comments associated with the tag.
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The ID of the migration that created the content tag.
- `content_id` (None | assessment_question_banks | assignments | attachments | context_external_tools | discussion_topics | learning_outcomes | learning_outcome_groups | live_assessments_assessments | lti_message_handlers | quizzes | rubrics | wiki_pages) — Refers to the ID of the object that is linked to another object ( context_type ).
- `tag_type` (content_tags__tag_type | None) — Identifies the type of tag.
  - values: `context_module`, `default`, `learning_outcome`, `learning_outcome_association`
- `context_module_id` (context_modules | None) — The ID of the context module the content tag belongs to (if tag_type is context_module ).
- `learning_outcome_id` (learning_outcomes | None) — Has a value if tag_type is learning_outcome , indicates that the content ( content_type , content_id ) is aligned with the given LearningOutcome.
- `mastery_score` (float64 | None) — when tag_type is learning_outcome and content_type is AssessmentQuestionBank , indicates the required score on a set of bank questions to show mastery.
- `rubric_association_id` (int64 | None) — (deprecated) when tag_type is learning_outcome and content_type is Assignment , indicates the RubricAssociation which aligns the LearningOutcome to the Assignment .
- `associated_asset_id` (learning_outcome_groups | None) — Associated asset, whose use varies by ContentTag use. When tag_type is learning_outcome_association , then content_type is LearningOutcome and associated_asset_type is learning_outcome_group and indicates the LearningOutcome ( content_id ) is displayed within the LearningOutcomeGroup ( associated_asset_id ). When content_type is ContextExternalTool and associated_asset_type is Lti::ResourceLink , indicates the resource link associated with an LTI tool link.
- `associated_asset_type` (content_tags__associated_asset_type | None) — when tag_type is learning_outcome_association , then content_type is LearningOutcome and associated_asset_type is learning_outcome_group and indicates the LearningOutcome ( content_id ) is displayed within the LearningOutcomeGroup ( associated_asset_id ).
  - values: `LearningOutcomeGroup`, `Lti::ResourceLink`
- `link_settings` (Annotated[bounded_str, JsonStringToJsonObject()] | None) — Settings for LTI links associated with the content tag (for example, tool iframe width and height).
- `new_tab` (bool | None) — Whether or not the content should open in a new tab.
- `position` (int32 | None) — The position of the content tag relative to other content tags when listed in a UI.
- `id` (int64) — The unique identifier for a content tag record.
- `content_type` (content_tags__content_type | None) — The type of the tag's content. Corresponds to the tables that content_id is a foreign key for, the exceptions being: Announcement (for which content_id references the discussion_topics table) and ContextModuleSubheader and ExternalUrl (which have no tables).
  - values: `Announcement`, `AssessmentQuestionBank`, `Assignment`, `Attachment`, `ContextExternalTool`, `ContextModuleSubHeader`, `DiscussionTopic`, `ExternalUrl`, `LearningOutcome`, `LearningOutcomeGroup`, `LiveAssessments::Assessment`, `Lti::MessageHandler`, `Quizzes::Quiz`, `Rubric`, `WikiPage`
- `url` (bounded_str | None) — The URL of the content where applicable (for example: the launch URL of a context_external_tool). Applicable when content_type is ExternalUrl , ContextExternalTool or Lti::MessageHandler .
- `title` (bounded_str | None) — The title of the content tag.
