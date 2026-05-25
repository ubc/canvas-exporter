# `assignsubmission_onlinetext`

**Source:** `mod/assign/submission/onlinetext/backup/moodle2/backup_assignsubmission_onlinetext_subplugin.class.php` (66 lines).
Class extends `backup_subplugin`.

**Plugin family / parent class:** `backup_subplugin`. Hooked under the
per-student `<submission>` element via
`add_subplugin_structure('assignsubmission', $submission, true)` in
`mod/assign/backup/moodle2/backup_assign_stepslib.php`.

**Output:** A subtree inside `assign.xml`:

- `<plugin_assignsubmission_onlinetext_submission>` — attached under each
  `<submission>` row (which itself only appears when `userinfo` is on).
  Carries the typed online-text response.

> ℹ️ **No `_assignment` hook in v4.5.11.** No
> `<plugin_assignsubmission_onlinetext_assignment>` element is emitted —
> the per-activity config (`assignsubmission_onlinetext_wordlimit`,
> `assignsubmission_onlinetext_wordlimitenabled`, plus the `enabled`
> flag) travels as rows in **`<plugin_config>`** inside `<assign>` (see
> `mod_assign.md`). The stepslib only hooks the submission side.

## Tree

```
<plugin_assignsubmission_onlinetext_submission>
  <submission_onlinetext>
    onlinetext, onlineformat, submission
```

## `<submission_onlinetext>` element → source mapping

Source: `set_source_table('assignsubmission_onlinetext', ['submission' => VAR_PARENTID])`.
`VAR_PARENTID` is the parent `<submission>` row id (i.e.
`assign_submission.id`).

| XML element | Source DB column |
|---|---|
| `<onlinetext>` | `assignsubmission_onlinetext.onlinetext` (TEXT — the typed response, HTML when `onlineformat == FORMAT_HTML`) |
| `<onlineformat>` | `assignsubmission_onlinetext.onlineformat` (FORMAT_HTML / FORMAT_MOODLE / etc.) |
| `<submission>` | `assignsubmission_onlinetext.submission` (FK → `assign_submission.id`) |

The wrapper element carries no `id` attribute — the row is identified by
its parent submission.

## Source aliases

None.

## File areas

| Component | Area | itemid |
|---|---|---|
| `assignsubmission_onlinetext` | `submissions_onlinetext` | `submission` |

Inline images and other embedded files referenced from the
`<onlinetext>` body via `@@PLUGINFILE@@` URLs. On restore, the
file-rewrite pass translates those sentinels back to the new course's
file URLs.

## ID annotations

None.

## Scope

| Element | We emit? |
|---|---|
| `<plugin_assignsubmission_onlinetext_submission>` wrapper | ✅ empty wrapper — the backup framework iterates registered submission subplugins for every `<submission>` we write |
| `<submission_onlinetext>` row | ❌ no — per-student data |
| `submissions_onlinetext` file annotations | ❌ no |

If we ever expanded scope to per-student submission data, `<onlinetext>`
plus `submissions_onlinetext` file annotations would travel together —
inline-embedded images in the response would be linked to file blobs in
`files.xml` via the standard `@@PLUGINFILE@@` mechanism.
