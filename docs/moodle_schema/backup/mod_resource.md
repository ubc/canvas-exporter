# `mod_resource` — `resource.xml`

**Source:** `mod/resource/backup/moodle2/backup_resource_stepslib.php` →
`backup_resource_activity_structure_step::define_structure()` (60 lines).

**Output file:** `resource.xml`.

The file-attachment activity. The actual file blob lives in the
`mod_resource/content` file area (annotated below); `resource.xml` only
carries the metadata.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <resource id>
    name, intro, introformat, tobemigrated,
    legacyfiles, legacyfileslast, display,
    displayoptions, filterfiles, revision, timemodified
```

## `<resource>` element → source mapping

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `resource.id` | activity id |
| `<name>` | `resource.name` | CHAR(255) |
| `<intro>` | `resource.intro` | TEXT — description shown on the resource view page |
| `<introformat>` | `resource.introformat` | |
| `<tobemigrated>` | `resource.tobemigrated` | int — 1 if pending legacy migration; 0 normally |
| `<legacyfiles>` | `resource.legacyfiles` | int |
| `<legacyfileslast>` | `resource.legacyfileslast` | unix ts |
| `<display>` | `resource.display` | int — 0 auto, 1 embed, 5 force download, 6 open, 7 popup, 8 in frame |
| `<displayoptions>` | `resource.displayoptions` | TEXT — serialised PHP array |
| `<filterfiles>` | `resource.filterfiles` | int — 1 if filters apply to file content |
| `<revision>` | `resource.revision` | int — bumped on file change |
| `<timemodified>` | `resource.timemodified` | unix ts |

Source: `set_source_table('resource', ['id' => backup::VAR_ACTIVITYID])`.

## File areas

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_resource` | `intro` | `null` | `<intro>` body images |
| `mod_resource` | `content` | `null` | the actual resource file (PDF, image, doc, etc.) |

Both areas have no itemid (one bucket per resource). For our exports, the
`content` area is where `--imscc-dir` blobs land — see
`src/canvas_export/emitters/moodle/files/` for how Canvas-side file blobs
get attached here.

## Source aliases

None.

## ID annotations

None.

## Scope

Everything is course content.

## Activity task

`backup_resource_activity_task::encode_content_links()` is more elaborate
than other modules because mod_resource absorbed several legacy modules
(file, ims, etc.); it rewrites view URLs for resources *and* the legacy
modules that now resolve to a resource. Not relevant to our export side.
