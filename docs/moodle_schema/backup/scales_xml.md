# `scales.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_final_scales_structure_step::define_structure()` (lines ~778–807).

**Output file:** `scales.xml` at the .mbz root.

The list of custom grading scales referenced anywhere in the backup
(forum.scale, grade_items.scaleid pointing to a `scale` row, etc.). Only
**custom** scales appear — Moodle's built-in numeric grades aren't
scale rows.

## Tree

```
<scales_definition>                      ← root
  <scale id>
    courseid, userid, name, scale,
    description, descriptionformat, timemodified
```

## `<scale>` element → source mapping

Source SQL — pulls every scale marked `'scalefinal'` in `backup_ids_temp` (added by `annotate_ids('scalefinal', ...)` in upstream stepslibs):

```sql
SELECT s.*
  FROM {scale} s
  JOIN {backup_ids_temp} bi ON s.id = bi.itemid
 WHERE bi.backupid = ? AND bi.itemname = 'scalefinal'
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `scale.id` | |
| `<courseid>` | `scale.courseid` | 0 = site-wide scale; >0 = course-local |
| `<userid>` | `scale.userid` | scale creator |
| `<name>` | `scale.name` | display name |
| `<scale>` | `scale.scale` | comma-separated list of scale points (`Disappointing,Sufficient,Adequate,Good,Excellent`) |
| `<description>` | `scale.description` | TEXT |
| `<descriptionformat>` | `scale.descriptionformat` | |
| `<timemodified>` | `scale.timemodified` | |

## Source aliases

None.

## File annotations

| Component | Area | itemid | itemcontext |
|---|---|---|---|
| `grade` | `scale` | `id` (scale.id) | `context_system` (passed explicitly — scale files always live in system context, not course context) |

The fourth argument to `annotate_files` is unusual here — most calls
default the file's owning context to the current task context, but
scale files are stored centrally in system context. Easy to forget if
implementing a similar pattern.

## ID annotations

None.

## Scope

We emit `<scales_definition/>` (empty) unless the source course uses a
custom scale (e.g., a forum with letter-grade rubric scale). Built-in
numeric grades don't generate `<scale>` rows.
