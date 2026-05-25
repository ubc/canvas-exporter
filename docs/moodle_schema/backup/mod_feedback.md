# `mod_feedback` — `feedback.xml`

**Source:** `mod/feedback/backup/moodle2/backup_feedback_stepslib.php` →
`backup_feedback_activity_structure_step::define_structure()` (130 lines).

**Output file:** `feedback.xml`.

A survey/feedback activity. The teacher builds a list of question items
(`<items>`); students complete the survey, producing `<completeds>`
records with one `<value>` per answered item. Items are content; the
completed-response subtree is student data and suppressed.

⚠️ **`mod_feedback` is anonymous-survey adjacent** — `anonymous = 1`
means the `<completed>` row has `userid` zeroed by Moodle on submit, not
that the backup suppresses it. We suppress all of `<completeds>`
regardless via the `userinfo` gate.

⚠️ **Two separately-stored "feedback" concepts** Moodle confuses here:
the `feedback` activity (this module) is **unrelated** to
`feedback_template` (admin-level survey templates outside the activity
namespace) and to `quiz_feedback` / `data_*` feedback fields. This
stepslib does not touch templates — it writes the per-activity item
list, not the template that produced it. There is no template-derived
table reference in this backup.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <feedback id>
    name, intro, introformat, anonymous, email_notification,
    multiple_submit, autonumbering, site_after_submit,
    page_after_submit, page_after_submitformat, publish_stats,
    timeopen, timeclose, timemodified, completionsubmit

    ── question items (content) ──
    <items>
      <item id>
        template, name, label, presentation, typ,
        hasvalue, position, required, dependitem, dependvalue, options

    ── student-only subtree (gated on userinfo) ──
    <completeds>
      <completed id>
        userid, timemodified, random_response, anonymous_response, courseid
        <values>
          <value id> item, template, completed, value, course_id
