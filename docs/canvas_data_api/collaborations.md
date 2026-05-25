# collaborations

This table contains attributes related to collaborations.

**PK:** `id`

## Columns

- `id` (int64) — The ID of the collaboration.
- `collaboration_type` (Annotated[str, MaxLength(255)] | None) — The type of the collaboration.
- `document_id` (Annotated[str, MaxLength(255)] | None) — The ID of the document.
- `user_id` (users | None) — The ID of the user.
- `context_id` (None | accounts | groups | courses) — The ID of the context.
- `context_type` (collaboration__context_type | None) — The type of the context.
- `url` (Annotated[str, MaxLength(255)] | None) — The URL of the collaboration.
- `uuid` (Annotated[str, MaxLength(255)] | None) — The UUID of the collaboration.
- `data` (json | None) — The data of the collaboration.
- `created_at` (datetime) — The date this collaboration was created.
- `updated_at` (datetime) — The date this collaboration was updated.
- `description` (bounded_str | None) — The description of the collaboration.
- `title` (Annotated[str, MaxLength(255)]) — The title of the collaboration.
- `workflow_state` (Annotated[str, MaxLength(255)]) — The workflow state of the collaboration.
- `deleted_at` (datetime | None) — The date this collaboration was deleted.
- `context_code` (Annotated[str, MaxLength(255)] | None) — The context code of the collaboration.
- `type` (Annotated[str, MaxLength(255)] | None) — The type of the collaboration.
- `resource_link_lookup_uuid` (Annotated[str, MaxLength(255)] | None) — The UUID of the resource
