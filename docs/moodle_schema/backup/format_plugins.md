# `format_*` course-format plugins

Course formats hook into `<course>`, `<section>`, and `<module>`
elements via `add_plugin_structure('format', ...)`. The format identity
is communicated via `<format>topics</format>` (or `weeks`, etc.) on the
`<course>` element; the per-element subtrees can carry format-specific
extras.

**Hook points (across the core stepslib):**

```php
$this->add_plugin_structure('format', $course, false);    // in backup_course_structure_step
$this->add_plugin_structure('format', $section, false);   // in backup_section_structure_step
$this->add_plugin_structure('format', $module, false);    // in backup_module_structure_step
```

**Wrapper naming:** `<plugin_format_<name>_course>`,
`<plugin_format_<name>_section>`, `<plugin_format_<name>_module>`.

Each format adds at most one wrapper per scope (the third argument to
`add_plugin_structure` is `false`).

## Coverage at v4.5.11

| Plugin | Has backup file? | What it stores |
|---|---|---|
| `format_topics` | ❌ | none — empty wrappers; format identity travels via `<course><format>topics</format></course>` |
| `format_weeks` | ❌ | none — same; week dates derive from `<course><startdate>` |
| `format_singleactivity` | ❌ | none — only one activity allowed; format settings (which activity) live in `course_format_options` |
| `format_social` | ❌ | none |

**No core course format ships its own backup file in 4.5.11.** Format
plugins typically rely on:

1. The `<course><format>` element to identify themselves on restore.
2. The `<course_format_options>` block in `course.xml` for course-level format settings (one row per `name`/`value` pair).
3. The `<course_format_options>` block in `section.xml` for section-level format settings.

So a `topics`-formatted course backup looks like:

```xml
<course>
  ...
  <format>topics</format>
  ...
  <courseformatoptions>
    <courseformatoption>
      <courseid>...</courseid>
      <format>topics</format>
      <sectionid>0</sectionid>
      <name>coursedisplay</name>
      <value>0</value>
    </courseformatoption>
    <courseformatoption>
      <name>hiddensections</name>
      <value>1</value>
      ...
    </courseformatoption>
  </courseformatoptions>
</course>
```

…and the `<plugin_format_topics_course>` wrapper that
`add_plugin_structure` emits is *empty* (the plugin's
`define_*_plugin_structure()` returns `null` or doesn't override).

## What we emit

We emit `<format>topics</format>` on `<course>` and the standard
`<courseformatoptions>` block. Section-level options likewise come from
the framework. No `<plugin_format_*>` wrappers are populated.

## If we ever switch to `format_weeks`

Set `<format>weeks</format>` and `<startdate>` to the course start
unix-ts. The weeks format derives section dates from `startdate +
section_number * 7 days`. No other change required.
