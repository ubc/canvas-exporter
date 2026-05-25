# `mod_wiki` — `wiki.xml`

**Source:** `mod/wiki/backup/moodle2/backup_wiki_stepslib.php` →
`backup_wiki_activity_structure_step::define_structure()` (131 lines).

**Output file:** `wiki.xml`.

A multi-page wiki. The teacher configures the activity (`<wiki>`);
each subwiki holds pages, synonyms, and inter-page links. Pages carry
revision history. **Only the `<wiki>` activity row is content; the
entire `<subwikis>` subtree (pages, versions, synonyms, links, tags)
is gated on `userinfo` and suppressed.**

⚠️ **`wikimode` controls how subwikis are partitioned, but the XML
shape is identical in all modes.** Three modes:

| `wiki.wikimode` | Number of `<subwiki>` rows | `subwiki.groupid` / `userid` |
|---|---|---|
| `collaborative` | 1 per group (or 1 total if no groups) | `groupid` set; `userid = 0` |
| `individual` | 1 per student (per group, if groups) | both set |

The stepslib doesn't branch on `wikimode` — the same `<subwiki>` tree
runs for both. Restore uses `wikimode` plus the `groupid` / `userid`
pair on each `<subwiki>` to decide which user/group each one belongs
to.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <wiki id>
    name, intro, introformat, timecreated, timemodified,
    firstpagetitle, wikimode, defaultformat, forceformat,
    editbegin, editend

    ── student-only subtree (gated on userinfo) ──
    <subwikis>
      <subwiki id>
        groupid, userid

        <pages>
          <page id>
            title, cachedcontent, timecreated, timemodified,
            timerendered, userid, pageviews, readonly
            <versions>
              <version id> content, contentformat, version, timecreated, userid
            <tags>
              <tag id> name, rawname

        <synonyms>
          <synonym id> pageid, pagesynonym

        <links>
          <link id> frompageid, topageid, tomissingpage
