# group_categories

A container for a set of groups, since often you want everyone to be in exactly one group in a set.

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)] | None) — The display name of the group category.
- `id` (int64) — The unique identifier for a group category record.
- `deleted_at` (datetime | None) — Timestamp when this record was deleted. If the record has not been deleted the value will be NULL.
- `created_at` (datetime | None) — Timestamp of when a group_categories record was created.
- `updated_at` (datetime | None) — Timestamp of when a group_categories record was updated.
- `sis_batch_id` (sis_batches | None) — The unique identifier for the SIS import. This field is only included if the user has permission to manage SIS information.
- `context_id` (None | accounts | courses) — The unique identifier for the context of group_categories (account, course, user).
- `context_type` (group_categories__context_type | None) — The type of the object represented by context_id.
  - values: `Account`, `Course`
- `sis_source_id` (bounded_str | None) — The unique identifier for this group in the customer SIS.
- `role` (group_categories__role | None) — Certain types of group categories have special role designations. Currently, these include: communities , student_organized , and imported . Regular course/account group categories have a role of NULL.
  - values: `communities`, `student_organized`, `imported`
- `self_signup` (Annotated[str, MaxLength(255)] | None) — If the group category allows users to join a group themselves, thought they may only be a member of one group per group category at a time. Values include restricted , enabled , and NULL. enabled allows students to assign themselves to a group, restricted restricts them to only joining a group in their section, NULL disallows students from joining groups.
- `group_limit` (int32 | None) — If self-signup is enabled, this field can be set to cap the number of users in each group. If NULL, there is no limit.
- `auto_leader` (Annotated[str, MaxLength(255)] | None) — Gives instructors the ability to automatically have group leaders assigned. Values include random , first , and NULL; random picks a student from the group at random as the leader, first sets the first student to be assigned to the group as the leader.
- `non_collaborative` (bool | None) — Whether or not is collaborative.
