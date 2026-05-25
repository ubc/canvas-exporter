# `mod_glossary` — `glossary.xml`

**Source:** `mod/glossary/backup/moodle2/backup_glossary_stepslib.php` →
`backup_glossary_activity_structure_step::define_structure()` (149 lines).

**Output file:** `glossary.xml`.

A list of concept/definition entries authored by students or staff.
Supports categories, aliases, ratings, and comments. Most of the
content (entries, aliases, ratings, entry tags) is gated on `$userinfo`
because in normal Moodle usage entries are authored by enrolled users.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <glossary id>
    name, intro, introformat, allowduplicatedentries, displayformat,
    mainglossary, showspecial, showalphabet, showall,
    allowcomments, allowprintview, usedynalink, defaultapproval,
    globalglossary, entbypage, editalways, rsstype,
    rssarticles, assessed, assesstimestart, assesstimefinish,
    scale, timecreated, timemodified, completionentries

    ── entries (student data — gated on userinfo) ──
    <entries>
      <entry id>
        userid, concept, definition, definitionformat,
        definitiontrust, attachment, timecreated, timemodified,
        teacherentry, sourceglossaryid, usedynalink, casesensitive,
        fullmatch, approved
        <aliases>
          <alias id> alias_text                ⚠️ alias of `alias`
        <ratings>
          <rating id> component, ratingarea, scaleid,
                      value,                    ⚠️ alias of `rating`
                      userid, timecreated, timemodified

    ── entry tags (gated on userinfo + site tagging enabled) ──
    <entriestags>
      <tag id> itemid, rawname

    ── categories (course content — always emitted) ──
    <categories>
      <category id> name, usedynalink
        <category_entries>
          <category_entry id> entryid          ← link table, only meaningful with entries
