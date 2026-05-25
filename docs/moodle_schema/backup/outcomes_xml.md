# `outcomes.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_final_outcomes_structure_step::define_structure()` (lines ~814–844).

**Output file:** `outcomes.xml` at the .mbz root.

The list of grade outcomes (categorical learning outcomes that can be
attached to grade items, scored on a scale). Only emitted if outcomes
are referenced anywhere in the backup. We don't currently map Canvas
outcomes; this file is empty for our exports.

## Tree

```
<outcomes_definition>                    ← root
  <outcome id>
    courseid, userid, shortname, fullname,
    scaleid, description, descriptionformat,
    timecreated, timemodified, usermodified
```

## `<outcome>` element → source mapping

Source SQL — pulls every outcome marked `'outcomefinal'` in `backup_ids_temp`:

```sql
SELECT o.*
  FROM {grade_outcomes} o
  JOIN {backup_ids_temp} bi ON o.id = bi.itemid
 WHERE bi.backupid = ? AND bi.itemname = 'outcomefinal'
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `grade_outcomes.id` | |
| `<courseid>` | `grade_outcomes.courseid` | 0 = site-wide |
| `<userid>` | `grade_outcomes.userid` | creator |
| `<shortname>` | `grade_outcomes.shortname` | |
| `<fullname>` | `grade_outcomes.fullname` | |
| `<scaleid>` | `grade_outcomes.scaleid` | the scale used to score this outcome |
| `<description>`, `<descriptionformat>` | same | |
| `<timecreated>`, `<timemodified>`, `<usermodified>` | same | |

## File annotations

| Component | Area | itemid | itemcontext |
|---|---|---|---|
| `grade` | `outcome` | `id` (grade_outcomes.id) | `context_system` (system context, like scales) |

## Source aliases

None.

## Scope

We emit `<outcomes_definition/>` (empty). Canvas outcomes don't round-trip into Moodle outcomes today.
