# `mod_data` — `data.xml`

**Source:** `mod/data/backup/moodle2/backup_data_stepslib.php` →
`backup_data_activity_structure_step::define_structure()` (143 lines).

**Output file:** `data.xml`.

The "Database" activity — a structured user-content collection. The
teacher defines fields (`<fields>`); students add records (`<records>`,
each with one `<content>` row per field); records can be rated and
tagged. **Fields are content; records, ratings, and per-record tags are
all student data and suppressed.**

⚠️ The element is literally `<data>` — DB table `data`, XML element
`<data>`. Don't confuse with the wider Moodle "data backup" terminology
or with HTML5 `<data>` elements; this is Database-Activity specific.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <data id>
    name, intro, introformat, comments,
    timeavailablefrom, timeavailableto, timeviewfrom, timeviewto,
    requiredentries, requiredentriestoview, maxentries, rssarticles,
    singletemplate, listtemplate, listtemplateheader, listtemplatefooter,
    addtemplate, rsstemplate, rsstitletemplate, csstemplate,
    jstemplate, asearchtemplate, approval, manageapproved, scale,
    assessed, assesstimestart, assesstimefinish, defaultsort,
    defaultsortdir, editany, notification, timemodified, config, completionentries

    ── field definitions (content) ──
    <fields>
      <field id>
        type, name, description, required,
        param1 … param10

    ── student-only subtrees (gated on userinfo) ──
    <records>
      <record id>
        userid, groupid, timecreated, timemodified, approved
        <contents>
          <content id>
            fieldid, content, content1, content2, content3, content4
        <ratings>
          <rating id>
            component, ratingarea, scaleid, value, userid, timecreated, timemodified
                                              ↑ alias of `rating.rating` (DB column)

    <recordstags>
      <tag id> itemid, rawname
