# `mod_url` — `url.xml`

**Source:** `mod/url/backup/moodle2/backup_url_stepslib.php` →
`backup_url_activity_structure_step::define_structure()` (59 lines).

**Output file:** `url.xml`.

Pure metadata — `mod_url` stores no user data and no inner elements.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <url id>
    name, intro, introformat, externalurl,
    display, displayoptions, parameters, timemodified
```

## `<url>` element → source mapping

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `url.id` | activity id |
| `<name>` | `url.name` | CHAR(255) |
| `<intro>` | `url.intro` | TEXT — description shown above the link |
| `<introformat>` | `url.introformat` | format enum |
| `<externalurl>` | `url.externalurl` | CHAR(255) — the link target |
| `<display>` | `url.display` | int enum — 0 auto, 1 embed, 5 open, 6 popup, 7 in frame |
| `<displayoptions>` | `url.displayoptions` | TEXT — serialised PHP array of width/height/etc. |
| `<parameters>` | `url.parameters` | TEXT — serialised array of additional URL params to append at view time |
| `<timemodified>` | `url.timemodified` | unix ts |

Source: `set_source_table('url', ['id' => backup::VAR_ACTIVITYID])`.

## File areas

| Component | Area | itemid |
|---|---|---|
| `mod_url` | `intro` | `null` |

The `externalurl` itself is a string, not a file area; only the `<intro>`
description can carry embedded images.

## Source aliases

None.

## ID annotations

None.

## Scope

Everything is course content.

## Activity task

`backup_url_activity_task` defines `encode_content_links` to rewrite
intra-Moodle links to URL-resource view pages. Not relevant to our
exports (we don't generate Moodle-internal URLs).
