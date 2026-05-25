# Moodle 4.5.11 schema reference

Vendored copies of the Moodle database schema files that constrain what the
canvas-exporter Moodle emitter (`src/canvas_export/emitters/moodle/`) can write
into a `.mbz` backup. Used to answer **"is this column wide enough to hold the
Canvas value I'm about to write?"** without having to reach for upstream.

## ⚠️ install.xml is NOT the .mbz format

**Read this before you use these files to settle an "is this element named
right?" question.** The `*_install.xml` files in here describe the Moodle
**database schema** (column names, types, lengths, NOT NULL). They are the
authority for **what values fit**, and nothing more.

They are **not** the authority for the `.mbz` backup XML format. The Moodle
restore code does not read `install.xml` to parse a `.mbz` — it reads each
module's **backup plugin classes**. These define the XML tree the restore
walks: element names, nesting, which DB columns are emitted, which are
synthesised, which are renamed, which are skipped.

Sources of truth for `.mbz` element naming and structure, in order of
authority:

1. `backup/moodle2/backup_<mod>_stepslib.php` — defines the activity's main
   backup XML tree. Element names here are what `quiz.xml`, `forum.xml`,
   `assign.xml`, etc. actually contain. Look for `new backup_nested_element(
   '<name>', …)` calls.
2. `backup/moodle2/backup_<mod>_activity_task.class.php` — declares file
   areas, content encoders, top-level wiring.
3. `backup/moodle2/backup_<mod>_plugin.class.php` — subplugin hook used by
   plugin types that extend a parent backup (notably **question types**:
   `question/type/<qt>/backup/moodle2/backup_qtype_<qt>_plugin.class.php`
   is the authority for `<plugin_qtype_<qt>_question>` element names inside
   `questions.xml`, *not* the qtype's `install.xml`).
4. Matching `restore_<mod>_*` files — verify by checking what the restore
   side reads; element names must match.

**See [`backup/`](./backup/) for digested per-module / per-qtype reference
docs** distilled from the upstream PHP listed above (one md file per
activity module and per question type, with element-to-column mapping
tables, the source aliases that catch you out, and file-area declarations).
Start with [`backup/README.md`](./backup/README.md). The upstream PHP files
themselves are not vendored — `backup/README.md` has the `gh api` commands
to fetch each on demand for verification.

**Common failure mode this prevents:** picking an element name from
`install.xml`'s `<FIELD NAME="…">`, finding it works on a MySQL dev restore
(MySQL is forgiving), then watching a Postgres restore reject the backup or
silently drop a field because the real backup format uses a different name
(or wraps the value, or omits it, or renames on the way in). When debugging
"this field didn't restore," the answer is almost always in `stepslib` or
the qtype `plugin.class.php` — not `install.xml`. The `backup/` digests
catalogue every name-mismatch in our scope (e.g. `quiz.attempts` in the DB
becomes `<attempts_number>` in the XML).

## Provenance

Source: <https://github.com/moodle/moodle>, pinned to tag **`v4.5.11`** —
*not* the `MOODLE_405_STABLE` branch, which moves with each point release.
Production runs 4.5.11, so this is the schema that actually matters for
restore.

To recheck a single column on a different Moodle version, fetch directly
rather than trusting these vendored copies — they may have drifted.

## Layout

| Path | What |
|---|---|
| `mod/<modname>_install.xml` | One file per activity module we emit. Verbatim copy of `mod/<modname>/db/install.xml`. **DB schema, not the .mbz format** — answers "is this column wide enough?" and nothing else. |
| `question_types/<qtype>_install.xml` | Per-qtype options/answers tables (e.g., `qtype_multichoice_options`). `description` has no install.xml — it's a content-only type. |
| `gradingform/<form>_install.xml` | Per-advanced-grading-form options/criteria/levels tables. `rubric` and `guide` are vendored; their DB tables (`gradingform_rubric_*`, `gradingform_guide_*`) live entirely in these files (not `core_tables.md`). |
| `subplugins/<subplugin>_install.xml` | Per-subplugin tables. Vendored only for subplugins that ship their own DB tables: `assignsubmission_file`, `assignsubmission_onlinetext`, `assignfeedback_comments`, `assignfeedback_editpdf`, `assignfeedback_file`, `quizaccess_seb`. Other subplugins are either configuration-only or have no DB. |
| `core_tables.md` | Curated extract of `lib/db/install.xml` for the ~25 core tables the emitter touches directly (`course`, `course_sections`, `grade_items`, `grading_areas/definitions/instances`, `question`, `question_categories`, `question_bank_entries`, `question_versions`, `question_answers`, `question_hints`, `question_references`, `question_set_references`, …). The full core install.xml is ~5000 lines / ~250 tables and not vendored — fetch on demand if you need a table that isn't here. |
| `backup/` | **Digested .mbz backup format reference** distilled from upstream backup-plugin PHP. One md per activity / qtype / gradingform / subplugin family with element-to-column tables, source aliases, and file areas. The authority for **what the restore code reads**. Start at `backup/README.md`. |

## When to consult

Reach for `mod/`, `question_types/`, `core_tables.md` (DB schema) when:

- Adding or modifying anything under `src/canvas_export/emitters/moodle/`.
- You're about to write a value that came from Canvas into a Moodle XML field
  and want to know the column's `LENGTH=` and `NOTNULL=`.
- You suspect a Postgres restore is failing for a "value too long" reason —
  grep these files for the failing column name, find its `LENGTH`, and route
  the value through the `| max_chars(N)` Jinja filter at the render boundary
  (see `src/canvas_export/emitters/moodle/_render.py`).

Reach for **`backup/`** (the .mbz format digests) when:

- Adding a new XML element to any emitter and you need to know "is this the right element name?"
- Debugging a field that doesn't show up after restore (look for source aliases — `install.xml` won't reveal them).
- Adding a new qtype and you need to know what `<plugin_qtype_<name>_question>` should contain.
- Adding a file annotation and you need to know which `<component>/<area>` pairs are valid.

