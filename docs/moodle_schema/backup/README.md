# Moodle `.mbz` backup XML reference

Digested from each activity / qtype / subplugin's upstream **backup plugin**
code in `moodle/moodle@v4.5.11`. **This is the source of truth for `.mbz`
element names and tree structure** — `install.xml` (one level up in this
folder) is **not**, it only describes the DB schema. See the warning in
`../README.md` for why this distinction matters.

**Scope: exhaustive.** Every core Moodle 4.5.11 plugin that writes XML into
a `.mbz` is digested here — not just the ones our emitter writes today.
That covers all 24 core activity modules, all 18 core question types
(including the 2 that have no backup file), both advanced grading forms,
every subplugin that produces stored XML, both blocks with backup
stepslibs, and all course-/activity-scope shared XML files. The upstream
PHP remains authoritative; fetch it whenever a digest looks stale (commands
at the bottom).

## Layout

```
backup/
├── README.md                       ← you are here
├── conventions.md                  ← primitives: backup_nested_element, set_source_alias, annotate_files, encoders, activity envelope
│
├── ─ shared / cross-scope XML files ─
├── moodle_backup_xml.md            ← THE manifest — every directory and activity must be listed here
├── course_xml.md                   ← course.xml (course-level metadata, format, custom fields)
├── section_xml.md                  ← section.xml per section (sequence + visibility)
├── module_xml.md                   ← module.xml per cm (visibility, completion, availability)
├── files_xml.md                    ← files.xml — global file index
├── inforef_xml.md                  ← inforef.xml per scope — id-remap manifest
├── roles_xml.md                    ← roles.xml (per-context overrides + final definitions)
├── gradebook_xml.md                ← gradebook.xml (course-level grade structure)
├── grades_xml.md                   ← per-activity grades.xml (activity grade item + rows)
├── grading_xml.md                  ← per-activity grading.xml (advanced grading: rubric, guide)
├── questions_xml.md                ← per-activity questions.xml (categories → bank_entry → version → question → plugin_qtype_*)
├── scales_xml.md                   ← scales.xml — custom grading scales
├── outcomes_xml.md                 ← outcomes.xml — grade outcomes
├── groups_xml.md                   ← groups.xml — groups + groupings
├── block_xml.md                    ← block.xml per block instance (generic envelope)
├── completion_xml.md               ← completion.xml at .mbz root — course completion criteria + aggregation
├── calendar_xml.md                 ← calendar.xml at course-task AND per-activity scopes
├── filters_xml.md                  ← filters.xml at course-task AND per-activity scopes
├── badges_xml.md                   ← badges.xml at .mbz root — course badges, criteria, manual awards
├── competencies_xml.md             ← competencies.xml — course/activity competency framework links
│
├── ─ activity modules (all 24 core) ─
├── mod_assign.md                   ← assign.xml (also produces grading.xml when rubric/guide is selected)
├── mod_bigbluebuttonbn.md          ← bigbluebuttonbn.xml
├── mod_book.md                     ← book.xml — chapters + tags
├── mod_chat.md                     ← chat.xml — chat rooms + messages
├── mod_choice.md                   ← choice.xml — single-question vote
├── mod_data.md                     ← data.xml — database fields + records + tags
├── mod_feedback.md                 ← feedback.xml — survey items + (suppressed) completions
├── mod_folder.md                   ← folder.xml — file collection
├── mod_forum.md                    ← forum.xml
├── mod_glossary.md                 ← glossary.xml — entries + aliases + ratings
├── mod_h5pactivity.md              ← h5pactivity.xml — H5P content package
├── mod_imscp.md                    ← imscp.xml — IMS content package (legacy)
├── mod_label.md                    ← label.xml
├── mod_lesson.md                   ← lesson.xml — branching pages + answers
├── mod_lti.md                      ← lti.xml — external tool launches (encrypted secrets)
├── mod_page.md                     ← page.xml
├── mod_quiz.md                     ← quiz.xml (uses questions_xml.md)
├── mod_resource.md                 ← resource.xml
├── mod_scorm.md                    ← scorm.xml — SCO tree (4.x track-data schema)
├── mod_subsection.md               ← subsection.xml (Moodle 4.5+ section delegate)
├── mod_survey.md                   ← survey.xml — fixed survey templates
├── mod_url.md                      ← url.xml
├── mod_wiki.md                     ← wiki.xml — subwikis + pages + versions
├── mod_workshop.md                 ← workshop.xml — submissions + assessments (5 subplugin hooks)
│
├── ─ question types (subtrees inside questions.xml — all 18 in core) ─
├── qtype_calculated.md
├── qtype_calculatedmulti.md        ← (empty subclass — structure identical to qtype_calculated)
├── qtype_calculatedsimple.md       ← (empty subclass — structure identical to qtype_calculated)
├── qtype_ddimageortext.md          ← drag-drop onto image background
├── qtype_ddmarker.md               ← drag-drop geometric markers onto image
├── qtype_ddwtos.md                 ← drag-drop words into sentence
├── qtype_description.md            ← special: no backup plugin file
├── qtype_essay.md
├── qtype_gapselect.md              ← select missing words
├── qtype_match.md
├── qtype_missingtype.md            ← special: never emitted; restore-side placeholder for unknown qtypes
├── qtype_multianswer.md
├── qtype_multichoice.md
├── qtype_numerical.md
├── qtype_ordering.md               ← (added to core in 4.5)
├── qtype_random.md                 ← special: restore-only plugin file; modern slots use <question_set_reference> in mod_quiz
├── qtype_randomsamatch.md          ← random short-answer matching
├── qtype_shortanswer.md
├── qtype_truefalse.md
│
├── ─ advanced grading forms (subtrees inside grading.xml) ─
├── gradingform_rubric.md           ← <plugin_gradingform_rubric_definition> + instance subtrees
├── gradingform_guide.md            ← <plugin_gradingform_guide_definition> + instance subtrees
│
├── ─ subplugin / plugin family overviews ─
├── assign_subplugins.md            ← assignsubmission_* + assignfeedback_* (consolidated overview)
├── quizaccess_subplugins.md        ← quizaccess_* (mostly empty; only seb has stored data)
├── qbank_subplugins.md             ← qbank_* (only comment + customfields ship backup files)
├── format_plugins.md               ← format_* (none ship a backup file in 4.5.11; identity via <format>)
│
├── ─ per-subplugin detail (the families above, expanded) ─
├── assignsubmission_file.md        ← file submission config + per-submission file blobs
├── assignsubmission_onlinetext.md  ← onlinetext config + per-submission HTML
├── assignfeedback_comments.md      ← inline feedback comments
├── assignfeedback_editpdf.md       ← annotated-PDF feedback (annotations + stamps + page rotations)
├── assignfeedback_file.md          ← file-feedback config + per-grade files
├── quizaccess_seb.md               ← Safe Exam Browser quiz-access config
├── qbank_comment.md                ← per-question comments (course content)
├── qbank_customfields.md           ← per-question custom-field values
│
└── ─ blocks (only 2 core blocks have backup stepslibs) ─
    ├── block_html.md               ← HTML block (configdata-only, plus content file area)
    └── block_rss_client.md         ← RSS client block (writes its own rss_client.xml alongside block.xml)
```

