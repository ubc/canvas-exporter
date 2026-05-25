# `gradebook.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_gradebook_structure_step::define_structure()` (lines ~1103–1240).

**Output file:** `gradebook.xml` at the .mbz root.

The course-level grade structure: categories, manual/calculated/course
grade items, letter grades, settings. **Activity-level grade items
(one per assign, quiz, forum-with-grading, etc.) are emitted in their
own activity's `grades.xml`** by `backup_activity_grades_structure_step`,
not here.

## Tree

```
<gradebook>                              ← root (no extra envelope)
  <attributes>
    calculations_freeze
  <grade_categories>
    <grade_category id>
      parent, depth, path, fullname,
      aggregation, keephigh, droplow,
      aggregateonlygraded, aggregateoutcomes,
      timecreated, timemodified, hidden
  <grade_items>
    <grade_item id>
      categoryid, itemname, itemtype, itemmodule,
      iteminstance, itemnumber, iteminfo, idnumber,
      calculation, gradetype, grademax, grademin,
      scaleid, outcomeid, gradepass, multfactor, plusfactor,
      aggregationcoef, aggregationcoef2, weightoverride,
      sortorder, display, decimals, hidden, locked, locktime,
      needsupdate, timecreated, timemodified
      <plugin_local_*>
      <grade_grades>                     ← student data
        <grade_grade id>
          userid, rawgrade, rawgrademax, rawgrademin,
          rawscaleid, usermodified, finalgrade, hidden,
          locked, locktime, exported, overridden,
          excluded, feedback, feedbackformat,
          information, informationformat,
          timecreated, timemodified,
          aggregationstatus, aggregationweight
  <grade_letters>
    <grade_letter id>
      lowerboundary, letter
  <grade_settings>
    <grade_setting id>
      name, value
```

## `<grade_category>` element → source mapping

Source SQL — restricts to the current course, joins `grade_items` to filter to course/category-typed items, ordered so parents come before children (required for restore):

```sql
SELECT gc.*, gi.sortorder
  FROM {grade_categories} gc
  JOIN {grade_items} gi ON gi.iteminstance = gc.id
 WHERE gc.courseid = :courseid
   AND (gi.itemtype = 'course' OR gi.itemtype = 'category')
 ORDER BY gc.parent ASC
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `grade_categories.id` | |
| `<parent>` | `grade_categories.parent` | parent category id; NULL for root |
| `<depth>` | `grade_categories.depth` | tree depth (1 for root) |
| `<path>` | `grade_categories.path` | slash-separated id path (e.g., `/2/5/`) |
| `<fullname>` | `grade_categories.fullname` | category display name |
| `<aggregation>` | `grade_categories.aggregation` | int enum: 0 mean, 2 median, 4 min, 6 max, 8 mode, 10 weighted mean, 11 simple weighted mean, 12 weighted mean of grades, 13 sum |
| `<keephigh>`, `<droplow>` | same | drop-lowest / keep-highest config |
| `<aggregateonlygraded>`, `<aggregateoutcomes>` | same | bool toggles |
| `<timecreated>`, `<timemodified>` | same | unix ts |
| `<hidden>` | `grade_categories.hidden` | int — 0 visible, 1 hidden, ts hidden-until |

⚠️ **The implicit `<courseid>` field is omitted** — see source comment `//'courseid'`. Restore re-injects it from context.

## `<grade_item>` element → source mapping

Source SQL — only the *course-level* items (manual, course aggregate, category-level). Per-activity grade items are handled separately in each activity's `grades.xml`:

