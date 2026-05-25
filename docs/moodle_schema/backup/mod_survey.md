# `mod_survey` — `survey.xml`

**Source:** `mod/survey/backup/moodle2/backup_survey_stepslib.php` →
`backup_survey_activity_structure_step::define_structure()` (79 lines).

**Output file:** `survey.xml`.

The legacy "Survey" activity — pre-canned research instruments
(`ATTLS`, `COLLES`, `CIQ` templates), not custom questionnaires. Newer
deployments use `mod_feedback` or `mod_questionnaire` instead, but
`mod_survey` is still in Moodle core. The question list is hard-coded in
`mod/survey/db/install.php` and the activity row only references the
template plus three free-text fields.

The stepslib reads `userinfo` but **does not gate the answer/analysis
sub-trees on it** — the source-table assignments run unconditionally.
That's a Moodle quirk: `survey_answers` and `survey_analysis` are
emitted whenever they exist, regardless of the `userinfo` setting. We
still treat them as student data and never populate them.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <survey id>
    name, intro, introformat, template,
    questions, days, timecreated, timemodified, completionsubmit

    ── student data (always emitted upstream, we suppress) ──
    <answers>
      <answer id>
        userid, question, time, answer1, answer2

    <analysis>
      <analys id>                       ⚠️ element is <analys> (singular) — typo in core
        userid, notes
```

## `<survey>` element → source mapping

Source: `set_source_table('survey', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `survey.id` | activity id |
| `<name>` | `survey.name` | CHAR(255) |
| `<intro>` | `survey.intro` | TEXT |
| `<introformat>` | `survey.introformat` | |
| `<template>` | `survey.template` | int — FK → `survey` template id (the built-in ATTLS/COLLES/CIQ rows) |
| `<questions>` | `survey.questions` | TEXT — comma-separated `survey_questions.id` list. Carried verbatim. |
| `<days>` | `survey.days` | int — historical "days" field (unused in 4.x) |
| `<timecreated>`, `<timemodified>` | same | unix ts |
| `<completionsubmit>` | `survey.completionsubmit` | bool — activity-completion on submit |

Note: the `survey_questions` table itself (the actual question text /
options) is **not** backed up here — it's a fixed install-time dataset.
Restore relies on the destination Moodle having the same standard
template rows already in place. Cross-version migrations of survey
content are not supported.

## `<answer>` → source mapping

Source: `set_source_table('survey_answers', ['survey' => backup::VAR_PARENTID])`.

⚠️ **Not gated on `$userinfo`** in the stepslib — runs unconditionally.

| XML element | Source DB column |
|---|---|
| attribute `id` | `survey_answers.id` |
| `<userid>` | `survey_answers.userid` |
| `<question>` | `survey_answers.question` (FK → `survey_questions.id`) |
| `<time>` | `survey_answers.time` |
| `<answer1>` | `survey_answers.answer1` |
| `<answer2>` | `survey_answers.answer2` |

## `<analys>` → source mapping

Source: `set_source_table('survey_analysis', ['survey' => backup::VAR_PARENTID])`.

⚠️ **Not gated on `$userinfo`** in the stepslib — runs unconditionally.

The element name is **`<analys>`** (singular) inside a `<analysis>`
wrapper. This is a typo baked into the stepslib (`new backup_nested_element('analys', ...)`); the
DB table is `survey_analysis` and a clean naming would be
`<analysis>` / `<entry>`, but the upstream code is what it is. Restore
expects `<analys>`. Don't "fix" it on emit.

| XML element | Source DB column |
|---|---|
| attribute `id` | `survey_analysis.id` |
| `<userid>` | `survey_analysis.userid` |
| `<notes>` | `survey_analysis.notes` (free-text instructor notes per respondent) |

## Source aliases

None. `<analys>` is **not** a `set_source_alias` — the column name
already differs from the table name (`survey_analysis` → `survey_analysis.notes`),
and the element name is set directly in `new backup_nested_element('analys', ...)`.
Use the element name `<analys>` verbatim.

## File areas

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_survey` | `intro` | `null` | `<intro>` body images |

No file area for answers or analysis — both are plain text.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<answer>` | `user` | `userid` |
| `<analys>` | `user` | `userid` |

## Scope

| Element | We emit? |
|---|---|
| `<survey>` (activity-level row) | ✅ yes — content. The `<template>` FK points at fixed install-time rows on the destination. |
| `<answers>` / `<answer>` | ❌ no — student data. **Even though upstream doesn't gate on `$userinfo`, we suppress.** |
| `<analysis>` / `<analys>` | ❌ no — student data. Same suppression. |

Canvas has no native equivalent of `mod_survey`'s fixed-template
instruments, so we don't emit this activity from Canvas exports. If
support is ever added, only the `<survey>` row + empty wrappers should
ship.

## Activity task

`backup_survey_activity_task::define_my_steps()` adds one step
(`backup_survey_activity_structure_step` → `survey.xml`).

`encode_content_links()` rewrites two URL forms:

- `/mod/survey/index.php?id=` → `$@SURVEYINDEX*<id>@$`
- `/mod/survey/view.php?id=` → `$@SURVEYVIEWBYID*<id>@$`
