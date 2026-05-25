# `module.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_module_structure_step::define_structure()` (lines ~345–404).

**Output file:** `activities/<modname>_<cmid>/module.xml` (one per
`course_modules` row, sibling of the activity-specific xml like
`assign.xml`).

The course-module wrapper — `course_modules` row + the format/section
linkage. Tells Moodle "this activity sits in section X with these
visibility, group, and completion settings". Pairs with the
activity-specific xml (which carries the activity *content*).

## Tree

```
<module id version>                      ← outer envelope; version is a string like "2024100700"
  modulename, sectionid, sectionnumber, idnumber,
  added, score, indent, visible, visibleoncoursepage,
  visibleold, groupmode, groupingid,
  completion, completiongradeitemnumber, completionpassgrade,
  completionview, completionexpected,
  availability, showdescription, downloadcontent, lang
  <plugin_format_<format>_module>        ← course-format-specific module data (rare)
  <plugin_report_*>, <plugin_plagiarism_*>, <plugin_local_*>, <plugin_tool_*>
  <tags>
    <tag id> name, rawname
```

## `<module>` element → source mapping

Source SQL — joins `course_modules`, `modules`, `config_plugins`, and `course_sections` to populate the `version`, `modulename`, `sectionid`, `sectionnumber` fields that aren't on `course_modules` itself:

```sql
SELECT cm.*, cp.value AS version, m.name AS modulename, s.id AS sectionid, s.section AS sectionnumber
  FROM {course_modules} cm
  JOIN {modules} m ON m.id = cm.module
  JOIN {config_plugins} cp ON cp.plugin = CONCAT('mod_', m.name) AND cp.name = 'version'
  JOIN {course_sections} s ON s.id = cm.section
 WHERE cm.id = ?
```

| XML element | Source DB column / value | Notes |
|---|---|---|
| attribute `id` | `course_modules.id` (cmid) | |
| attribute `version` | `config_plugins.value` for `mod_<modname>/version` | string like `"2024100700"` — pinpoints the module-version that created this row, used by restore for compat checks |
| `<modulename>` | `modules.name` (joined) | `assign`, `quiz`, `forum`, `label`, `page`, `url`, `resource` |
| `<sectionid>` | `course_sections.id` (joined via `cm.section`) | id of the parent section row |
| `<sectionnumber>` | `course_sections.section` (joined) | the section's *ordinal* (0..N), not its id |
| `<idnumber>` | `course_modules.idnumber` | CHAR(100) — external system reference; we leave NULL |
| `<added>` | `course_modules.added` | unix ts |
| `<score>` | `course_modules.score` | int — legacy; usually 0 |
| `<indent>` | `course_modules.indent` | int — visual indent (0..15) |
| `<visible>` | `course_modules.visible` | bool — overall visibility |
| `<visibleoncoursepage>` | `course_modules.visibleoncoursepage` | bool — show on course page (vs hide but accessible) |
| `<visibleold>` | `course_modules.visibleold` | bool — preserved visibility for unhide |
| `<groupmode>` | `course_modules.groupmode` | int enum: 0 none, 1 separate, 2 visible |
| `<groupingid>` | `course_modules.groupingid` | grouping id; 0 = none |
| `<completion>` | `course_modules.completion` | int: 0 none, 1 manual, 2 automatic |
| `<completiongradeitemnumber>` | `course_modules.completiongradeitemnumber` | NULL or grade item number for completion-on-grade |
| `<completionpassgrade>` | `course_modules.completionpassgrade` | bool |
| `<completionview>` | `course_modules.completionview` | bool — completion requires view |
| `<completionexpected>` | `course_modules.completionexpected` | unix ts; 0 = no expectation |
| `<availability>` | `course_modules.availability` | JSON availability tree (note: NOT aliased here as it is for `<section>`) |
| `<showdescription>` | `course_modules.showdescription` | bool — show intro on course page |
| `<downloadcontent>` | `course_modules.downloadcontent` | int: 1 yes, 0 no, NULL site default |
| `<lang>` | `course_modules.lang` | forced language for this module; '' = none |

## `<tag>` element → source mapping

Source SQL filters `tag_instance` on `itemtype='course_modules', component='core', itemid=<cmid>`:

```sql
SELECT t.id, t.name, t.rawname
  FROM {tag} t
  JOIN {tag_instance} ti ON ti.tagid = t.id
 WHERE ti.itemtype = 'course_modules'
   AND ti.component = 'core'
   AND ti.itemid = ?
```

We don't emit module tags.

## Source aliases

None at the module level. (Notably, `<availability>` is *not* aliased here — only at the `<section>` level. The section alias exists because of an old name clash; cm-level availability never had that conflict.)

## File annotations

None at the module level — file annotations happen inside the activity-specific stepslib (e.g., `mod_quiz/intro` is annotated in `quiz_stepslib.php`).

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<module>` | `grouping` | `groupingid` |

## Plugin hooks

```php
$this->add_plugin_structure('format', $module, false);   // exactly one
$this->add_plugin_structure('report', $module, true);
$this->add_plugin_structure('plagiarism', $module, true);
$this->add_plugin_structure('local', $module, true);
$this->add_plugin_structure('tool', $module, true);
```

For `format_topics`/`format_weeks`, the `<plugin_format_<x>_module>` subtree is empty.

## Scope

We emit one `<module>` per Canvas item that maps to a Moodle activity.
The `<availability>` JSON tree is where Canvas's "release this on date X"
or "require completion of Y first" rules would land if we ever map them
— today we leave it NULL (no availability conditions). Same for
completion: we set `<completion>=0` (off) by default.
