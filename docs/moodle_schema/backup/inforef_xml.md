# `inforef.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_inforef_structure_step::define_structure()` (lines ~2006–2037).

**Output file:** Multiple per .mbz — one at the activity-task scope
(`activities/<modname>_<cmid>/inforef.xml`), one at the section scope
(`sections/section_<id>/inforef.xml`), one at the block scope, plus a
final course-level one.

The list of "id annotations" each scope made — i.e., every id this
scope's XML refers to that needs to be remapped on restore (user ids,
group ids, scale ids, role ids, file ids, question ids, etc.).
**Effectively a manifest of foreign keys** the restore code must
resolve.

## Tree

```
<inforef>                                ← root (no extra envelope)
  <userref>      <user> <id>             ← from annotate_ids('user', ...)
  <groupref>     <group> <id>            ← from annotate_ids('group', ...)
  <groupingref>  <grouping> <id>
  <roleref>      <role> <id>
  <scaleref>     <scale> <id>
  <outcomeref>   <outcome> <id>
  <fileref>      <file> <id>             ← from annotate_files()
  <questionref>  <question> <id>
  <question_categoryref> <question_category> <id>
  <courseref>    <course> <id>
  ...                                    ← one wrapper per item type with annotations
```

The set of wrapper elements is dynamic — only item types with at least
one annotation in this scope appear. Empty types are omitted entirely
(no `<userref></userref>` if no users were annotated).

The wrapper-name pattern is `<{itemname}ref>` containing repeated
`<{itemname}><id>...</id></{itemname}>` rows.

## How it gets populated

- Every `$elem->annotate_ids('<type>', '<field>')` in any per-mod stepslib registers a record in `backup_ids_temp` with `itemname='<type>'`.
- Same for `annotate_files($component, $area, $itemid_field)` → registers as `itemname='file'`.
- Just before this step runs, the `move_inforef_annotations_to_final` execution step transforms in-flight annotations into "final" ones (resolves indirections like "any file in this filearea for this itemid").
- This step then queries `backup_ids_temp` per item type and emits the surviving rows.

## `<{itemname}>` element → source mapping

Source SQL is identical for every item type, just with a different `itemname` parameter:

```sql
SELECT itemid AS id
  FROM {backup_ids_temp}
 WHERE backupid = ?
   AND itemname = ?
```

| XML element | Source DB column |
|---|---|
| `<id>` (under each `<{itemname}>`) | `backup_ids_temp.itemid` |

There are no other fields — `inforef.xml` is a pure id list.

## Source aliases

None.

## File annotations

None — this step is the *output* of file annotations made elsewhere.

## ID annotations

None.

## Item types you might see

Common ones in our exports:

| `<{type}ref>` wrapper | When emitted |
|---|---|
| `<fileref>` | Always — file annotations from the activity stepslibs |
| `<question_categoryref>`, `<questionref>` | For quiz activities — populated by `backup_calculate_question_categories` |
| `<scaleref>` | If the activity references a custom scale (forum.scale, grade_items.scaleid pointing to a `mdl_scale` row) |
| `<outcomeref>` | If grade items use outcomes (we don't) |
| `<userref>`, `<groupref>`, `<groupingref>` | When `userinfo` / `groups` is on (we suppress) |
| `<roleref>` | From role overrides at the activity context (we don't emit) |
| `<courseref>` | Cross-course references (rare; e.g. course summaries that link to other courses) |

## Scope

We don't write `inforef.xml` directly — we just call `annotate_ids` and
`annotate_files` from our per-mod templates, and the framework emits
this file for us. **The thing to know**: every id you put in the XML
that refers to something Moodle might remap (a user, a group, a file,
another question) needs a matching `annotate_ids` or `annotate_files`
call upstream. Without it, restore has no idea the field is a foreign
key and won't remap it — so the value points at whatever id happened to
exist on the source side, which is usually meaningless on the
destination.

## Restore companion

The matching `restore_inforef_*` reads this file before the activity
data, building a remap table from source-side ids to whatever-was-just-
inserted ids. When the per-mod restore code then encounters a `<userid>`
or `<scaleid>`, it looks up the new value in that table.
