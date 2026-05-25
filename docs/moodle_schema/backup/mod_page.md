# `mod_page` — `page.xml`

**Source:** `mod/page/backup/moodle2/backup_page_stepslib.php` →
`backup_page_activity_structure_step::define_structure()` (63 lines).

**Output file:** `page.xml`.

Single-content activity. The actual page body lives in the `<content>`
element (with its own file area), and the `<intro>` is just a short
description shown on listings.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <page id>
    name, intro, introformat,
    content, contentformat,
    legacyfiles, legacyfileslast,
    display, displayoptions,
    revision, timemodified
```

## `<page>` element → source mapping

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `page.id` | activity id |
| `<name>` | `page.name` | CHAR(255) |
| `<intro>` | `page.intro` | TEXT — listing-page description |
| `<introformat>` | `page.introformat` | |
| `<content>` | `page.content` | TEXT — the main page HTML body |
| `<contentformat>` | `page.contentformat` | format enum (1 = HTML) |
| `<legacyfiles>` | `page.legacyfiles` | int — 0 normally, present for old migrations |
| `<legacyfileslast>` | `page.legacyfileslast` | unix ts of last legacy migration |
| `<display>` | `page.display` | int — display mode (1 popup, 5 open) |
| `<displayoptions>` | `page.displayoptions` | TEXT — serialised PHP array |
| `<revision>` | `page.revision` | int — bumped each time content changes; used for cache busting |
| `<timemodified>` | `page.timemodified` | unix ts |

Source: `set_source_table('page', ['id' => backup::VAR_ACTIVITYID])`.

## File areas

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_page` | `intro` | `null` | `<intro>` body images |
| `mod_page` | `content` | `null` | `<content>` body images / embedded files |

Both areas have no itemid — there's only one bucket per page.

## Source aliases

None.

## ID annotations

None.

## Scope

Everything is course content.

## Activity task

`backup_page_activity_task::encode_content_links()` rewrites intra-Moodle
URLs to page index/view pages — not relevant to our exports.
