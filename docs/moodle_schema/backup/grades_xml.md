# `grades.xml` (per-activity)

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_activity_grades_structure_step::define_structure()` (lines ~2808–2895).

**Output file:** `activities/<modname>_<cmid>/grades.xml` (one per
activity, sibling of `<modname>.xml` and `module.xml`).

The activity-level grade structure: the activity's grade item(s) plus
per-student `grade_grades` rows. Different from `gradebook.xml`, which
holds the *course*-level structure (categories + course/manual items).

## Tree

```
<activity_gradebook>                     ← root (no extra envelope)
  <grade_items>
    <grade_item id>
      categoryid, itemname, itemtype, itemmodule,
      iteminstance, itemnumber, iteminfo, idnumber,
      calculation, gradetype, grademax, grademin,
      scaleid, outcomeid, gradepass, multfactor, plusfactor,
      aggregationcoef, aggregationcoef2, weightoverride,
      sortorder, display, decimals, hidden, locked, locktime,
      needsupdate, timecreated, timemodified
      <grade_grades>                     ← student data
        <grade_grade id>
          userid, rawgrade, rawgrademax, rawgrademin, rawscaleid,
          usermodified, finalgrade, hidden, locked, locktime,
          exported, overridden, excluded,
          feedback, feedbackformat, information, informationformat,
          timecreated, timemodified, aggregationstatus, aggregationweight
  <grade_letters>
    <grade_letter id>
      lowerboundary, letter
```

## `<grade_item>` element → source mapping

Source SQL — pulls only rows pre-marked as `grade_item` in `backup_ids_temp` (i.e., grade_items belonging to this activity, populated by an earlier execution step):

```sql
SELECT gi.*
  FROM {grade_items} gi
  JOIN {backup_ids_temp} bi ON gi.id = bi.itemid
 WHERE bi.backupid = ? AND bi.itemname = 'grade_item'
```

Same columns as `gradebook.xml`'s `<grade_item>` (see `gradebook_xml.md`). The difference is *which* items: this file gets only the activity-bound items (itemtype=`mod`).

For `mod_assign`, `<itemnumber>` distinguishes the primary grade (0) from outcome grades (>0) when outcomes are configured.

## `<grade_grade>` element → source mapping

Source (only when `userinfo` is on): `set_source_table('grade_grades', ['itemid' => VAR_PARENTID])`.

We don't emit any `<grade_grade>` rows.

## `<grade_letter>` element → source mapping

Source: `set_source_table('grade_letters', ['contextid' => VAR_CONTEXTID])` — context is the **activity** context here, not course. Only emitted when the activity has its own letter-grade override (rare; usually inherits).

## Source aliases

None.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `grade` | `feedback` | `id` (grade_grades.id) | `<grade_grade><feedback>` body images (only when userinfo is on) |

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<grade_item>` | `scalefinal` | `scaleid` |
| `<grade_item>` | `outcome` | `outcomeid` |
| `<grade_grade>` | `user` | `userid`, `usermodified` |

## Scope

| Element | We emit? |
|---|---|
| `<grade_items>` / `<grade_item>` | ✅ yes — exactly one row per gradeable activity (assign, quiz, forum-with-grading) |
| `<grade_grades>` / `<grade_grade>` | ❌ no — student data |
| `<grade_letters>` / `<grade_letter>` | ⚠️ only if Canvas course has a letter scheme overriding the activity-level |

The grade item is what makes the activity show up in the gradebook. Skip
this file and the gradebook stays empty even though the activity exists.