## Refresh

Per-file commands. Update tag if production Moodle moves.

```sh
TAG=v4.5.11
cd docs/moodle_schema

for mod in label page assign quiz forum url resource; do
  gh api "repos/moodle/moodle/contents/mod/$mod/db/install.xml?ref=$TAG" \
    --jq .content | base64 -d > "mod/${mod}_install.xml"
done

for qt in multichoice truefalse shortanswer numerical essay match multianswer calculated; do
  gh api "repos/moodle/moodle/contents/question/type/$qt/db/install.xml?ref=$TAG" \
    --jq .content | base64 -d > "question_types/${qt}_install.xml"
done

for form in rubric guide; do
  gh api "repos/moodle/moodle/contents/grade/grading/form/$form/db/install.xml?ref=$TAG" \
    --jq .content | base64 -d > "gradingform/${form}_install.xml"
done

# Subplugin install.xml files (only the ones that ship DB tables)
gh api "repos/moodle/moodle/contents/mod/assign/submission/file/db/install.xml?ref=$TAG"        --jq .content | base64 -d > "subplugins/assignsubmission_file_install.xml"
gh api "repos/moodle/moodle/contents/mod/assign/submission/onlinetext/db/install.xml?ref=$TAG"  --jq .content | base64 -d > "subplugins/assignsubmission_onlinetext_install.xml"
gh api "repos/moodle/moodle/contents/mod/assign/feedback/comments/db/install.xml?ref=$TAG"      --jq .content | base64 -d > "subplugins/assignfeedback_comments_install.xml"
gh api "repos/moodle/moodle/contents/mod/assign/feedback/editpdf/db/install.xml?ref=$TAG"       --jq .content | base64 -d > "subplugins/assignfeedback_editpdf_install.xml"
gh api "repos/moodle/moodle/contents/mod/assign/feedback/file/db/install.xml?ref=$TAG"          --jq .content | base64 -d > "subplugins/assignfeedback_file_install.xml"
gh api "repos/moodle/moodle/contents/mod/quiz/accessrule/seb/db/install.xml?ref=$TAG"           --jq .content | base64 -d > "subplugins/quizaccess_seb_install.xml"

# core_tables.md — see the refresh stanza inside that file.
# backup/ digests — refresh procedure in backup/README.md.
```

