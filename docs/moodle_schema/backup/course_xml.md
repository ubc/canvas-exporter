# `course.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_course_structure_step::define_structure()` (lines ~464–597 at tag `v4.5.11`).

**Output file:** `course/course.xml` at the course root of the .mbz.

The course-level metadata: shortname, fullname, summary, format
(topics/weeks/etc.), category placement, custom fields, course-format
options. Does **not** contain section data — that lives in
`sections/section_<n>/section.xml` per section (see `section_xml.md`).

## Tree

```
<course id contextid>                    ← outer envelope
  shortname, fullname, idnumber,
  summary, summaryformat, format, showgrades,
  newsitems, startdate, enddate,
  marker, maxbytes, legacyfiles, showreports,
  visible, groupmode, groupmodeforce, defaultgroupingid,
  lang, theme, timecreated, timemodified,
  requested, showactivitydates, showcompletionconditions, pdfexportfont,
  enablecompletion, completionstartonenrol, completionnotify,
  numsections                            ← injected for backwards-compat (see notes)
  ── plugin hooks ──
  <plugin_format_<formatname>_course>    ← course format-specific data (rare; topics/weeks have nothing)
  <plugin_theme_*>, <plugin_report_*>, <plugin_coursereport_*>, <plugin_plagiarism_*>, <plugin_local_*>, <plugin_tool_*>
  <category id>
    name, description
  <tags>
    <tag id> name, rawname
  <customfields>
    <customfield id> shortname, type, value, valueformat, valuetrust
  <courseformatoptions>
    <courseformatoption> courseid, format, sectionid, name, value
```

## `<course>` element → source mapping

Source: in-memory `set_source_array` on a single record fetched via `$DB->get_record('course', ['id' => courseid])`. The array is built with `contextid` injected from the task and `numsections` synthesised from `course_get_format()->get_last_section_number()` if the format uses sections (this is for restoring into older Moodle versions — see source comment).

| XML element | Source DB column / value | Notes |
|---|---|---|
| attribute `id` | `course.id` | |
| attribute `contextid` | task contextid (course context) | not from the row — injected |
| `<shortname>` | `course.shortname` | CHAR(255) |
| `<fullname>` | `course.fullname` | CHAR(254) — note: 254, not 255 |
| `<idnumber>` | `course.idnumber` | CHAR(100) |
| `<summary>` | `course.summary` | TEXT |
| `<summaryformat>` | `course.summaryformat` | |
| `<format>` | `course.format` | enum: `topics`, `weeks`, `singleactivity`, `social`. **Drives which `<plugin_format_*>` element appears** |
| `<showgrades>` | `course.showgrades` | bool |
| `<newsitems>` | `course.newsitems` | int — number of latest news items shown |
| `<startdate>`, `<enddate>` | same | unix ts |
| `<marker>` | `course.marker` | int — section number to highlight |
| `<maxbytes>` | `course.maxbytes` | per-file upload cap |
| `<legacyfiles>` | `course.legacyfiles` | int — 0/1/2; usually 0 |
| `<showreports>` | `course.showreports` | bool |
| `<visible>` | `course.visible` | bool |
| `<groupmode>`, `<groupmodeforce>`, `<defaultgroupingid>` | same | |
| `<lang>` | `course.lang` | forced language code or empty |
| `<theme>` | `course.theme` | forced theme name or empty |
| `<timecreated>`, `<timemodified>` | same | |
| `<requested>` | `course.requested` | bool |
| `<showactivitydates>`, `<showcompletionconditions>`, `<pdfexportfont>` | same | |
| `<enablecompletion>`, `<completionstartonenrol>`, `<completionnotify>` | same | |
| `<numsections>` | derived | not a real column — synthesised from format, only present if format uses sections |

## `<category>` element → source mapping

Source: `set_source_array` on a single record fetched from `course_categories` keyed by `course.category`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `course_categories.id` |
| `<name>` | `course_categories.name` |
| `<description>` | `course_categories.description` |

We typically don't preserve Canvas's account/sub-account hierarchy; the
target Moodle category is decided at restore time.

## `<courseformatoption>` element → source mapping

Source SQL filters `course_format_options` to **course-level options only** (`sectionid = 0`); section-level options are emitted in `section.xml`.

```sql
SELECT id, format, sectionid, name, value
  FROM {course_format_options}
 WHERE courseid = ? AND sectionid = 0
```

For format `topics`, common rows are `coursedisplay`, `hiddensections`. Names depend on the active format.

## `<customfield>` element → source mapping

Only emitted when the `customfield` setting is on (default: yes). Sources via `core_course\customfield\course_handler::create()->get_instance_data_for_backup()`. Used for course-level custom fields configured by the site admin.

## Source aliases

None at the course level.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `course` | `summary` | `null` | `<summary>` body images |
| `course` | `overviewfiles` | `null` | course summary files (the icon/cover image displayed on the course catalogue) |
| `course` | `legacy` | `null` | legacy course files (only when `legacyfiles` setting is on) |

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<course>` | `grouping` | `defaultgroupingid` |

## Plugin hook order

```php
$this->add_plugin_structure('format', $course, false);   // exactly one course-format subtree
$this->add_plugin_structure('theme', $course, true);
$this->add_plugin_structure('report', $course, true);
$this->add_plugin_structure('coursereport', $course, true);
$this->add_plugin_structure('plagiarism', $course, true);
$this->add_plugin_structure('local', $course, true);
$this->add_plugin_structure('tool', $course, true);
```

For `format_topics` and `format_weeks` (the two formats that ship a backup file), the `<plugin_format_<x>_course>` subtree is *empty* — they have no course-level extra data. The format identity is communicated entirely through `<format>topics</format>` (or `weeks`) on the `<course>` row.

## Scope

We emit the full `<course>` row and a `<category>` placeholder. Custom fields are emitted only if the source course has any. Tags and the courseformatoptions block are typically empty for our exports.
