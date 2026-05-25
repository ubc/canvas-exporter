# `assignsubmission_file`

**Source:** `mod/assign/submission/file/backup/moodle2/backup_assignsubmission_file_subplugin.class.php` (66 lines).
Class extends `backup_subplugin`.

**Plugin family / parent class:** `backup_subplugin`. Hooked under the
per-student `<submission>` element via
`add_subplugin_structure('assignsubmission', $submission, true)` in
`mod/assign/backup/moodle2/backup_assign_stepslib.php`.

**Output:** A subtree inside `assign.xml`:

- `<plugin_assignsubmission_file_submission>` — attached under each
  `<submission>` row (which itself only appears when `userinfo` is on).
  Carries the count of uploaded files for that submission.
  The actual file blobs travel through `files.xml` via the file-area
  annotation below.

> ℹ️ **No `_assignment` hook in v4.5.11.** Unlike many subplugin
> families, the assign subplugins do **not** also hook a per-activity
> config subtree (no `<plugin_assignsubmission_file_assignment>` element
> exists in v4.5.11). The plugin's per-activity configuration
> (`assignsubmission_file_maxfiles`, `assignsubmission_file_maxsizebytes`,
> `assignsubmission_file_filetypes`, plus the `enabled` flag) travels as
> rows in **`<plugin_config>`** inside `<assign>` — see the
> `<plugin_config>` section of `mod_assign.md`. The stepslib only calls
> `add_subplugin_structure('assignsubmission', $submission, true)`, no
> equivalent hook on `<assign>`.

## Tree

```
<plugin_assignsubmission_file_submission>
  <submission_file>
    numfiles, submission
```

## `<submission_file>` element → source mapping

Source: `set_source_table('assignsubmission_file', ['submission' => VAR_PARENTID])`.
`VAR_PARENTID` is the parent `<submission>` row id (i.e.
`assign_submission.id`).

| XML element | Source DB column |
|---|---|
| `<numfiles>` | `assignsubmission_file.numfiles` (count of uploaded files in this submission) |
| `<submission>` | `assignsubmission_file.submission` (FK → `assign_submission.id`) |

The wrapper element carries no `id` attribute — the row is identified by
its parent submission.

## Source aliases

None.

## File areas

| Component | Area | itemid |
|---|---|---|
| `assignsubmission_file` | `submission_files` | `submission` (= `assignsubmission_file.submission` = `assign_submission.id`) |

The uploaded files themselves. Annotation is on `<submission_file>`, not
on the wrapper. The `itemid` refers to the value of the `submission`
field on the same row, so files key off the parent submission id.

## ID annotations

None.

## Scope

| Element | We emit? |
|---|---|
| `<plugin_assignsubmission_file_submission>` wrapper | ✅ empty wrapper — the backup framework iterates registered submission subplugins for every `<submission>` we write |
| `<submission_file>` row | ❌ no — per-student data, suppressed because we export pre-enrolment courses |
| `submission_files` file annotations | ❌ no |

If we ever expanded scope to per-student submission data, the
`<submission_file>` rows + `submission_files` file annotations would
travel together — the file blob is the student's uploaded attachment.

The per-assignment config (max files, file types, size cap) is what we
*do* care about for course content — but it lives in `<plugin_config>` on
`<assign>`, not here.
