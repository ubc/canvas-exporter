# `mod_folder` — `folder.xml`

**Source:** `mod/folder/backup/moodle2/backup_folder_stepslib.php` →
`backup_folder_activity_structure_step::define_structure()` (59 lines).

**Output file:** `folder.xml`.

A bundle of files shown as a directory listing on the course page. Like
`mod_resource` but for many files at once. The file blobs live in the
`mod_folder/content` file area; `folder.xml` carries only metadata.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <folder id>
    name, intro, introformat, revision,
    timemodified, display, showexpanded, showdownloadfolder, forcedownload
```

The stepslib comment calls this a "mono-tree" — no nested children.

## `<folder>` element → source mapping

Source: `set_source_table('folder', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `folder.id` | activity id |
| `<name>` | `folder.name` | CHAR(255) |
| `<intro>` | `folder.intro` | TEXT — folder description |
| `<introformat>` | `folder.introformat` | |
| `<revision>` | `folder.revision` | int — bumped on file change |
| `<timemodified>` | `folder.timemodified` | unix ts |
| `<display>` | `folder.display` | int — 0 separate page, 1 inline on course page |
| `<showexpanded>` | `folder.showexpanded` | bool — initial sub-folder expand state |
| `<showdownloadfolder>` | `folder.showdownloadfolder` | bool — show "Download folder" button |
| `<forcedownload>` | `folder.forcedownload` | bool — force file download instead of inline preview |

## Source aliases

None.

## File areas

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_folder` | `intro` | `null` | `<intro>` body images |
| `mod_folder` | `content` | `null` | the folder's files (entire directory tree) |

Both areas have no itemid (one bucket per folder). The `content` area
preserves sub-folder hierarchy via `filepath` on each `<file>` entry in
`files.xml`.

## ID annotations

None. (Comment in source: `// Define id annotations - (none)`.)

## Scope

Everything is course content. The folder stepslib reads `userinfo` but
never branches on it — there's no student data to suppress.

## Activity task

`backup_folder_activity_task::define_my_steps()` adds one step
(`backup_folder_activity_structure_step` → `folder.xml`).

`encode_content_links()` rewrites two URL forms:

- `/mod/folder/index.php?id=` → `$@FOLDERINDEX*<id>@$`
- `/mod/folder/view.php?id=` → `$@FOLDERVIEWBYID*<id>@$`