```

## `<glossary>` element → source mapping

Source: `set_source_table('glossary', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `glossary.id` | activity id |
| `<name>` | `glossary.name` | CHAR(255) |
| `<intro>` | `glossary.intro` | TEXT |
| `<introformat>` | `glossary.introformat` | |
| `<allowduplicatedentries>` | same | bool |
| `<displayformat>` | `glossary.displayformat` | CHAR(50) — `dictionary`, `continuous`, `encyclopedia`, `entrylist`, `faq`, `fullwithauthor`, `fullwithoutauthor` |
| `<mainglossary>` | same | bool — 1 if global/main glossary for the course |
| `<showspecial>`, `<showalphabet>`, `<showall>` | same | bool — browse-mode toggles |
| `<allowcomments>`, `<allowprintview>`, `<usedynalink>` | same | bool |
| `<defaultapproval>` | same | bool — auto-approve new entries |
| `<globalglossary>` | same | bool — site-wide glossary (admin only) |
| `<entbypage>` | `glossary.entbypage` | int — entries per page |
| `<editalways>` | same | bool |
| `<rsstype>`, `<rssarticles>` | same | int — RSS feed config |
| `<assessed>` | same | int — 0 no rating, 1 sum, 2 avg, 3 max, 4 min, 5 count |
| `<assesstimestart>`, `<assesstimefinish>` | same | unix ts — rating window |
| `<scale>` | `glossary.scale` | int — positive = max grade, negative = `scale.id` (negated) |
| `<timecreated>`, `<timemodified>` | same | unix ts |
| `<completionentries>` | same | int — required entries for activity completion |

## `<category>` element → source mapping

Source (always emitted, not gated): `set_source_table('glossary_categories', ['glossaryid' => backup::VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `glossary_categories.id` |
| `<name>` | `glossary_categories.name` |
| `<usedynalink>` | `glossary_categories.usedynalink` |

## `<entry>` → source mapping

Source (only when `$userinfo`): `set_source_table('glossary_entries', ['glossaryid' => backup::VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `glossary_entries.id` |
| `<userid>` | `glossary_entries.userid` |
| `<concept>` | `glossary_entries.concept` |
| `<definition>` | `glossary_entries.definition` |
| `<definitionformat>` | `glossary_entries.definitionformat` |
| `<definitiontrust>` | `glossary_entries.definitiontrust` |
| `<attachment>` | `glossary_entries.attachment` (legacy 1.9 attachment flag) |
| `<timecreated>`, `<timemodified>` | same |
| `<teacherentry>` | `glossary_entries.teacherentry` |
| `<sourceglossaryid>` | `glossary_entries.sourceglossaryid` (when imported from another glossary) |
| `<usedynalink>`, `<casesensitive>`, `<fullmatch>` | same | per-entry auto-link toggles |
| `<approved>` | `glossary_entries.approved` |

## `<alias>` → source mapping

Source (only when `$userinfo`): `set_source_table('glossary_alias', ['entryid' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `glossary_alias.id` | |
| **`<alias_text>`** ⚠️ | **`glossary_alias.alias`** | **alias** — DB column is `alias`; XML is `<alias_text>` |

## `<rating>` → source mapping

Source (only when `$userinfo`):
```php
set_source_table('rating', [
    'contextid'  => backup::VAR_CONTEXTID,
    'itemid'     => backup::VAR_PARENTID,
    'component'  => 'mod_glossary',
    'ratingarea' => 'entry',
]);
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `rating.id` | |
| `<component>` | `rating.component` | (always `mod_glossary`) |
| `<ratingarea>` | `rating.ratingarea` | (always `entry`) |
| `<scaleid>` | `rating.scaleid` | |
| **`<value>`** ⚠️ | **`rating.rating`** | **alias** — DB column is `rating`; XML is `<value>`. Same alias mod_forum uses. |
| `<userid>` | `rating.userid` | rater |
| `<timecreated>`, `<timemodified>` | same | |

## `<category_entry>` → source mapping

Source (only when `$userinfo`): `set_source_table('glossary_entries_categories', ['categoryid' => backup::VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `glossary_entries_categories.id` |
| `<entryid>` | `glossary_entries_categories.entryid` |

Note: although `<categories>` is emitted when `$userinfo` is false (the
parent `category` is course content), each `<category_entry>` references
an `entryid` that wouldn't exist without entries. In practice categories
restore as empty buckets when userinfo is off.

## `<tag>` (entriestags) → source mapping

Source (only when `$userinfo` AND `core_tag_tag::is_enabled('mod_glossary', 'glossary_entries')`):

```sql
SELECT t.id, ti.itemid, t.rawname
  FROM {tag} t JOIN {tag_instance} ti ON ti.tagid = t.id
 WHERE ti.itemtype = 'glossary_entries'
   AND ti.component = 'mod_glossary'
   AND ti.contextid = :contextid
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `tag.id` |
| `<itemid>` | `tag_instance.itemid` (the `glossary_entries.id` that's tagged) |
| `<rawname>` | `tag.rawname` |

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<alias>` (under `<aliases>`) | `glossary_alias.alias` | `<alias_text>` |
| `<rating>` (under `<ratings>`) | `rating.rating` | `<value>` |

The first dodges a PHP/SQL keyword collision (`alias`), the second is
the same `rating → value` flip used everywhere `mod/rating` is consumed
(mod_forum, mod_glossary, mod_data). Use the right-hand column name in
the XML.

## File areas

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_glossary` | `intro` | `null` | `<intro>` body images |
| `mod_glossary` | `entry` | `glossary_entries.id` | `<definition>` body images |
| `mod_glossary` | `attachment` | `glossary_entries.id` | per-entry file attachments |

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<glossary>` | `scale` | `scale` (negative `scale.id` linkage) |
| `<entry>` | `user` | `userid` |
| `<rating>` | `scale` | `scaleid` |
| `<rating>` | `user` | `userid` |

## Scope

| Element | We emit? |
|---|---|
| `<glossary>` (activity-level row) | ✅ yes — content |
| `<categories>` / `<category>` | ✅ yes — content |
| `<entries>` / `<entry>` | ❌ no — student data (gated on `$userinfo`) |
| `<aliases>` / `<alias>` | ❌ no — only meaningful with entries |
| `<ratings>` / `<rating>` | ❌ no — student data |
| `<entriestags>` / `<tag>` | ❌ no — student data |
| `<category_entries>` / `<category_entry>` | ❌ no — only meaningful with entries |

In our exports, mod_glossary is rarely a Canvas import target — Canvas
has no native glossary equivalent. If we ever emit one, we emit only the
top-level `<glossary>` and `<categories>`; everything else is empty
wrappers.

## Activity task

`backup_glossary_activity_task::define_my_steps()` adds one step
(`backup_glossary_activity_structure_step` → `glossary.xml`).

`encode_content_links()` rewrites three URL forms:

- `/mod/glossary/index.php?id=` → `$@GLOSSARYINDEX*<id>@$`
- `/mod/glossary/view.php?id=` → `$@GLOSSARYVIEWBYID*<id>@$`
- `/mod/glossary/showentry.php?courseid=<cid>&eid=<eid>` → `$@GLOSSARYSHOWENTRY*<cid>*<eid>@$`
