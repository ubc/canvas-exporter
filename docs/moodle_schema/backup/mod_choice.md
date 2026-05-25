# `mod_choice` — `choice.xml`

**Source:** `mod/choice/backup/moodle2/backup_choice_stepslib.php` →
`backup_choice_activity_structure_step::define_structure()` (82 lines).

**Output file:** `choice.xml`.

A single-question poll/choice activity: the teacher defines one question
(stored in `<intro>`), N options, and students pick one (or several, if
`allowmultiple`). The only content the emitter writes is `<choice>` plus
the `<options>` list; the student-answer subtree is suppressed.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <choice id>
    name, intro, introformat, publish,
    showresults, display, allowupdate, allowmultiple, showunanswered,
    limitanswers, timeopen, timeclose, timemodified,
    completionsubmit, showpreview, includeinactive, showavailable

    ── option list (content) ──
    <options>
      <option id> text, maxanswers, timemodified

    ── student-only subtree (gated on userinfo) ──
    <answers>
      <answer id> userid, optionid, timemodified
```

## `<choice>` element → source mapping

Source: `set_source_table('choice', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `choice.id` | activity id |
| `<name>` | `choice.name` | CHAR(255) |
| `<intro>` | `choice.intro` | TEXT — the poll question itself |
| `<introformat>` | `choice.introformat` | |
| `<publish>` | `choice.publish` | bool — whether results are visible |
| `<showresults>` | `choice.showresults` | enum 0–4: never / after-answer / after-close / always |
| `<display>` | `choice.display` | enum 0/1: horizontal / vertical layout |
| `<allowupdate>` | `choice.allowupdate` | bool — students can change their answer |
| `<allowmultiple>` | `choice.allowmultiple` | bool — multi-select allowed |
| `<showunanswered>` | `choice.showunanswered` | bool — display the "Not answered yet" column in results |
| `<limitanswers>` | `choice.limitanswers` | bool — enforce per-option `maxanswers` cap |
| `<timeopen>`, `<timeclose>` | same | unix ts; 0 = none |
| `<timemodified>` | `choice.timemodified` | |
| `<completionsubmit>` | `choice.completionsubmit` | bool — completion when answer submitted |
| `<showpreview>` | `choice.showpreview` | bool — preview options before opening |
| `<includeinactive>` | `choice.includeinactive` | bool — count suspended users in totals |
| `<showavailable>` | `choice.showavailable` | bool — show remaining capacity per option |

## `<option>` element → source mapping

Source: `set_source_table('choice_options', ['choiceid' => backup::VAR_PARENTID], 'id ASC')`.

The `'id ASC'` ordering matters: options restore in id order, which
preserves the display sequence the teacher set up.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `choice_options.id` | |
| `<text>` | `choice_options.text` | TEXT — option label |
| `<maxanswers>` | `choice_options.maxanswers` | int — 0 = unlimited |
| `<timemodified>` | `choice_options.timemodified` | |

## `<answer>` (per student) → source mapping

Source (only when `userinfo`):
`set_source_table('choice_answers', ['choiceid' => '../../id'])`.

The `'../../id'` parameter is a "grandparent lookup" — it walks two
levels up the nested-element tree to the `<choice id>` attribute, since
the immediate parent is `<answers>` (no id) and the grandparent is
`<choice>`. Same effect as `backup::VAR_ACTIVITYID` here.

| XML element | Source DB column |
|---|---|
| attribute `id` | `choice_answers.id` |
| `<userid>` | `choice_answers.userid` |
| `<optionid>` | `choice_answers.optionid` |
| `<timemodified>` | `choice_answers.timemodified` |

## Source aliases

None — every XML element matches its DB column name.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_choice` | `intro` | `null` | `<intro>` body images |

No file area for `<option><text>` (it's a plain CHAR field with no
inline editor) and no per-answer files.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<answer>` | `user` | `userid` |

## Scope

| Element | We emit? |
|---|---|
| `<choice>` (activity-level row) | ✅ yes — content |
| `<options>` / `<option>` | ✅ yes — content (poll options) |
| `<answers>` / `<answer>` | ❌ no — student data, gated on `userinfo` upstream too |

Canvas equivalent: closest is a single Canvas Quiz with one
`multiple_choice_question`. The emitter maps that pattern to
`mod_choice` rather than a 1-question quiz only when the source clearly
is a poll (TBD — currently we emit Canvas single-question quizzes as
quizzes, not as `choice`).

## Activity task

`backup_choice_activity_task` adds one step writing `choice.xml`. No
subplugins, no extra settings.

`encode_content_links()` rewrites two URL forms:

| Sentinel | Source URL |
|---|---|
| `$@CHOICEINDEX*<cmid>@$` | `/mod/choice/index.php?id=<cmid>` |
| `$@CHOICEVIEWBYID*<cmid>@$` | `/mod/choice/view.php?id=<cmid>` |

We don't run the encoder; Canvas HTML is rewritten via the
`canvas_files` resolver instead.
