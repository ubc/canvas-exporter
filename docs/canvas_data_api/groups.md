# groups

Stores attributes for groups in canvas. Groups contain two or more students enrolled in a particular course working on an assignment or project together.

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)] | None) — The display name of the group.
- `id` (int64) — The ID of the group.
- `deleted_at` (datetime | None) — Timestamp when the group was deleted.
- `storage_quota` (int64 | None) — The storage quota for the group.
- `lti_context_id` (Annotated[str, MaxLength(255)] | None) — UUID of the Canvas context in LTI standard. secondary ID for this context, could be used in API to identify resource as well.
- `created_at` (datetime) — Timestamp when the group was first saved in the system.
- `updated_at` (datetime) — Timestamp when the group was last updated in the system.
- `workflow_state` (groups__workflow_state) — Life-cycle state for the group.
  - values: `available`, `deleted`, `active`
- `account_id` (accounts) — Identifies the associated account, groups could be owned by sub-accounts.
- `sis_batch_id` (sis_batches | None) — The ID of the SIS import if created through SIS.
- `context_id` (courses | accounts) — The ID of the context (account or course) this group belongs too. See also: context_type.
- `context_type` (groups__context_type) — The course or account that the group belongs to. The pattern here is that whatever the context_type is, there will be an _id field named after that type. So if instead context_type was account , the course_id field would be replaced by an account_id field.
  - values: `Account`, `Course`
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported this group.
- `group_category_id` (group_categories | None) — The ID of the group's category.
- `sis_source_id` (Annotated[str, MaxLength(255)] | None) — The SIS ID of the group.
- `is_public` (bool | None) — Whether or not the group is public. Currently only community groups can be made public. Also, once a group has been set to public, it cannot be changed back to private.
- `wiki_id` (wikis | None) — The ID of an associated wiki page.
- `max_membership` (int32 | None) — The maximum number of participating users in the group.
- `join_level` (Annotated[str, MaxLength(255)] | None) — How people are allowed to join the group. For all groups except for community groups, the user must share the group's parent course or account. For student organized or community groups, where a user can be a member of as many or few as they want, the applicable levels are parent_context_auto_join , parent_context_request , and invitation_only . For class groups, where students are divided up and should only be part of one group of the category, this value will always be invitation_only , and is not relevant. If parent_context_auto_join , anyone can join and will be automatically accepted. If parent_context_request , anyone can request to join, which must be approved by a group moderator. If invitation_only , only those how have received an invitation my join the group, by accepting that invitation.
- `avatar_attachment_id` (attachments | None) — Foreign key to the attachments table for the avatar of this group.
- `leader_id` (users | None) — Foreign key to the users table for the leader of this group.
- `description` (bounded_str | None) — A description of the group.
- `uuid` (Annotated[str, MaxLength(255)]) — The UUID of the group.
- `default_view` (groups__default_view | None) — Default view for groups is the feed.
  - values: `feed`
- `non_collaborative` (bool | None) — Whether or not is collaborative.
