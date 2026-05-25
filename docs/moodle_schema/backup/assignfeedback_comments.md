# `assignfeedback_comments`

**Source:** `mod/assign/feedback/comments/backup/moodle2/backup_assignfeedback_comments_subplugin.class.php` (67 lines).
Class extends `backup_subplugin`.

**Plugin family / parent class:** `backup_subplugin`. Hooked under the
per-student `<grade>` element via
`add_subplugin_structure('assignfeedback', $grade, true)` in
`mod/assign/backup/moodle2/backup_assign_stepslib.php`.

**Output:** A subtree inside `assign.xml`:

- `<plugin_assignfeedback_comments_grade>` — attached under each
  `<grade>` row (which itself only appears when `userinfo` is on).
  Carries the grader's comment text for that grade.

> ℹ️ **No `_assignment` hook in v4.5.11.** No
> `<plugin_assignfeedback_comments_assignment>` element is emitted —
> the per-activity config (most notably
> `assignfeedback_comments_commentinline`, plus the `enabled` flag)
> travels as rows in **`<plugin_config>`** inside `<assign>` (see
> `mod_assign.md`). The stepslib only hooks the feedback side.

## Tree

```
<plugin_assignfeedback_comments_grade>
  <feedback_comments>
    commenttext, commentformat, grade
```

## `<feedback_comments>` element → source mapping

Source: `set_source_table('assignfeedback_comments', ['grade' => VAR_PARENTID])`.
`VAR_PARENTID` is the parent `<grade>` row id (i.e. `assign_grades.id`,
*not* `assign_submission.id`).

| XML element | Source DB column |
|---|---|
| `<commenttext>` | `assignfeedback_comments.commenttext` (TEXT — the grader's comment, HTML when `commentformat == FORMAT_HTML`) |
| `<commentformat>` | `assignfeedback_comments.commentformat` |
| `<grade>` | `assignfeedback_comments.grade` (FK → `assign_grades.id`) |

The wrapper element carries no `id` attribute — the row is identified by
its parent grade.

## Source aliases

None.

## File areas

| Component | Area | itemid |
|---|---|---|
| `assignfeedback_comments` | `feedback` | `grade` |

Inline images / attachments embedded in the comment body via
`@@PLUGINFILE@@` URLs. (The file-area name is the short `feedback`, not
`feedback_comments` — easy to miscopy when writing a fixture.)

## ID annotations

None.

## Scope

| Element | We emit? |
|---|---|
| `<plugin_assignfeedback_comments_grade>` wrapper | ✅ empty wrapper — the backup framework iterates registered feedback subplugins for every `<grade>` we write |
| `<feedback_comments>` row | ❌ no — per-student grading data |
| `feedback` file annotations | ❌ no |

If we ever expanded scope to per-student feedback, the `<commenttext>` +
`feedback` file area is the standard inline-comment carrier. The
**activity-level** `commentinline` toggle (which prepopulates the comment
box with the student's submission text) is in `<plugin_config>` on
`<assign>` — that's the bit we'd care about for course content if we
were configuring the feedback method.
