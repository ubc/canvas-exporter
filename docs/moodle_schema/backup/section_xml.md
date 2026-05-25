# `section.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_section_structure_step::define_structure()` (lines ~411–457).

**Output file:** `sections/section_<id>/section.xml` (one per course section).

## Tree

```
<section id>                             ← outer envelope
  number,                                ⚠️ alias of course_sections.section
  name, summary, summaryformat, sequence, visible,
  availabilityjson,                      ⚠️ alias of course_sections.availability
  component, itemid, timemodified
  <plugin_format_<format>_section>       ← format-specific section data (rare)
  <plugin_local_*>                       ← local plugin hooks
  <course_format_options>
    <id> format, name, value
```

## ⚠️ Two source aliases here

| DB column | XML element | Why |
|---|---|---|
| `course_sections.section` | `<number>` | "section" was already taken by the parent element name |
| `course_sections.availability` | `<availabilityjson>` | An older nested element used the bare `availability` name; the alias avoids the clash |

If you write `<section>` (the column name) for the section's ordinal
position, restore drops it and the section ends up unnumbered. Use
`<number>`. Same for `<availability>` vs `<availabilityjson>`.

## `<section>` element → source mapping

Source: `set_source_table('course_sections', ['id' => backup::VAR_SECTIONID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `course_sections.id` | section id |
| `<number>` | **`course_sections.section`** ⚠️ | **alias** — the section's ordinal position (0 = General) |
| `<name>` | `course_sections.name` | CHAR(255), nullable; falls back to "Topic N" / "Week of …" if null |
| `<summary>` | `course_sections.summary` | TEXT — section description shown above the activities |
| `<summaryformat>` | `course_sections.summaryformat` | format enum |
| `<sequence>` | `course_sections.sequence` | comma-separated list of `course_modules.id` in display order |
| `<visible>` | `course_sections.visible` | bool — 0 hides the whole section |
| `<availabilityjson>` | **`course_sections.availability`** ⚠️ | **alias** — JSON-encoded availability tree (date/grade conditions) |
| `<component>` | `course_sections.component` | usually NULL; non-null when section is owned by a plugin (e.g. delegate sections) |
| `<itemid>` | `course_sections.itemid` | usually NULL; instance id when component is set |
| `<timemodified>` | `course_sections.timemodified` | unix ts |

## `<course_format_options>` element → source mapping

Source SQL filters on the section's id, joining through course to ensure the format is current:

```sql
SELECT cfo.id, cfo.format, cfo.name, cfo.value
  FROM {course} c
  JOIN {course_format_options} cfo ON cfo.courseid = c.id AND cfo.format = c.format
 WHERE c.id = ? AND cfo.sectionid = ?
```

Rows here are section-level format options; course-level options live in `course.xml`. For `format_topics`, this block is usually empty.

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<section>` | `course_sections.section` | `<number>` |
| `<section>` | `course_sections.availability` | `<availabilityjson>` |

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `course` | `section` | `id` (section id) | `<summary>` body images |

## ID annotations

None.

## Plugin hooks

```php
$this->add_plugin_structure('format', $section, false);   // exactly one course-format subtree
$this->add_plugin_structure('local', $section, true);
```

The `<plugin_format_<x>_section>` subtree is empty for `topics` and `weeks` — those formats store nothing extra at the section level beyond the standard `<course_format_options>` rows.

## Scope

We emit one `<section>` per Canvas module. `<sequence>` is the critical
field — it's the comma-separated `course_modules.id` list that decides
the order activities appear within the section. Get this wrong and
activities show in id order (which is roughly creation order, not
Canvas order).
