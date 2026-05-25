# wiki_pages

Stores text data that is linked to a wiki and a course. Also known as Pages. Pages store content and educational resources that are part of a course or group but don't necessarily belong in an assignment. Pages can include text, video, and links to files and other course or group content. Pages can also be linked to other pages. They can also be used as a collaboration tool for course or group wikis where only specific users can have access. Canvas keeps the entire history of the page to account for changes over time.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a wiki page record.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime) — Timestamp showing when a wiki_pages record was created.
- `updated_at` (datetime) — Timestamp showing when a wiki_pages record was updated.
- `workflow_state` (wiki_pages__workflow_state) — The state of a wiki page.
  - values: `active`, `deleted`, `post_delayed`, `unpublished`
- `context_id` (courses | groups) — The unique identifier for the context of wiki_pages (account, course, user).
- `context_type` (wiki_pages__context_type) — The type of the object represented by context_id .
  - values: `Course`, `Group`
- `assignment_id` (assignments | None) — Assignment identifier when using wiki_page assignment type for an assignment.
- `migration_id` (Annotated[str, MaxLength(255)] | None) — An identifier used by the Blueprint system to match with the blueprint content.
- `wiki_id` (wikis) — The unique identifier of an associated wiki record.
- `old_assignment_id` (assignments | None) — An old assignment identifier.
- `todo_date` (datetime | None) — Date to set when setting this page as student to-do.
- `editing_roles` (Annotated[str, MaxLength(255)] | None) — CSV list of the roles that are allowed to edit this page. Possible values are teachers , students , public .
- `revised_at` (datetime | None) — Timestamp showing when page was last revised.
- `body` (bounded_str | None) — The body of the wiki page record (includes html tags).
- `url` (bounded_str | None) — The HTML body of the page.
- `title` (Annotated[str, MaxLength(255)] | None) — The name of the wiki page record.
- `protected_editing` (bool | None) — Editing protection for the wiki page. It is false by default.
- `could_be_locked` (bool | None) — True if the wiki page can be locked. This prevents it from being visible to others until ready.