## How to read each per-module / per-qtype file

Every file follows the same shape:

1. **Source** — the upstream PHP file path (so you can fetch and diff).
2. **Output file** — which file inside the `.mbz` this writes (e.g. `quiz.xml`).
3. **Tree** — ASCII drawing of the element hierarchy.
4. **Element → source mapping** — one table per `backup_nested_element`, listing each child element and the DB column / table it pulls from.
5. **Source aliases** — places where the XML element name differs from the DB column. Read these carefully; they're the most common trap.
6. **File areas** — `annotate_files()` calls. Tells you which `mod_<x>/<area>` blobs end up in `files.xml`.
7. **Scope** — what's "course content" (we emit) vs. "student data" (we suppress because we export pre-enrolment courses).

## Cross-cutting traps (read these even if you skip the per-file detail)

### 0. Element names that don't follow the table name

The `gradingform_*` plugins are the worst offenders. The DB tables are
`gradingform_rubric_criteria`, `gradingform_guide_criteria`, etc. — but
the backup XML elements are:

| Plugin | Wrapper element | Item element |
|---|---|---|
| `gradingform_rubric` | `<criteria>` (no `rubric_` prefix at all) | `<criterion>` |
| `gradingform_guide` | `<guidecriteria>` (run-together, no underscore) | `<guidecriterion>` |
| `gradingform_guide` | `<guidecomments>` | `<guidecomment>` |

Two sibling plugins, two different naming conventions. There's no rule —
read `gradingform_rubric.md` / `gradingform_guide.md` whenever you touch
advanced grading. Misnaming silently drops the criteria on restore,
leaving the assignment with the grading method selected but no grading
rules.

### 1. Source aliases hide column-name ≠ element-name mismatches