## Postgres-strict-vs-MySQL-lax hazards we currently guard against

Three classes of bug where Postgres-backed Moodle rejects values that MySQL
silently accepts (truncates / clamps / encodes around). All three are
neutralised at the template render boundary in
`src/canvas_export/emitters/moodle/_render.py`:

| Hazard | Filter / mechanism | Schema constraint |
|---|---|---|
| `CHAR(N)` overflow on Canvas-derived identifiers, titles, and answer text | `\| max_chars(N)` applied in every template that writes a Canvas-derived `CHAR(<=N)` field | `course.shortname` (255), `course.fullname` (254 — note off-by-one), `course.idnumber` (100), `mdl_label.name`, `mdl_course_sections.name`, `grade_items.itemname`, `assign.name`, `forum.name`, `page.name`, `quiz.name`, `resource.name`, `url.name`, `question.name`, `question_categories.name`, `qtype_match_subquestions.answertext` (all 255 unless noted) |
| `NUMERIC(P, S)` overflow on grades / marks | `\| max_number(P, S)` clamps to `10**(P-S) - 10**-S` and formats with `S` decimals | `grade_items.grademax` NUMBER(10,5), `question.defaultmark` NUMBER(12,7), `quiz.{sumgrades,grade}` NUMBER(10,5), `question_instances.maxmark` NUMBER(12,7), `question_answers.fraction` NUMBER(12,7) |
| `\x00` (and other XML 1.0 forbidden C0 control chars) in TEXT fields | `_XML_FORBIDDEN` translation table applied to every rendered template output in `render()` | every TEXT field; Postgres rejects with "invalid byte sequence for encoding UTF8" |

**Clip-and-warn pattern.** For most CHAR(N) fields the template silently truncates — the value is a display identifier (title, section name, course shortname) where loss past N chars is purely cosmetic. **`qtype_match_subquestions.answertext`** is the exception: matching right-side text can carry instructional content (especially in New Quizzes, where Canvas ships it as rich HTML), so `_render_match` in `qbank/mapping.py` emits a `log.warning` whenever an actual clip occurs, naming the question id and the original length. Operators grep run logs to find affected courses for instructor follow-up.

## Columns we **do not yet** write but should watch if scope grows

- `forum_discussions.name` (255) and `forum_posts.subject` (255) — only if
  we start emitting `<discussions>` / `<posts>` inside `forum.xml`. Today we
  put the discussion message in the forum `<intro>` and stop there.
- `forum_posts.attachment` CHAR(100) — same trigger; serialized attachment
  list, tight budget.
- `quiz_grade_items.name` (255) — multi-grade-item quizzes; not emitted today.
- `question_categories.idnumber` CHAR(100) — written as NULL today.
- `course_sections.component` CHAR(100) — written as NULL today.
- `resource_old.*` (legacy mod_resource shape) — limits 30–255. Modern
  `mod_resource` only today.
- Fixed enum columns we hard-code: `quiz.{preferredbehaviour,navmethod,overduehandling,browsersecurity}`,
  `assign.attemptreopenmethod`, `forum.type`, `qtype_essay_options.responseformat`,
  `qtype_multichoice_options.answernumbering`. Safe because the values are
  literal Moodle keywords, not Canvas data. If anything ever derives one of
  these from a Canvas value, validate against the Moodle-side allow-list
  before write — truncation here would produce an invalid enum, not just
  a too-long string.

Also: this whole class of bug is **invisible on MySQL-backed Moodle** (which
silently truncates). Tests passing on a MySQL dev box are not evidence that
the same backup will restore on the production Postgres instance.
