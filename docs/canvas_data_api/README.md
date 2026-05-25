# Canvas Data 2 (DAP) — Canvas namespace reference

Concise schema notes for every table in the Canvas namespace of [Instructure DAP](https://developerdocs.instructure.com/services/dap/dataset/dataset-namespaces/dataset-canvas). One file per table — load just what a task needs instead of the multi-MB upstream page.

The Canvas namespace is the operational Canvas database (not analytics). DAP delivers it into a Postgres warehouse where each table here is a Postgres table under a configurable schema (e.g. `canvas`).

## Folder contents

- `README.md` — this file.
- `<table_name>.md` — one schema reference per table (95 total). Sourced from upstream DAP docs; table list mirrors the namespace exactly.
- `query_patterns.md` — postgres patterns for working against this schema (scoping shapes, soft-delete rules, schema interpolation safety, indexing notes, JSON casting).

## Per-table file format

Each `<table>.md` contains:

1. The table's one-line purpose from upstream docs.
2. `**PK:** <column>` — primary key.
3. `## Columns` — every column listed as `` - `name` (type) — description ``, with enum members inlined as a sub-bullet `- values: ...` for any column whose type is an enum.

## Type notation

Types mirror DAP's Python annotations:

- Scalars: `int64`, `int32`, `bool`, `float64`, `datetime`, `date`, `str`, `json`
- Bounded strings: `Annotated[str, MaxLength(N)]` and the alias `bounded_str`
- JSON-bearing strings: `Annotated[bounded_str, JsonStringToJsonObject()]` (delivered as text but valid JSON; cast to `jsonb` in postgres to query into them)
- FK columns: the type is the referenced table name, e.g. `(courses)` means an `int64` FK to `courses.id`. A pipe-separated list (`courses | accounts | users`) means polymorphic — disambiguate via the sibling `*_type` column.
- Enums: `<table>__<column>` (e.g. `assignments__workflow_state`). Members are listed inline in the column's sub-bullet, and the full type is also defined upstream at the [dataset-canvas-types](https://developerdocs.instructure.com/services/dap/dataset/dataset-namespaces/dataset-canvas/dataset-canvas-types) page.
- Nullable: `| None` suffix on the type.

## Conventions across the namespace

- **Soft-delete:** every table has `workflow_state` (or `file_state` for `attachments`). Deleted rows remain present with state `'deleted'`.
- **Polymorphic owner pattern:** tables that can belong to multiple parent types use `(context_id, context_type)`. The same `context_id` value can refer to courses, accounts, users, etc.; disambiguate via `context_type`. **Always include `context_type` in the WHERE clause** when filtering by `context_id`.
- **Direct FK pattern:** when a table only ever belongs to courses, the column is named `course_id` (e.g. `course_sections`) and there is no `context_type`.
- **Per-context scoping:** `quizzes`, `context_modules`, and a few others scope by `context_id` alone (their semantic owner is always a course; `context_type` is implicit or absent).
- **`content_tags` is heavily polymorphic** — it powers module items, outcome alignments, and outcome-group hierarchy. Filter by `tag_type` and `content_type` to disambiguate.
- **Enum sentinel:** every enum has an `unspecified` member with value `__dap_unspecified__` representing "value present in source but not yet declared in the schema". Treat as unknown.

## Source

Generated from the upstream Canvas DAP namespace docs as of 2026-05-10:

- Tables and columns: <https://developerdocs.instructure.com/services/dap/dataset/dataset-namespaces/dataset-canvas>
- Enum members: <https://developerdocs.instructure.com/services/dap/dataset/dataset-namespaces/dataset-canvas/dataset-canvas-types>

To refresh, re-fetch both upstream pages and regenerate.