```

## `<feedback>` element → source mapping

Source: `set_source_table('feedback', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `feedback.id` | activity id |
| `<name>` | `feedback.name` | CHAR(255) |
| `<intro>` | `feedback.intro` | TEXT — survey description |
| `<introformat>` | `feedback.introformat` | |
| `<anonymous>` | `feedback.anonymous` | enum 1/2: anonymous / not-anonymous |
| `<email_notification>` | `feedback.email_notification` | bool — notify teacher on submit |
| `<multiple_submit>` | `feedback.multiple_submit` | bool — students can re-submit |
| `<autonumbering>` | `feedback.autonumbering` | bool — prepend item position to label |
| `<site_after_submit>` | `feedback.site_after_submit` | CHAR(255) — redirect URL after submit |
| `<page_after_submit>` | `feedback.page_after_submit` | TEXT — content shown after submit |
| `<page_after_submitformat>` | `feedback.page_after_submitformat` | |
| `<publish_stats>` | `feedback.publish_stats` | bool — students see aggregate results |
| `<timeopen>`, `<timeclose>` | same | unix ts; 0 = none |
| `<timemodified>` | `feedback.timemodified` | |
| `<completionsubmit>` | `feedback.completionsubmit` | bool — completion when survey submitted |

## `<item>` element → source mapping

Source: `set_source_table('feedback_item', ['feedback' => backup::VAR_PARENTID])`.

⚠️ Note the table name is **`feedback_item`** (singular), not
`feedback_items` — Moodle's `mod_feedback` is one of the few activities
using the singular form for its item table.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `feedback_item.id` | |
| `<template>` | `feedback_item.template` | FK to `feedback_template.id` (0 if the item didn't come from a template). Only the id is stored; the template definition itself is **not** included in the backup. |
| `<name>` | `feedback_item.name` | CHAR(255) — question text |
| `<label>` | `feedback_item.label` | CHAR(255) — short label for results / analysis |
| `<presentation>` | `feedback_item.presentation` | TEXT — qtype-specific config (options, scale, min/max) — see qtype subclasses |
| `<typ>` | `feedback_item.typ` | CHAR(255) — qtype name: `multichoice`, `textfield`, `textarea`, `numeric`, `info`, `label`, `pagebreak`, `captcha`, `multichoicerated` |
| `<hasvalue>` | `feedback_item.hasvalue` | bool — 0 for `label`/`pagebreak`/`info` (no answer collected) |
| `<position>` | `feedback_item.position` | int — display order within the survey |
| `<required>` | `feedback_item.required` | bool |
| `<dependitem>` | `feedback_item.dependitem` | FK to `feedback_item.id` — branching (this item only shown if `dependitem` was answered with `dependvalue`) |
| `<dependvalue>` | `feedback_item.dependvalue` | CHAR(255) — value to match for branching |
| `<options>` | `feedback_item.options` | CHAR(255) — qtype-specific flags (e.g. `h` for hidden, `c` for required, encoded string) |

⚠️ **`<template>` is the FK only, not the template content.** If the
admin deletes the template later, the FK becomes a dangling 0; this
field is for round-tripping the relationship and nothing more.

## `<completed>` (per submission) → source mapping

Source (only when `userinfo`):
`set_source_sql('SELECT * FROM {feedback_completed} WHERE feedback = ?', [VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `feedback_completed.id` | |
| `<userid>` | `feedback_completed.userid` | 0 when `anonymous = 1` |
| `<timemodified>` | `feedback_completed.timemodified` | |
| `<random_response>` | `feedback_completed.random_response` | int — random sort key for anonymous results display |
| `<anonymous_response>` | `feedback_completed.anonymous_response` | enum 1/2: matches parent `feedback.anonymous` |
| `<courseid>` | `feedback_completed.courseid` | the course this submission belongs to (used for site-wide feedback activities) |

## `<value>` element → source mapping

Source (only when `userinfo`):
`set_source_table('feedback_value', ['completed' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `feedback_value.id` | |
| `<item>` | `feedback_value.item` | FK to `feedback_item.id` |
| `<template>` | `feedback_value.template` | FK to `feedback_template.id` (mirror of the item's template) |
| `<completed>` | `feedback_value.completed` | FK to `feedback_completed.id` |
| `<value>` | `feedback_value.value` | TEXT — the answer; format depends on `feedback_item.typ` |
| `<course_id>` | `feedback_value.course_id` | redundant FK to course (same as `completed.courseid`) |

## Source aliases

**None.** Every XML element matches its DB column name. This is
unusual for an activity with this many fields — `mod_feedback` predates
the "rename to avoid SQL reserved word" pattern.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_feedback` | `intro` | `null` | `<intro>` body images |
| `mod_feedback` | `page_after_submit` | `null` | `<page_after_submit>` body images |
| `mod_feedback` | `item` | `id` (feedback_item id) | per-item embedded images in `<presentation>` / item config |

The `item` filearea is the only one keyed on a row id — pay attention
when copying this pattern; many emitters route item files to
`area=intro, itemid=null` by mistake.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<completed>` | `user` | `userid` |

## Scope

| Element | We emit? |
|---|---|
| `<feedback>` (activity-level row) | ✅ yes — content |
| `<items>` / `<item>` | ✅ yes — content (the survey questions themselves) |
| `<completeds>` / `<completed>` / `<values>` / `<value>` | ❌ no — student data, gated on `userinfo` upstream too |

Canvas does not have a 1:1 equivalent. Canvas Surveys (a Classic Quiz
subtype) are closer to `mod_questionnaire` (third-party) or
`mod_feedback`. The emitter does not currently map Canvas surveys to
`feedback`; they become a regular `mod_quiz` with `grademethod` ignored
(Canvas Surveys carry no marks).

## Activity task

`backup_feedback_activity_task` adds one step writing `feedback.xml`.
No subplugins, no extra settings.

`encode_content_links()` rewrites four URL forms (more than most mods
because feedback exposes per-page analysis + entry pages):

| Sentinel | Source URL |
|---|---|
| `$@FEEDBACKINDEX*<cmid>@$` | `/mod/feedback/index.php?id=<cmid>` |
| `$@FEEDBACKVIEWBYID*<cmid>@$` | `/mod/feedback/view.php?id=<cmid>` |
| `$@FEEDBACKANALYSISBYID*<cmid>@$` | `/mod/feedback/analysis.php?id=<cmid>` |
| `$@FEEDBACKSHOWENTRIESBYID*<cmid>@$` | `/mod/feedback/show_entries.php?id=<cmid>` |

We don't run the encoder on the export side.
