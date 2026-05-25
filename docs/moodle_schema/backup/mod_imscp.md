# `mod_imscp` — `imscp.xml`

**Source:** `mod/imscp/backup/moodle2/backup_imscp_stepslib.php` →
`backup_imscp_activity_structure_step::define_structure()` (61 lines).

**Output file:** `imscp.xml`.

IMS Content Package — a zipped, self-describing learning package
(IMS-CP 1.1.4). Moodle unpacks the zip into the `content` file area and
serves the manifest's organizations as navigable pages. Metadata only;
no student state.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <imscp id>
    name, intro, introformat, revision,
    keepold, structure, timemodified
```

Mono-tree, no nested children.

## `<imscp>` element → source mapping

Source: `set_source_table('imscp', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `imscp.id` | activity id |
| `<name>` | `imscp.name` | CHAR(255) |
| `<intro>` | `imscp.intro` | TEXT |
| `<introformat>` | `imscp.introformat` | |
| `<revision>` | `imscp.revision` | int — bumped on package re-upload |
| `<keepold>` | `imscp.keepold` | int — number of old package revisions to retain (-1 = all) |
| `<structure>` | `imscp.structure` | TEXT — cached imsmanifest tree (serialized PHP array of organizations) |
| `<timemodified>` | `imscp.timemodified` | unix ts |

## Source aliases

None.

## File areas

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_imscp` | `intro` | `null` | `<intro>` body images |
| `mod_imscp` | `backup` | `null` | uploaded package archive (the raw .zip) |
| `mod_imscp` | `content` | `null` | unpacked package contents (the served HTML/assets) |

Note from the stepslib author (Eloy Lafuente, verbatim):

> I don't like itemid used for "imaginative" things like "revisions"!
> Horrible use of itemid here. Ignoring for backup/restore purposes.

The `content` area uses `revision` as itemid in normal storage to keep
multiple versions side-by-side, but the backup deliberately collapses
this to `null` (i.e. takes only the current revision).

## ID annotations

None.

## Scope

Everything is course content. No `if ($userinfo)` branches.

## Activity task

`backup_imscp_activity_task::define_my_steps()` adds one step
(`backup_imscp_activity_structure_step` → `imscp.xml`).

`encode_content_links()` rewrites two URL forms:

- `/mod/imscp/index.php?id=` → `$@IMSCPINDEX*<id>@$`
- `/mod/imscp/view.php?id=` → `$@IMSCPVIEWBYID*<id>@$`
