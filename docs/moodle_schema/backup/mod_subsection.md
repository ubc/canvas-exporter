# `mod_subsection` — `subsection.xml`

**Source:** `mod/subsection/backup/moodle2/backup_subsection_stepslib.php` →
`backup_subsection_activity_structure_step::define_structure()` (48 lines).

**Output file:** `subsection.xml`.

New in **Moodle 4.5** (Amaia Anabitarte / Moodle HQ, 2023). A
"subsection" is a module-shaped reference to a child course section
— rendered inline on the parent course page as a collapsible section
heading with the child section's contents underneath. It's a structural
device, not a content carrier: the only DB columns are `name` and
`timemodified`. The actual section-and-modules tree lives in normal
`course_sections` / `course_modules` rows.

The simplest activity in this codebase — even smaller than `mod_label`.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <subsection id>
    name, timemodified
```

No `<intro>` field. No nested children. No file areas.

## `<subsection>` element → source mapping

Source: `set_source_table('subsection', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `subsection.id` | activity id |
| `<name>` | `subsection.name` | CHAR(255) — section heading |
| `<timemodified>` | `subsection.timemodified` | unix ts |

## Source aliases

None.

## File areas

None. The stepslib makes no `annotate_files` calls — there's no
`mod_subsection/intro` area to populate.

## ID annotations

None.

## Scope

Everything is course content. No `if ($userinfo)` branches.

Note: the **child section** that a subsection module points at isn't
identified inside `subsection.xml` — the linkage is done at the
course-structure level via a sibling `course_sections` row with
`component='mod_subsection'` (per the 4.5 subsection design). Look at
`section_xml.md` for how that fits together.

## Activity task

`backup_subsection_activity_task::define_my_steps()` adds one step
(`backup_subsection_activity_structure_step` → `subsection.xml`).

`encode_content_links()` rewrites two URL forms:

- `/mod/subsection/index.php?id=` → `$@SUBSECTIONINDEX*<id>@$`
- `/mod/subsection/view.php?id=` → `$@SUBSECTIONVIEWBYID*<id>@$`

Quirk: the `require_once` line in `backup_subsection_activity_task.class.php`
has a double-slash typo (`//mod/subsection/...`) but PHP normalises it,
so it works. Don't copy the typo into emitter code.