`set_source_alias($db_column, $xml_element)` renames a DB column on its way
into the XML. If you go by `install.xml` (DB column names) instead of the
stepslib (which uses the alias's *element* name), you write the wrong tag
and the field silently drops on restore. Catalogue of every alias across
every plugin digested in this folder:

| Where | DB column | XML element |
|---|---|---|
| `section.xml` | `course_sections.section` | `<number>` |
| `section.xml` | `course_sections.availability` | `<availabilityjson>` |
| `mod_quiz` / `quiz.xml` | `quiz.attempts` | `<attempts_number>` |
| `mod_quiz` / `quiz.xml` | `quiz_grades.grade` | `<gradeval>` |
| `mod_quiz` / `quiz.xml` | `quiz_attempts.attempt` | `<attemptnum>` |
| `mod_forum` / `forum.xml` | `rating.rating` | `<value>` |
| `mod_data` / `data.xml` | `rating.rating` | `<value>` |
| `mod_glossary` / `glossary.xml` | `rating.rating` | `<value>` |
| `mod_glossary` / `glossary.xml` | `glossary_alias.alias` | `<alias_text>` |
| `mod_chat` / `chat.xml` | `chat_messages.message` | `<message_text>` |
| `mod_chat` / `chat.xml` | `chat_messages.issystem` | `<system>` |
| `mod_lesson` / `lesson.xml` | `lesson_answers.answer` | `<answer_text>` |
| `questions.xml` (qtype answers) | `question_answers.answer` | `<answertext>` |
| `questions.xml` (calculated dataset items) | `question_dataset_items.itemnumber` | `<number>` |

If you ever add an emitter for a column listed here, use the **right-hand**
name in the XML, not what `install.xml` shows.

> `rating.rating` → `<value>` is reused by every mod that exposes ratings —
> currently forum, data, glossary. If you add ratings to a new mod, expect
> the same alias.
> `lesson_answers.answer` → `<answer_text>` (with underscore) is **not** the
> same alias as `question_answers.answer` → `<answertext>` (no underscore).
> Easy to confuse.

### 1a. Upstream-typo element names (silent traps, not `set_source_alias`)

These look like aliases but aren't — they're plain misspellings baked into
upstream stepslibs that we have to mirror byte-for-byte to round-trip
through restore. Don't "fix" them.

| Where | DB column | XML element (typo) | Notes |
|---|---|---|---|
| `mod_book` / `book.xml` | `book_chapters.timecreated` | `<timemcreated>` | extra `m` — only on chapter rows, not on the book itself |
| `mod_survey` / `survey.xml` | `survey_analysis.notes` parent | `<analys>` | singular-form typo for the analysis wrapper |
| `mod_scorm` / `scorm.xml` | `scorm_scoes.refrencedobjective` | `<refrencedobjective>` | column AND element both misspelled (`refrenced` not `referenced`) |
| `mod_bigbluebuttonbn` / `bigbluebuttonbn.xml` | `bigbluebuttonbn.headless` | `<headlesss>` | three s's in the element, one in the column |

### 2. `questions.xml` is one shared tree across all qtypes

Every quiz activity emits its own `quiz.xml`, but **all question content
lives in a single `questions.xml`** at the activity-task scope (see
`questions_xml.md`). The path from the file root down to a single question
is deep:

```
question_categories > question_category > question_bank_entries > question_bank_entry
  > question_version > question_versions > questions > question > plugin_qtype_<qt>_question
```

Note the **`<question_version>` (singular wrapper) → `<question_versions>`
(plural inner)** pair — easy to flip. This entire layer was introduced by
Moodle 4.0's qbank refactor; older Moodle 3.x docs/examples won't show it.

### 3. `plugin_qtype_<qt>_question` is the wrapper, not `<qt>` directly

Each qtype's plugin class wraps its DB-table data in
`<plugin_qtype_<qtypename>_question>` (this is `get_recommended_name()` in
the abstract `backup_qtype_plugin`). Inside, you'll usually find:

- `<answers>` (when the qtype uses `question_answers` — most of them)
- `<numerical_units>` / `<numerical_options>` (numerical + calculated)
- `<dataset_definitions>` (calculated + calculatedmulti + calculatedsimple)
- `<drags>` / `<drops>` (ddimageortext, ddmarker)
- The qtype's own options element, named `<{qtypename}>` (e.g. `<multichoice>`, `<essay>`, `<truefalse>`) sourced from `qtype_<qt>_options` or `question_<qt>`.

Three qtypes never emit a `<plugin_qtype_*_question>` wrapper at all:

- `qtype_description` — no `backup/` dir; the bare `<question>` row carries everything (see `qtype_description.md`).
- `qtype_random` — only a `restore_` plugin exists; modern Moodle 4.x captures random behaviour via `<question_set_reference>` in `mod_quiz` slots, not a stored question (see `qtype_random.md` + `mod_quiz.md`).
- `qtype_missingtype` — no `backup/` dir; restore-side placeholder for unknown qtypes, never authored (see `qtype_missingtype.md`).

### 4. The outer `<activity ...>` envelope

Every per-mod file (`label.xml`, `quiz.xml`, …) is wrapped in:

```xml
<activity id="..." moduleid="..." modulename="..." contextid="...">
  <{modulename}>...</{modulename}>
</activity>
```

The wrapper comes from `prepare_activity_structure()` in the base
`backup_activity_structure_step`, not from the per-mod stepslib. The
per-mod stepslib defines only the inner `<{modulename}>` content.

### 5. Content-link encoders rewrite intra-Canvas URLs

Each activity's `backup_<mod>_activity_task::encode_content_links()` runs
over HTML before it's written, replacing absolute URLs like
`<wwwroot>/mod/quiz/view.php?id=42` with sentinels like
`$@QUIZVIEWBYID*42@$`. On restore, the matching `decode_content_links`
rewrites them to the new course's URLs. **We don't run this encoder on the
export side** — our HTML comes from Canvas, not Moodle — but be aware that
a `.mbz` produced by Moodle itself will contain these sentinels in body
text and they're *not* element names you should mimic.

The full sentinel families per mod are catalogued in each `mod_*.md`'s
activity-task section. A few notable multi-group cases:

- `mod_data` ships a two-arg sentinel `$@DATAVIEWRECORD*<dataid>*<recordid>@$`.
- `mod_quiz` ships per-attempt and per-review sentinels.
- Several mods ship both `*INDEX` (course index) and `*VIEWBYID` (instance) sentinels.

### 6. Scopes beyond the per-mod tree

Six XML files we cover live at the **.mbz root**, not inside `activities/`
or `course/`:

- `moodle_backup.xml` (manifest)
- `files.xml` (global file index)
- `scales.xml`, `outcomes.xml`, `groups.xml`, `roles.xml`
- `completion.xml` (course completion — scheduled in `backup_final_task`, not `backup_course_task`)
- `badges.xml` (also scheduled in `backup_final_task`)

`calendar.xml` and `filters.xml` exist at **two scopes**: the course task
(course-wide rows) and each activity task (activity-specific rows). Both
shapes are documented in their respective `*_xml.md` files.

## Refresh

Source is upstream Moodle pinned to `v4.5.11`. To re-verify any single
file, fetch directly:

```sh
TAG=v4.5.11
# Activity backup stepslib (the main XML tree definition):
gh api "repos/moodle/moodle/contents/mod/<mod>/backup/moodle2/backup_<mod>_stepslib.php?ref=$TAG" \
  --jq .content | base64 -d
# Activity task (envelope, file name, content encoders):
gh api "repos/moodle/moodle/contents/mod/<mod>/backup/moodle2/backup_<mod>_activity_task.class.php?ref=$TAG" \
  --jq .content | base64 -d
# Question-type plugin (the qtype-specific subtree inside questions.xml):
gh api "repos/moodle/moodle/contents/question/type/<qt>/backup/moodle2/backup_qtype_<qt>_plugin.class.php?ref=$TAG" \
  --jq .content | base64 -d
# Parent qtype plugin (shared answers/units/options/datasets helpers):
gh api "repos/moodle/moodle/contents/backup/moodle2/backup_qtype_plugin.class.php?ref=$TAG" \
  --jq .content | base64 -d
gh api "repos/moodle/moodle/contents/backup/moodle2/backup_qtype_extrafields_plugin.class.php?ref=$TAG" \
  --jq .content | base64 -d
# Advanced-grading form plugin (rubric / guide subtrees inside grading.xml):
gh api "repos/moodle/moodle/contents/grade/grading/form/<form>/backup/moodle2/backup_gradingform_<form>_plugin.class.php?ref=$TAG" \
  --jq .content | base64 -d
# Assign subplugin (submission or feedback):
gh api "repos/moodle/moodle/contents/mod/assign/submission/<x>/backup/moodle2/backup_assignsubmission_<x>_subplugin.class.php?ref=$TAG" \
  --jq .content | base64 -d
gh api "repos/moodle/moodle/contents/mod/assign/feedback/<x>/backup/moodle2/backup_assignfeedback_<x>_subplugin.class.php?ref=$TAG" \
  --jq .content | base64 -d
# Quizaccess subplugin:
gh api "repos/moodle/moodle/contents/mod/quiz/accessrule/<x>/backup/moodle2/backup_quizaccess_<x>_subplugin.class.php?ref=$TAG" \
  --jq .content | base64 -d
# Qbank subplugin:
gh api "repos/moodle/moodle/contents/question/bank/<x>/backup/moodle2/backup_qbank_<x>_plugin.class.php?ref=$TAG" \
  --jq .content | base64 -d
# Block:
gh api "repos/moodle/moodle/contents/blocks/<x>/backup/moodle2/backup_<x>_block_task.class.php?ref=$TAG" \
  --jq .content | base64 -d
# Shared questions.xml + grading.xml + course-scope structure steps live in:
gh api "repos/moodle/moodle/contents/backup/moodle2/backup_stepslib.php?ref=$TAG" \
  --jq .content | base64 -d   # ~3200 lines; grep for backup_<thing>_structure_step
# Root tasks (completion + badges live here, not in backup_course_task):
gh api "repos/moodle/moodle/contents/backup/moodle2/backup_final_task.class.php?ref=$TAG" \
  --jq .content | base64 -d
gh api "repos/moodle/moodle/contents/backup/moodle2/backup_course_task.class.php?ref=$TAG" \
  --jq .content | base64 -d
gh api "repos/moodle/moodle/contents/backup/moodle2/backup_activity_task.class.php?ref=$TAG" \
  --jq .content | base64 -d
```

## Plugin families covered

Exhaustive coverage of every core Moodle 4.5.11 plugin family that produces
backup XML. If a family is here, the digest exists; if not (the `n/a`
rows), no backup XML is involved and the upstream code is irrelevant to
our emitter.

| Family | Coverage | Where in this folder |
|---|---|---|
| `mod_<x>` activity (all 24 core) | ✅ exhaustive | `mod_*.md` (one per mod) |
| `qtype_<x>` question types (all 18 core, incl. 3 special cases) | ✅ exhaustive | `qtype_*.md` + `questions_xml.md` |
| `gradingform_<x>` (rubric, guide) | ✅ exhaustive | `gradingform_*.md` + `grading_xml.md` |
| `assignsubmission_<x>` (file, onlinetext) — `comments` ships no backup file | ✅ all that have backup XML | `assignsubmission_*.md` + `assign_subplugins.md` overview |
| `assignfeedback_<x>` (comments, editpdf, file, offline) — `offline` ships no backup file | ✅ all that have backup XML | `assignfeedback_*.md` + `assign_subplugins.md` overview |
| `quizaccess_<x>` (only `seb` ships backup XML) | ✅ exhaustive | `quizaccess_seb.md` + `quizaccess_subplugins.md` overview |
| `qbank_<x>` (only `comment` + `customfields` ship backup XML) | ✅ exhaustive | `qbank_comment.md`, `qbank_customfields.md` + `qbank_subplugins.md` overview |
| `block_<x>` (only `html` + `rss_client` ship backup stepslibs at v4.5.11) | ✅ exhaustive for stepslib-carrying blocks | `block_html.md`, `block_rss_client.md` + `block_xml.md` envelope |
| `format_<x>` course formats | ✅ no backup XML at all in core | `format_plugins.md` — identity travels via `course.xml`'s `<format>` |
| Course-/activity-scope shared XML (course, section, module, files, inforef, roles, gradebook, grades, grading, questions, scales, outcomes, groups, block, moodle_backup, completion, calendar, filters, badges, competencies) | ✅ exhaustive | `*_xml.md` |
| `enrol_<x>` enrolment plugins | n/a — out of scope | No enrolments in our exports. Backup XML exists upstream (`backup_enrol_plugin`) but we don't emit. |
| `workshopform_<x>` / `workshopeval_<x>` (workshop form/eval subplugins) | partial — `mod_workshop.md` documents the 5 attach points | If we ever emit workshop activities, fetch `mod/workshop/{form,eval}/<x>/backup/moodle2/backup_*_subplugin.class.php`. |
| `ltisource_<x>` / `ltiservice_<x>` (LTI subplugins) | partial — `mod_lti.md` documents the attach points | Out of scope today; fetch `mod/lti/{source,service}/<x>/backup/moodle2/backup_*_subplugin.class.php` if you need to populate one. |
| `local_<x>`, `tool_<x>`, `report_<x>`, `theme_<x>`, `plagiarism_<x>`, `mnetservice_<x>` | n/a | Not relevant to course content. |

If anything in these digests looks stale on a future Moodle version, the
PHP wins. Update the digest in place.
