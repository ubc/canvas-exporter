# `moodle_backup.xml` — the manifest

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_main_structure_step::define_structure()` (lines ~2107–2300+).

**Output file:** `moodle_backup.xml` at the .mbz root. **The file
restore reads first** to know what's in the backup.

The manifest. Lists every activity / section / course included, plus
the backup metadata (Moodle version, original site, date, settings).
Restore uses this to:

1. Decide whether the .mbz is compatible (`backup_version`).
2. Build the file tree of "what subdirectories to descend into" (`directory` fields).
3. Resolve cross-references (e.g., re-link an activity's section by `sectionid`).
4. Surface the per-thing settings to the restore UI (the `<settings>` block).

If `moodle_backup.xml` is malformed or missing a referenced activity,
the whole restore aborts before reading anything else. **Get this
right or nothing else matters.**

## Tree

```
<moodle_backup>                          ← root
  <information>
    name, moodle_version, moodle_release,
    backup_version, backup_release, backup_date,
    mnet_remoteusers,
    include_files, include_file_references_to_external_content,
    original_wwwroot, original_site_identifier_hash,
    original_course_id, original_course_format,
    original_course_fullname, original_course_shortname,
    original_course_startdate, original_course_enddate,
    original_course_contextid, original_system_contextid

    <details>
      <detail backup_id>
        type, format, interactive, mode, execution, executiontime

    <contents>
      <activities>
        <activity>
          moduleid, sectionid, modulename, title, directory, insubsection
      <sections>
        <section>
          sectionid, title, directory, parentcmid, modname
      <course>
        courseid, title, directory

    <settings>
      <setting>
        level, section, activity, name, value
```

## `<information>` element → source values

These are *not* DB columns — they're computed in PHP at backup time and passed via `set_source_array`.

| XML element | Source / value | Notes |
|---|---|---|
| `<name>` | the `filename` setting | the .mbz filename |
| `<moodle_version>` | `$CFG->version` | numeric (e.g. `2024100100`) |
| `<moodle_release>` | `$CFG->release` | string (e.g. `4.5.11`) |
| `<backup_version>` | `$CFG->backup_version` | numeric — restore will *refuse* `.mbz`s with `backup_version > target's backup_version` |
| `<backup_release>` | `$CFG->backup_release` | string |
| `<backup_date>` | `time()` | unix ts when this backup was generated |
| `<mnet_remoteusers>` | derived | bool — whether MNet remote users are referenced |
| `<include_files>` | derived | bool — whether `files.xml` has any rows |
| `<include_file_references_to_external_content>` | derived | bool |
| `<original_wwwroot>` | `$CFG->wwwroot` | the source site's URL — used by `decode_content_links` to detect old-site URLs in HTML |
| `<original_site_identifier_hash>` | `md5(get_site_identifier())` | hash of source site id; used to detect "is this a same-site restore?" (informs choices like preserving user ids) |
| `<original_course_id>` | the source course id | for "restore over the original" detection |
| `<original_course_format>` | derived | `topics`, `weeks`, … |
| `<original_course_fullname>`, `<original_course_shortname>` | derived | source titles |
| `<original_course_startdate>`, `<original_course_enddate>` | derived | unix ts |
| `<original_course_contextid>`, `<original_system_contextid>` | derived | context ids |

## `<detail>` element

| XML element | Source value |
|---|---|
| attribute `backup_id` | the backup uniqueid |
| `<type>` | `course`, `activity`, `section` (controller's backup type) |
| `<format>` | `moodle2` (the backup format) |
| `<interactive>` | bool |
| `<mode>` | `general`, `import`, `hub`, `automated`, `same_site`, `goto`, `convert`, `async`, `copy` |
| `<execution>` | `inmemory`, `delayed` |
| `<executiontime>` | unix ts (when delayed; 0 for inmemory) |

## `<contents>` block

The crucial part — restore reads this to know *what* to look for.

### `<activity>` element

| XML element | Source / value |
|---|---|
| `<moduleid>` | the cmid (course_module id) |
| `<sectionid>` | the parent section id |
| `<modulename>` | `assign`, `quiz`, `forum`, etc. |
| `<title>` | the activity name |
| `<directory>` | the path inside the .mbz where this activity's xml lives, e.g. `activities/quiz_42` |
| `<insubsection>` | bool |

⚠️ **Get `<directory>` wrong and restore can't find the activity's `<modname>.xml`.** The directory must exist in the .mbz zip and contain at minimum: `<modname>.xml`, `module.xml`, `inforef.xml`, `roles.xml`, `grades.xml` (if gradeable), and `grading.xml` (if advanced grading).

### `<section>` element

| XML element | Source / value |
|---|---|
| `<sectionid>` | the section id |
| `<title>` | the section name |
| `<directory>` | path, e.g. `sections/section_3` |
| `<parentcmid>` | for delegate sections (sections owned by a module like `subsection`); 0 normally |
| `<modname>` | the owning modname for delegate sections |

### `<course>` element

| XML element | Source / value |
|---|---|
| `<courseid>` | the course id |
| `<title>` | the course full name |
| `<directory>` | always `course` |

## `<setting>` element

| XML element | Source / value |
|---|---|
| `<level>` | `root`, `course`, `section`, `activity` |
| `<section>` | for level=section: the section name (e.g. `section_3`) |
| `<activity>` | for level=activity: the activity ref (e.g. `quiz_42`) |
| `<name>` | the setting name (`filename`, `users`, `userinfo`, `groups`, `role_assignments`, `customfield`, …) |
| `<value>` | the setting's value (`1`/`0` for bool, string for filename, etc.) |

This block is what restore shows in its "select what to include" UI.
The defaults match what the backup itself used — restore can override
them.

## Source aliases

None.

## File annotations

None.

## ID annotations

None.

## Scope

We emit the full manifest. **The `<directory>` paths must match the actual zip-internal paths** byte-for-byte, or restore fails immediately. Sections + activities should be enumerated even if some are empty.
