# `assignfeedback_file`

**Source:** `mod/assign/feedback/file/backup/moodle2/backup_assignfeedback_file_subplugin.class.php` (59 lines).
Class extends `backup_subplugin`.

**Plugin family / parent class:** `backup_subplugin`. Hooked under the
per-student `<grade>` element via
`add_subplugin_structure('assignfeedback', $grade, true)` in
`mod/assign/backup/moodle2/backup_assign_stepslib.php`.

**Output:** A subtree inside `assign.xml`:

- `<plugin_assignfeedback_file_grade>` — attached under each `<grade>`
  row. Carries the count of feedback files the grader uploaded.
  The actual file blobs travel through `files.xml` via the file-area
  annotation below.

> ℹ️ **No `_assignment` hook in v4.5.11.** The `enabled` flag for the
> file-feedback method travels as a row in `<plugin_config>` inside
> `<assign>` (see `mod_assign.md`).

## Tree

```
<plugin_assignfeedback_file_grade>
  <feedback_file>
    numfiles, grade
```

## `<feedback_file>` element → source mapping

Source: `set_source_table('assignfeedback_file', ['grade' => VAR_PARENTID])`.
`VAR_PARENTID` is the parent `<grade>` row id (i.e. `assign_grades.id`,
*not* `assign_submission.id`).

| XML element | Source DB column |
|---|---|
| `<numfiles>` | `assignfeedback_file.numfiles` (count of feedback files for this grade) |
| `<grade>` | `assignfeedback_file.grade` (FK → `assign_grades.id`) |

The wrapper element carries no `id` attribute — the row is identified by
its parent grade.

## Source aliases

None.

## File areas

| Component | Area | itemid |
|---|---|---|
| `assignfeedback_file` | `feedback_files` | `grade` |

The actual feedback file attachments. Annotation is on `<feedback_file>`;
itemid is the value of the row's `grade` field (= `assign_grades.id`).

## ID annotations

None.

## Scope

| Element | We emit? |
|---|---|
| `<plugin_assignfeedback_file_grade>` wrapper | ✅ empty wrapper — the backup framework iterates registered feedback subplugins for every `<grade>` we write |
| `<feedback_file>` row | ❌ no — per-student grading data |
| `feedback_files` file annotations | ❌ no |

If we ever expanded scope to per-student feedback, `<feedback_file>` +
`feedback_files` file annotations travel together — the file blob is the
grader's attached feedback document.