```sql
SELECT * FROM {grade_items}
 WHERE courseid = :courseid
   AND (itemtype = 'manual' OR itemtype = 'course' OR itemtype = 'category')
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `grade_items.id` | |
| `<categoryid>` | `grade_items.categoryid` | parent grade_category id |
| `<itemname>` | `grade_items.itemname` | CHAR(255) — the item's display name; null for course/category items |
| `<itemtype>` | `grade_items.itemtype` | enum: `course`, `category`, `mod`, `manual` |
| `<itemmodule>` | `grade_items.itemmodule` | for itemtype=mod, the modname (`assign`, `quiz`); null otherwise |
| `<iteminstance>` | `grade_items.iteminstance` | for mod: the activity id; for category: the grade_category.id |
| `<itemnumber>` | `grade_items.itemnumber` | nth grade item for the activity (0 for the primary one) |
| `<iteminfo>` | `grade_items.iteminfo` | TEXT — extra info; usually null |
| `<idnumber>` | `grade_items.idnumber` | external system reference |
| `<calculation>` | `grade_items.calculation` | TEXT — a formula like `=([[item1]]+[[item2]])/2` |
| `<gradetype>` | `grade_items.gradetype` | int: 0 none, 1 value, 2 scale, 3 text |
| `<grademax>` | `grade_items.grademax` | NUMBER(10,5) — apply `max_number(10,5)` |
| `<grademin>` | `grade_items.grademin` | NUMBER(10,5) |
| `<scaleid>` | `grade_items.scaleid` | scale id when gradetype=2 |
| `<outcomeid>` | `grade_items.outcomeid` | outcome id; usually null |
| `<gradepass>` | `grade_items.gradepass` | NUMBER — pass threshold |
| `<multfactor>`, `<plusfactor>` | same | grade transformation |
| `<aggregationcoef>`, `<aggregationcoef2>`, `<weightoverride>` | same | weighting in parent category |
| `<sortorder>` | `grade_items.sortorder` | int — gradebook display order |
| `<display>` | `grade_items.display` | int — display format enum |
| `<decimals>` | `grade_items.decimals` | int — decimal places |
| `<hidden>`, `<locked>`, `<locktime>` | same | visibility / locking |
| `<needsupdate>` | `grade_items.needsupdate` | bool — recompute pending |
| `<timecreated>`, `<timemodified>` | same | |

## `<grade_grade>` element → source mapping

Source (only when `users` setting is on): `set_source_table('grade_grades', ['itemid' => VAR_PARENTID])`.

Pure student data — we don't emit any of these.

## `<grade_letter>` element → source mapping

Source: `set_source_table('grade_letters', ['contextid' => VAR_CONTEXTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `grade_letters.id` |
| `<lowerboundary>` | `grade_letters.lowerboundary` (NUMBER) |
| `<letter>` | `grade_letters.letter` (e.g. `A`, `B`, `C`) |

Course-level letter scheme; usually empty if the course inherits from site defaults.

## `<grade_setting>` element → source mapping

Source: `$DB->get_recordset('grade_settings', ['courseid' => …])`, then forced-injection of `minmaxtouse` if missing (defaulting to `$CFG->grade_minmaxtouse`).

| XML element | Source DB column |
|---|---|
| attribute `id` | `grade_settings.id` |
| `<name>` | `grade_settings.name` |
| `<value>` | `grade_settings.value` |

## Source aliases

None.

## File annotations

None at this step.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<grade_item>` | `scalefinal` | `scaleid` |
| `<grade_item>` | `outcomefinal` | `outcomeid` |
| `<grade_grade>` | `userfinal` | `userid` |

The `*final` itemtypes route to `<scaleref>` / `<outcomeref>` / `<userref>` in `inforef.xml` directly (skipping the indirect `<scaleref>` step that pre-final annotations go through).

## Plugin hook

```php
$this->add_plugin_structure('local', $grade_item, true);
```

## Execute condition

This step runs only when `backup_plan_dbops::require_gradebook_backup()` returns true — typically when at least one activity grade item has been included in the backup. So a backup with no graded activities omits `gradebook.xml` entirely.

## Scope

| Element | We emit? |
|---|---|
| `<grade_categories>` / `<grade_category>` | ✅ yes — course-level category structure |
| `<grade_items>` / `<grade_item>` (course/category/manual types) | ✅ yes — the course aggregate and any custom manual items |
| `<grade_grades>` / `<grade_grade>` | ❌ no — student data |
| `<grade_letters>` / `<grade_letter>` | ⚠️ if Canvas has custom letter grades configured at the course level |
| `<grade_settings>` / `<grade_setting>` | ✅ yes — at least `minmaxtouse` defaults |

Activity grade items (one per assign, quiz, forum-with-grading) live in the per-activity `grades.xml`, not here.
