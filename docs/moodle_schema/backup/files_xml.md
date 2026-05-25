# `files.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_final_files_structure_step::define_structure()` (lines ~2069–2101).

**Output file:** `files.xml` at the .mbz root.

The global file index — one `<file>` row per `mdl_files` row marked
"final" by upstream `annotate_files()` calls. The actual file blobs are
stored in the `files/` subdirectory of the .mbz, keyed by `contenthash`
(2-char-prefix sharded paths like `files/ab/abc123…`).

## How files end up here

1. Per-module stepslibs call `$element->annotate_files($component, $area, $itemid_field)` — this records intent in `backup_ids_temp`.
2. After all activity steps run, `backup_annotate_all_question_files` (and similar) materialise the annotations into final-marked `backup_ids_temp` entries.
3. This step (`backup_final_files_structure_step`) emits the `<file>` rows for everything marked `'filefinal'`.
4. A separate execution step copies the actual blob from Moodle's filedir to the .mbz `files/` directory.

## Tree

```
<files>                                  ← root (no extra envelope)
  <file id>
    contenthash, contextid, component, filearea, itemid,
    filepath, filename, userid, filesize,
    mimetype, status, timecreated, timemodified,
    source, author, license, sortorder,
    repositorytype, repositoryid, reference
```

## `<file>` element → source mapping

Source SQL — joins `files` with `files_reference` and `repository_instances`/`repository` for external references (Box, Dropbox, etc.), filtered to only the ids in `backup_ids_temp` with itemname `'filefinal'`:

```sql
SELECT f.*, r.type AS repositorytype, fr.repositoryid, fr.reference
  FROM {files} f
       LEFT JOIN {files_reference} fr ON fr.id = f.referencefileid
       LEFT JOIN {repository_instances} ri ON ri.id = fr.repositoryid
       LEFT JOIN {repository} r ON r.id = ri.typeid
       JOIN {backup_ids_temp} bi ON f.id = bi.itemid
 WHERE bi.backupid = ?
   AND bi.itemname = 'filefinal'
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `files.id` | the source-side file id |
| `<contenthash>` | `files.contenthash` | sha1 of the blob; **the key into the `files/<2char>/<hash>` blob path** |
| `<contextid>` | `files.contextid` | the file's owning context (module, course, user, etc.) |
| `<component>` | `files.component` | e.g. `mod_quiz`, `mod_resource`, `qtype_essay`, `course`, `grading` |
| `<filearea>` | `files.filearea` | `intro`, `content`, `attachment`, `feedback`, etc. — the area name the matching `annotate_files()` declared |
| `<itemid>` | `files.itemid` | id of the owning row inside the component (e.g. assign_grade.id for assignfeedback files); 0 if the area uses no itemid |
| `<filepath>` | `files.filepath` | virtual directory path inside the area; always starts and ends with `/` (e.g. `/`, `/subfolder/`) |
| `<filename>` | `files.filename` | the file name; `'.'` for directory entries |
| `<userid>` | `files.userid` | uploader's id; nullable |
| `<filesize>` | `files.filesize` | bytes |
| `<mimetype>` | `files.mimetype` | |
| `<status>` | `files.status` | int — 0 normal, 666 deleted-but-kept-for-undo |
| `<timecreated>`, `<timemodified>` | same | |
| `<source>` | `files.source` | original source description (URL, path) |
| `<author>` | `files.author` | author name as recorded at upload |
| `<license>` | `files.license` | license short name (e.g. `unknown`, `allrightsreserved`, `cc`) |
| `<sortorder>` | `files.sortorder` | int — used for ordered file lists (e.g. assign attachments) |
| `<repositorytype>` | `repository.type` (joined) | for external-repo references; null for local files |
| `<repositoryid>` | `files_reference.repositoryid` (joined) | null for local files |
| `<reference>` | `files_reference.reference` (joined) | null for local files |

## Restore-side semantics

On restore, Moodle:

1. Reads each `<file>` element.
2. Looks up the blob by `<contenthash>` in the .mbz's `files/` directory.
3. Inserts a new `mdl_files` row, **remapping** `contextid` and `itemid` to the restored target's ids (using inforef.xml's annotations to match `<itemid>` source → target).
4. The actual blob is added to the destination filedir if not already present (deduplication by `contenthash`).

This is why `annotate_files($component, $area, $itemid_field)` matters
so much: the `itemid_field` tells the restore *which* element's id to
remap into the new file row. Get it wrong and files end up orphaned —
present in the destination filedir but unattached to the activity.

## Source aliases

None.

## File annotations

This step *consumes* the annotations made by all earlier steps; it doesn't add any of its own.

## ID annotations

None.

## Scope

We emit one `<file>` per blob attached to anything we backed up. When
the `canvas-exporter pipeline` run has staged `.imscc` cartridges next to
the bundles (Phase 1 output), the Moodle emitter pulls blobs from the
IMSCC's `web_resources/` into `mod_resource/content` and rewrites inline
Canvas file URLs to `@@PLUGINFILE@@` references in pages, assignments,
forums, quizzes — so they show up here.

Without an `.imscc` in staging, this file is essentially empty — Canvas
file URLs in HTML stay as absolute URLs and the Phase 3 combine instead
emits a separate `<course_id>-files.zip` alongside the metadata-only
`.mbz` (see the conventions note in `../../CLAUDE.md`).
