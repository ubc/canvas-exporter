# discussion_topics

This table stores attributes for discussion topics in Canvas. Discussion topics are logical discussion threads. They can have many discussion entries. They also have their own message text for the message that started the topic.

**PK:** `id`

## Columns

- `message` (bounded_str | None) — The HTML content of the message body.
- `id` (int64) — The ID of this topic.
- `type` (discussion_topics__type | None) — Discussion topic type. Two types are default (blank) and Announcement.
  - values: `Announcement`
- `attachment_id` (attachments | None) — Has a value if the discussion topic is associated with an attachment (file).
- `deleted_at` (datetime | None) — Timestamp when the discussion topic was deleted.
- `user_id` (users | None) — The username of the topic creator.
- `created_at` (datetime) — The date the discussion topic was made.
- `updated_at` (datetime) — The date the discussion topic was updated.
- `workflow_state` (discussion_topics__workflow_state) — Life-cycle state for the discussion topic.
  - values: `active`, `deleted`, `locked`, `post_delayed`, `unpublished`
- `lock_at` (datetime | None) — The datetime to lock the topic (if ever).
- `context_id` (courses | groups) — The ID of the context that this discussion is used in, e.g. courses . id if context_type is Course .
- `context_type` (discussion_topics__context_type) — The type of context this discussion is used with.
  - values: `Course`, `Group`
- `locked` (bool) — Whether or not the discussion is closed for comments .
- `assignment_id` (assignments | None) — The unique identifier of the assignment if the topic is for grading, otherwise NULL.
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported this discussion topic.
- `group_category_id` (group_categories | None) — The unique identifier of the group category if the topic is a group discussion, otherwise NULL.
- `cloned_item_id` (cloned_items | None) — The ID of the item in which this discussion topic was cloned from.
- `last_reply_at` (datetime | None) — The datetime for when the last reply was in the topic.
- `delayed_post_at` (datetime | None) — The datetime to publish the topic (if not right away).
- `posted_at` (datetime | None) — The datetime the topic was posted. If it is NULL it hasn't been posted yet.
- `root_topic_id` (discussion_topics | None) — If the topic is for grading and a group assignment this will point to the original topic in the course.
- `old_assignment_id` (assignments | None) — the assignment ID after you change a topic from graded to ungraded, then restores the old one if it goes back to graded.
- `subtopics_refreshed_at` (datetime | None) — The time at which the subtopics for a group category discussion was refreshed at.
- `external_feed_id` (external_feeds | None) — The ID of the external feed that this discussion topic was created from.
- `podcast_enabled` (bool) — Boolean to determine if the podcast is enabled.
- `podcast_has_student_posts` (bool) — If true, the podcast will include posts from students as well. Implies podcast_enabled.
- `require_initial_post` (bool) — If true then a user may not respond to other replies until that user has made an initial reply.
- `editor_id` (users | None) — The ID of the editor of the discussion.
- `discussion_type` (discussion_topics__discussion_type | None) — The type of discussion.
  - values: `side_comment`, `threaded`, `not_threaded`
- `pinned` (bool) — Whether or not the discussion has been pinned by an instructor.
- `allow_rating` (bool) — Whether or not users can rate entries in this topic.
- `only_graders_can_rate` (bool) — Whether or not grade permissions are required to rate entries.
- `sort_by_rating` (bool) — Whether or not entries should be sorted by rating.
- `todo_date` (datetime | None) — Date in which discussion topic will show up in the student planner feature.
- `is_section_specific` (bool) — Boolean distinguishing if the topic is a section specific topic or not.
- `position` (int32 | None) — The position on the discussions index page under pinned items.
- `title` (Annotated[str, MaxLength(255)] | None) — The topic title.