```

## `<data>` element → source mapping

Source: `set_source_table('data', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `data.id` | activity id |
| `<name>` | `data.name` | CHAR(255) |
| `<intro>` | `data.intro` | TEXT — activity description |
| `<introformat>` | `data.introformat` | |
| `<comments>` | `data.comments` | bool — comments enabled on entries |
| `<timeavailablefrom>`, `<timeavailableto>` | same | unix ts — when students can add/edit entries |
| `<timeviewfrom>`, `<timeviewto>` | same | unix ts — when entries are visible |
| `<requiredentries>` | `data.requiredentries` | int — minimum entries a student must add |
| `<requiredentriestoview>` | `data.requiredentriestoview` | int — must add this many before seeing others' entries |
| `<maxentries>` | `data.maxentries` | int — cap on entries per student (0 = no limit) |
| `<rssarticles>` | `data.rssarticles` | int — number of entries in RSS feed (0 = no RSS) |
| `<singletemplate>` | `data.singletemplate` | TEXT — HTML template for single-entry view |
| `<listtemplate>` | `data.listtemplate` | TEXT — HTML template for list view (per-entry block) |
| `<listtemplateheader>` | `data.listtemplateheader` | TEXT — HTML rendered before the list |
| `<listtemplatefooter>` | `data.listtemplatefooter` | TEXT — HTML rendered after the list |
| `<addtemplate>` | `data.addtemplate` | TEXT — HTML form template for entry add/edit |
| `<rsstemplate>` | `data.rsstemplate` | TEXT — RSS item body template |
| `<rsstitletemplate>` | `data.rsstitletemplate` | TEXT — RSS item title template |
| `<csstemplate>` | `data.csstemplate` | TEXT — custom CSS |
| `<jstemplate>` | `data.jstemplate` | TEXT — custom JS |
| `<asearchtemplate>` | `data.asearchtemplate` | TEXT — advanced search form template |
| `<approval>` | `data.approval` | bool — entries need teacher approval before being visible |
| `<manageapproved>` | `data.manageapproved` | bool — students can edit/delete after approval |
| `<scale>` | `data.scale` | scale id (positive = grade scale, negative = id of `scale` row) |
| `<assessed>`, `<assesstimestart>`, `<assesstimefinish>` | same | rating gating |
| `<defaultsort>` | `data.defaultsort` | int — FK to `data_fields.id` to sort by (0 = `timeadded`) |
| `<defaultsortdir>` | `data.defaultsortdir` | enum 0/1: asc / desc |
| `<editany>` | `data.editany` | bool — (legacy, mostly unused) |
| `<notification>` | `data.notification` | bool — notify teacher on new entry |
| `<timemodified>` | `data.timemodified` | |
| `<config>` | `data.config` | TEXT — JSON-encoded config map (used for the new "preset" mechanism among other things) |
| `<completionentries>` | `data.completionentries` | int — completion threshold (entries-added count) |

## `<field>` element → source mapping

Source: `set_source_sql('SELECT * FROM {data_fields} WHERE dataid = ?', [VAR_PARENTID])`.

The SQL form is used (rather than `set_source_table`) but the filter is
the same. No ordering is specified — restore relies on `id ASC`
implicitly from the SELECT, which means fields restore in creation
order.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `data_fields.id` | |
| `<type>` | `data_fields.type` | CHAR(255) — field qtype name: `text`, `textarea`, `number`, `date`, `menu`, `radiobutton`, `checkbox`, `url`, `picture`, `file`, `latlong`, `multimenu` |
| `<name>` | `data_fields.name` | CHAR(255) — field label |
| `<description>` | `data_fields.description` | TEXT — field help text |
| `<required>` | `data_fields.required` | bool |
| `<param1>` … `<param10>` | same column names | TEXT — type-specific config (e.g. `radiobutton.param1` = newline-separated options, `text.param1` = "use autolink") |

`param1`–`param10` are deliberately generic: each `type` interprets them
differently. The Database-activity README inside Moodle is the
authoritative reference, but for export purposes treat them as opaque
strings.

## `<record>` (per entry) → source mapping

Source (only when `userinfo`):
`set_source_table('data_records', ['dataid' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `data_records.id` | |
| `<userid>` | `data_records.userid` | |
| `<groupid>` | `data_records.groupid` | |
| `<timecreated>`, `<timemodified>` | same | |
| `<approved>` | `data_records.approved` | bool — only relevant when `data.approval = 1` |

## `<content>` (per field per record) → source mapping

Source (only when `userinfo`):
`set_source_table('data_content', ['recordid' => backup::VAR_PARENTID])`.

⚠️ The parent here is `<record>`, so `VAR_PARENTID = record.id`. One
`data_content` row per (record, field) pair — sparse: not every field
has a content row for every record (unset fields produce no row).

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `data_content.id` | |
| `<fieldid>` | `data_content.fieldid` | FK to `data_fields.id` |
| `<content>` | `data_content.content` | TEXT — primary value (text, number, date, url, filename, …) |
| `<content1>` | `data_content.content1` | TEXT — secondary value (e.g. `url`: link text; `file`: original filename when content is the contenthash) |
| `<content2>`, `<content3>`, `<content4>` | same | TEXT — tertiary slots (e.g. `latlong` uses content1+content2 for lat/lng) |

Each `type` decides how many of the four `content*` slots it uses; the
backup carries all four regardless. **The actual file blob for `file`
and `picture` fields is *not* in `<content>` itself** — it's annotated
via the `mod_data/content` filearea keyed on `data_content.id` and
written to `files.xml`. See the File annotations table below.

## `<rating>` (per record rating) → source mapping

Source (only when `userinfo`):

```php
$rating->set_source_table('rating', [
    'contextid'  => backup::VAR_CONTEXTID,
    'itemid'     => backup::VAR_PARENTID,    // record id
    'component'  => is_sqlparam('mod_data'),
    'ratingarea' => is_sqlparam('entry'),
]);
$rating->set_source_alias('rating', 'value');
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `rating.id` | |
| `<component>` | `rating.component` | always `'mod_data'` here |
| `<ratingarea>` | `rating.ratingarea` | always `'entry'` here |
| `<scaleid>` | `rating.scaleid` | |
| `<value>` | **`rating.rating`** ⚠️ | **alias** — same trap as `mod_forum` |
| `<userid>` | `rating.userid` | the rater |
| `<timecreated>`, `<timemodified>` | same | |

## `<tag>` (per record tag) → source mapping

Source (only when `userinfo` AND `core_tag_tag::is_enabled('mod_data', 'data_records')`):

```sql
SELECT t.id, ti.itemid, t.rawname
  FROM {tag} t
  JOIN {tag_instance} ti ON ti.tagid = t.id
 WHERE ti.itemtype = 'data_records'
   AND ti.component = 'mod_data'
   AND ti.contextid = :context
```

⚠️ Note `<tag>` is rooted under `<recordstags>` (the wrapper element),
itself a direct child of `<data>` — *not* nested under `<record>`. One
flat list of tag refs for the whole activity; the `<itemid>` field
points back to the record.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `tag.id` | |
| `<itemid>` | `tag_instance.itemid` | FK back to `data_records.id` |
| `<rawname>` | `tag.rawname` | the tag display name |

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<rating>` | `rating.rating` | `<value>` |

Same alias as `mod_forum` — the global `rating` table column is named
`rating`, but every consumer renames it to `<value>` to avoid the
self-name collision.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_data` | `intro` | `null` | `<intro>` body images |
| `mod_data` | `content` | `id` (data_content id) | `<content>` blobs for `file`/`picture` fields |

⚠️ The `content` filearea is keyed on **`data_content.id`** (the
per-field, per-record row), **not** on `data_records.id`. Each uploaded
file lives at `(component='mod_data', filearea='content', itemid=<data_content.id>)`.

There's **no** annotated filearea for the per-template HTML
(`singletemplate`, `listtemplate`, `addtemplate`, …). Embedded images
inside those templates won't round-trip via `files.xml`; they have to
be referenced as plain URLs. (This is a known Moodle quirk, not a bug
in the backup code.)

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<data>` | `scale` | `scale` |
| `<record>` | `user` | `userid` |
| `<record>` | `group` | `groupid` |
| `<rating>` | `scale` | `scaleid` |
| `<rating>` | `user` | `userid` |

## Scope

| Element | We emit? |
|---|---|
| `<data>` (activity-level row) | ✅ yes — content |
| `<fields>` / `<field>` | ✅ yes — content (the field definitions) |
| Per-field `<param1>`…`<param10>` | ✅ yes — opaque type-specific config |
| `<records>` / `<record>` / `<contents>` / `<content>` | ❌ no — student data, gated on `userinfo` upstream too |
| `<ratings>` / `<rating>` | ❌ no — student data |
| `<recordstags>` / `<tag>` | ❌ no — student-applied tags |

Canvas has no 1:1 equivalent for `mod_data`. Canvas's "Pages"
collection is closer to `mod_wiki`; structured data collection in
Canvas is typically external (LTI tool or third-party). The emitter
does not target `mod_data` today.

⚠️ **Presets** (`/mod/data/preset.php`) are an admin-level
import/export mechanism for field definitions and templates — they are
**not** part of the activity backup. A preset is a separate `.zip`
file; the `data.xml` backup carries the *applied* field set, not the
preset id. There is no `<preset>` element in the backup.

## Activity task

`backup_data_activity_task` adds one step writing `data.xml`. No
subplugins, no extra settings.

`encode_content_links()` rewrites **four** URL forms (the most of any
of the simple-content mods — Database has both per-instance and
per-record links):

| Sentinel | Source URL |
|---|---|
| `$@DATAINDEX*<cmid>@$` | `/mod/data/index.php?id=<cmid>` |
| `$@DATAVIEWBYID*<cmid>@$` | `/mod/data/view.php?id=<cmid>` |
| `$@DATAVIEWBYD*<dataid>@$` | `/mod/data/view.php?d=<dataid>` |
| `$@DATAVIEWRECORD*<dataid>*<recordid>@$` | `/mod/data/view.php?d=<dataid>&rid=<recordid>` |

The last is the only sentinel in our scope that carries **two**
captured groups (`*<dataid>*<recordid>@$`). Most decoders parse
single-group sentinels; verify the regex if you ever consume Moodle's
own `.mbz` output.

We don't run the encoder on the export side.
