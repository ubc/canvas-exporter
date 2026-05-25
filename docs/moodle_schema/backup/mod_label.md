# `mod_label` — `label.xml`

**Source:** `mod/label/backup/moodle2/backup_label_stepslib.php` →
`backup_label_activity_structure_step::define_structure()` (57 lines).

**Output file:** `label.xml` (one per `<activity>` of type label).

The simplest activity in our scope. No subplugins, no children, no
student data, no source aliases.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <label id>
    name, intro, introformat, timemodified
```

## `<label>` element → source mapping

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `label.id` | activity id |
| `<name>` | `label.name` | CHAR(255). Truncate at render. |
| `<intro>` | `label.intro` | TEXT. The whole label body. |
| `<introformat>` | `label.introformat` | int — 0 plain / 1 HTML / 4 markdown. We always emit 1. |
| `<timemodified>` | `label.timemodified` | unix ts |

Source: `set_source_table('label', ['id' => backup::VAR_ACTIVITYID])`.

## File areas

| Component | Area | itemid |
|---|---|---|
| `mod_label` | `intro` | `null` (one bucket per label) |

Inline `<img>` and `<a href>` URLs in `<intro>` should resolve into
this area via `@@PLUGINFILE@@/...` references.

## Source aliases

None.

## ID annotations

None.

## Scope

Everything is course content. Nothing to suppress.

## Activity task

`backup_label_activity_task::define_my_steps()` adds exactly one step
(`backup_label_activity_structure_step` → `label.xml`).

`encode_content_links()` is a no-op (return `$content` unchanged) — labels
don't have a view URL to rewrite.
