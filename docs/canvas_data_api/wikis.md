# wikis

Links a course to its wiki pages. There's only ever one per course, it is not highly used any longer, Wiki pages object is linked directly to a course now.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a wiki record.
- `created_at` (datetime) — Timestamp showing when a wikis record was created.
- `updated_at` (datetime) — Timestamp showing when a wikis record was updated.
- `front_page_url` (bounded_str | None) — Captures the URL of the front page (wiki page) record if one exists.
- `has_no_front_page` (bool | None) — Flag to determine if a course's wiki has a front page or not. No front page == true.
- `title` (Annotated[str, MaxLength(255)] | None) — The title of the wiki.