```

⚠️ **`<pages>`, `<synonyms>`, `<links>` are siblings under `<subwiki>`**
— not under `<wiki>` directly. The same physical page belongs to one
subwiki only; cross-subwiki linking goes through `<links>`.

## `<wiki>` element → source mapping

Source: `set_source_table('wiki', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `wiki.id` | activity id |
| `<name>` | `wiki.name` | CHAR(255) |
| `<intro>` | `wiki.intro` | TEXT — wiki description |
| `<introformat>` | `wiki.introformat` | |
| `<timecreated>`, `<timemodified>` | same | |
| `<firstpagetitle>` | `wiki.firstpagetitle` | CHAR(255) — title of the auto-created home page |
| `<wikimode>` | `wiki.wikimode` | enum: `collaborative`, `individual` |
| `<defaultformat>` | `wiki.defaultformat` | enum: `html`, `creole`, `nwiki` — initial markup format for new pages |
| `<forceformat>` | `wiki.forceformat` | bool — disallow per-page format override |
| `<editbegin>`, `<editend>` | same | unix ts; 0 = none — editable-window gates |

## `<subwiki>` element → source mapping

Source (only when `userinfo`):
`set_source_sql('SELECT * FROM {wiki_subwikis} WHERE wikiid = ?', [VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `wiki_subwikis.id` | |
| `<groupid>` | `wiki_subwikis.groupid` | 0 when not group-scoped |
| `<userid>` | `wiki_subwikis.userid` | 0 in `collaborative` mode; non-zero in `individual` mode |

## `<page>` element → source mapping

Source (only when `userinfo`):
`set_source_table('wiki_pages', ['subwikiid' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `wiki_pages.id` | |
| `<title>` | `wiki_pages.title` | CHAR(255) |
| `<cachedcontent>` | `wiki_pages.cachedcontent` | TEXT — rendered HTML of the current version (denormalized cache; the source-of-truth body is in the latest `<version>`) |
| `<timecreated>`, `<timemodified>` | same | |
| `<timerendered>` | `wiki_pages.timerendered` | when `cachedcontent` was last rebuilt |
| `<userid>` | `wiki_pages.userid` | author of the most recent revision |
| `<pageviews>` | `wiki_pages.pageviews` | int — view counter |
| `<readonly>` | `wiki_pages.readonly` | bool — page is locked from edits |

⚠️ **`cachedcontent` is a render cache, not the source.** On restore,
Moodle rebuilds it from the latest `<version>`. If you ever hand-edit a
`.mbz` to change page content, change the `<version>` body — clearing
`cachedcontent` works because the cache rebuilds, but writing the new
text only to `cachedcontent` will be silently overwritten.

## `<version>` element → source mapping

Source (only when `userinfo`):
`set_source_table('wiki_versions', ['pageid' => backup::VAR_PARENTID])`.

Versions are revision history — each page has N versions, one per save.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `wiki_versions.id` | |
| `<content>` | `wiki_versions.content` | TEXT — page body in the format named by `<contentformat>` |
| `<contentformat>` | `wiki_versions.contentformat` | enum: `html`, `creole`, `nwiki` |
| `<version>` | `wiki_versions.version` | int — monotonic version number (1 = first save) |
| `<timecreated>` | `wiki_versions.timecreated` | |
| `<userid>` | `wiki_versions.userid` | author of this revision |

## `<synonym>` element → source mapping

Source (only when `userinfo`):
`set_source_table('wiki_synonyms', ['subwikiid' => backup::VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `wiki_synonyms.id` |
| `<pageid>` | `wiki_synonyms.pageid` |
| `<pagesynonym>` | `wiki_synonyms.pagesynonym` |

Synonyms are alternate page titles ("[[FAQ]]" → page titled
"Frequently Asked Questions") and only matter for wiki-link resolution.

## `<link>` element → source mapping

Source (only when `userinfo`):
`set_source_table('wiki_links', ['subwikiid' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `wiki_links.id` | |
| `<frompageid>` | `wiki_links.frompageid` | source page |
| `<topageid>` | `wiki_links.topageid` | target page (0 if `tomissingpage` is set) |
| `<tomissingpage>` | `wiki_links.tomissingpage` | CHAR(255) — title of a not-yet-created page that's been linked to |

`wiki_links` is a denormalized graph maintained by the wiki render: it
exists for backlink lookup and "wanted pages" reports, **not** as the
source of truth for what's in the page body. Restore rebuilds this
from the `<version>` content.

## `<tag>` (per page tag) → source mapping

Source (only when `userinfo`):

```sql
SELECT t.id, t.name, t.rawname
  FROM {tag} t
  JOIN {tag_instance} ti ON ti.tagid = t.id
 WHERE ti.itemtype = 'wiki_pages'
   AND ti.component = 'mod_wiki'
   AND ti.itemid   = :pageid
```

Note `<tag>` is rooted directly under `<page>` (one tag list per page),
unlike `mod_data` where tags are flattened to a top-level
`<recordstags>` wrapper.

| XML element | Source DB column |
|---|---|
| attribute `id` | `tag.id` |
| `<name>` | `tag.name` |
| `<rawname>` | `tag.rawname` |

## Source aliases

**None.** Every XML element matches its DB column name.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_wiki` | `intro` | `null` | `<intro>` body images |
| `mod_wiki` | `attachments` | `id` (subwiki id) | per-subwiki file attachments |

⚠️ The annotation comment in the stepslib reads "This file area
hasn't itemid" for `attachments` — that's **wrong**, it's a copy-paste
from the line above. The `attachments` filearea is **keyed on
`wiki_subwikis.id`**, not null. The `annotate_files('mod_wiki',
'attachments', 'id')` call (third arg `'id'`) confirms this.

There's **no** annotated filearea for inline images inside page bodies
(`<version><content>`). Moodle stores those under the
`mod_wiki/attachments` area too, by convention, since the file-picker
in the wiki editor targets the subwiki context. (Easy to overlook — if
inline images come up empty after a restore, check that the source had
them in `attachments`.)

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<subwiki>` | `group` | `groupid` |
| `<subwiki>` | `user` | `userid` |
| `<page>` | `user` | `userid` |
| `<version>` | `user` | `userid` |

## Scope

| Element | We emit? |
|---|---|
| `<wiki>` (activity-level row) | ✅ yes — content |
| `<subwikis>` / `<subwiki>` | ❌ no — gated on `userinfo` upstream; in `individual` mode every row is per-user, in `collaborative` mode the single row holds the *students'* collaborative output |
| `<pages>` / `<page>` (with `cachedcontent`) | ❌ no — student-authored even in collaborative mode |
| `<versions>` / `<version>` | ❌ no — revision history is student data |
| `<synonyms>`, `<links>` | ❌ no — derived from page content |
| `<tags>` / `<tag>` | ❌ no — student-applied |

⚠️ **Collaborative wikis seeded by the teacher are still student
data.** Moodle's `userinfo` gate doesn't distinguish "teacher wrote the
first page" from "a student edited it later". If we ever want to ship a
pre-populated wiki, we'd have to emit `<subwiki userid=0 groupid=0>`
with our seeded `<page>` and `<version>` rows ourselves — not as part
of the `userinfo` toggle.

Canvas's "Pages" feature is closer to a flat collection of standalone
pages than a Moodle wiki — there is no built-in wiki-link, revision
diff, or subwiki notion in Canvas. The emitter does not target
`mod_wiki` today; Canvas Pages become `mod_page` or are linked from the
course summary.

## Activity task

`backup_wiki_activity_task` adds one step writing `wiki.xml`. No
subplugins. There is a `backup_wiki_settingslib.php` (require'd in the
task), but it contributes no per-activity settings beyond the inherited
ones.

`encode_content_links()` rewrites three URL forms:

| Sentinel | Source URL |
|---|---|
| `$@WIKIINDEX*<cmid>@$` | `/mod/wiki/index.php?id=<cmid>` |
| `$@WIKIVIEWBYID*<cmid>@$` | `/mod/wiki/view.php?id=<cmid>` |
| `$@WIKIPAGEBYID*<pageid>@$` | `/mod/wiki/view.php?pageid=<pageid>` |

The third form is page-id-keyed (rather than cmid-keyed), so on
restore Moodle has to remap `pageid` from the old→new id mapping in
`backup_ids_temp` — that's why the inforef carries `wiki_pages` ids.

We don't run the encoder on the export side.
