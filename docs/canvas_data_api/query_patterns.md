# Postgres query patterns for DAP Canvas

Patterns for querying the DAP Canvas namespace from Postgres. Schema-level reference — table-specific column lists live in each `<table>.md`.

## Schema interpolation

Postgres parameter binding can't substitute schema or table names, so the schema name has to be string-interpolated into SQL:

```python
sql = "SELECT * FROM {db}.courses WHERE id = %(course_id)s".format(db=schema)
cur.execute(sql, {"course_id": course_id})
```

The `{db}` substitution is plain Python string formatting — treat the value as code; never accept untrusted input. Only the parameterized values (`%(course_id)s`) are safe to bind from user input.

If you need to switch schemas dynamically, prefer setting `search_path` on the connection over re-formatting every query:

```python
cur.execute("SET LOCAL search_path = %s", [schema])
# now references like FROM courses (no {db}) resolve correctly
```

## Scoping a query to a single course

Tables in the namespace fall into one of four scoping shapes. Knowing which shape a table uses is most of the work in writing a correct course-scoped query.

### 1. Direct course id (top-level)

The table _is_ a course, or has a non-polymorphic `course_id`.

```sql
WHERE id = %(course_id)s                                          -- courses
WHERE course_id = %(course_id)s AND workflow_state != 'deleted'   -- course_sections
```

Tables: `courses`, `course_sections`.

### 2. Polymorphic owner — `(context_id, context_type)`

The table can belong to courses, accounts, users, groups, etc. **Always pin `context_type`**, otherwise course id `42` will collide with account id `42`.

```sql
WHERE context_id = %(course_id)s
  AND context_type = 'Course'
  AND workflow_state != 'deleted'
```

Tables that fit this shape include `wiki_pages`, `assignments`, `assignment_groups`, `discussion_topics`, `attachments` (uses `file_state` instead of `workflow_state`), `folders`, `rubrics`, `rubric_associations`, `context_external_tools`, `grading_standards`, `learning_outcome_groups`, `calendar_events`, `content_tags`. Always check the table's column list — the polymorphic `context_id` may accept several owner types.

### 3. Implicit course owner — `context_id` only

A few tables scope by `context_id` alone. The schema does carry `context_type`, but in practice these tables only exist within courses.

```sql
WHERE context_id = %(course_id)s AND workflow_state != 'deleted'
```

Tables: `quizzes`, `context_modules`. Including `AND context_type = 'Course'` is still correct and slightly more defensive.

### 4. Join through a parent

Child tables that don't carry the course id directly. Filter by joining to the parent that does.

```sql
-- quiz_questions / quiz_groups (parent: quizzes)
JOIN {db}.quizzes q ON q.id = qq.quiz_id
WHERE q.context_id = %(course_id)s

-- assignment_overrides (parent: assignments)
JOIN {db}.assignments a ON a.id = ao.assignment_id
WHERE a.context_id = %(course_id)s AND a.context_type = 'Course'

-- enrollment_term (one row per course)
JOIN {db}.courses c ON c.enrollment_term_id = et.id
WHERE c.id = %(course_id)s
```

A subquery in `IN (...)` is also fine and sometimes faster than a JOIN — use whichever the optimizer prefers.

## Soft-delete filter — pick the right column

| Table | Column | Excluded value |
| --- | --- | --- |
| `attachments` | `file_state` | `'deleted'` |
| everything else | `workflow_state` | `'deleted'` |

Other state values (`published`, `unpublished`, `available`, `active`, `post_delayed`, `locked`, etc.) represent live rows. See each table's enum docs for the full member list.

## `content_tags` polymorphism

`content_tags` is reused for several distinct purposes. Always disambiguate with `tag_type` and `content_type`:

| Use | `tag_type` | `content_type` |
| --- | --- | --- |
| Module items | `context_module` | the linked content type (`Assignment`, `Attachment`, `WikiPage`, `Quizzes::Quiz`, `DiscussionTopic`, `ContextExternalTool`, `ContextModuleSubHeader`, `ExternalUrl`, ...) |
| Outcome alignments | `learning_outcome_association` | `LearningOutcome` (the outcome attached to the course/assignment) |
| Outcome-group hierarchy | `learning_outcome` | `LearningOutcome` or `LearningOutcomeGroup` (membership in a group) |

Without both filters, queries will return cross-purpose rows and break joins downstream.

## Postgres performance notes

DAP doesn't ship a guaranteed index inventory — check `\d+ canvas.<table>` in your warehouse to see what's actually there. The high-leverage indexes for course-scoped reads are:

| Table | Useful index |
| --- | --- |
| Polymorphic-owner tables (`wiki_pages`, `assignments`, `discussion_topics`, `attachments`, `rubrics`, ...) | composite on `(context_type, context_id)` |
| `quizzes`, `context_modules` | `(context_id)` |
| `course_sections` | `(course_id)` |
| `quiz_questions`, `quiz_groups` | `(quiz_id)` |
| `assignment_overrides` | `(assignment_id)` |
| `content_tags` | `(context_module_id)` for module-item lookups; `(context_type, context_id, tag_type)` for outcome lookups |
| `courses` | PK on `id` is sufficient |

If a query is slow, run `EXPLAIN (ANALYZE, BUFFERS)` against it — DAP replication uses standard btree indexes, no surprises.

## JSON columns

Several tables store JSON in `bounded_str` annotated with `JsonStringToJsonObject()` — DAP delivers them as text, but they are valid JSON. To query inside them in postgres, cast first:

```sql
SELECT (settings::jsonb)->>'restrict_quantitative_data'
FROM canvas.courses
WHERE id = %(course_id)s
```

Common JSON-bearing columns: `courses.settings`, `courses.tab_configuration` (YAML-as-JSON), `assignments.turnitin_settings`, `assignment_groups.rules`, `content_tags.link_settings`. Cast at read time rather than baking knowledge of their shape into the SQL.

## Datetime semantics

All `datetime` columns are UTC. Postgres types are `timestamp with time zone` after replication; psycopg returns `datetime` objects with `tzinfo=timezone.utc`. Don't strip tzinfo when serializing; ISO-8601 with offset is what most consumers expect.

## NULL handling

DAP nullables are typed as `<type> | None`. `WHERE col = 'X'` evaluates to NULL (not TRUE) for NULL rows, so include `OR col IS NULL` if you want to keep them. Most discriminator columns (`workflow_state`, `context_type`, `set_type`, `tag_type`) are non-nullable, so direct equality is safe — check the column's type annotation in `<table>.md` before assuming.
