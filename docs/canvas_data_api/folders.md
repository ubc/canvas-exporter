# folders

A collection of files (attachments).

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)] | None) — Name of the folder.
- `id` (int64) — The unique identifier for a folder record.
- `full_name` (bounded_str | None) — Full path of the folder.
- `deleted_at` (datetime | None) — Timestamp when this record was deleted. If the record has not been deleted the value will be NULL.
- `created_at` (datetime) — Timestamp of when a folders record was created.
- `updated_at` (datetime) — Timestamp of when a folders record was updated.
- `workflow_state` (folders__workflow_state) — In this context the workflow state indicates the visibility of the folder.
  - values: `active`, `deleted`, `hidden`, `private`, `visible`
- `unlock_at` (datetime | None) — Indicates the date at which this folder should become accessible.
- `lock_at` (datetime | None) — Indicates the date at which this folder should no longer be accessible.
- `context_id` (accounts | courses | groups | users) — The unique identifier for the folders's context (account, course, user).
- `context_type` (folders__context_type) — The type of the object represented by context_id.
  - values: `Account`, `Course`, `Group`, `User`
- `locked` (bool | None) — Indicates if the folder is currently accessible [NULL=false].
- `cloned_item_id` (cloned_items | None) — Unique identifier of the folder that this folder was cloned from.
- `submission_context_code` (Annotated[str, MaxLength(255)] | None) — A value indicating the context to which this folder should be submitted if it is for a submission.
- `parent_folder_id` (folders | None) — Id of the parent folder.
- `unique_type` (folders__unique_type | None) — Value indicating what kind of files are stored in this folder. NULL is the most common value, meaning this is a standard folder. media is a special case where media files are stored.
  - values: `media`, `student annotation documents`, `icon maker icons`, `buttons and icons`
- `position` (int32 | None) — An integer value used for sorting the order in which the folder is listed.
