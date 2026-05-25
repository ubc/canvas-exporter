# `mod_book` — `book.xml`

**Source:** `mod/book/backup/moodle2/backup_book_stepslib.php` →
`backup_book_activity_structure_step::define_structure()` (76 lines).

**Output file:** `book.xml`.

A multi-page resource — chapters and (one level of) sub-chapters. Each
chapter is its own HTML page; `mod_book` is essentially a Page with a
table of contents.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <book id>
    name, intro, introformat, numbering, navstyle,
    customtitles, timecreated, timemodified
    <chapters>
      <chapter id>
        pagenum, subchapter, title, content, contentformat,
        hidden, timemcreated, timemodified, importsrc
    <chaptertags>
      <tag id> itemid, rawname               ← global tag rows attached to chapters
```

## `<book>` element → source mapping

Source: `set_source_table('book', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `book.id` | activity id |
| `<name>` | `book.name` | CHAR(255) |
| `<intro>` | `book.intro` | TEXT — book description shown on the view page |
| `<introformat>` | `book.introformat` | |
| `<numbering>` | `book.numbering` | int — 0 none, 1 numbers, 2 bullets, 3 indented |
| `<navstyle>` | `book.navstyle` | int — TOC navigation style |
| `<customtitles>` | `book.customtitles` | bool — 1 if titles inside HTML aren't auto-prefixed |
| `<timecreated>`, `<timemodified>` | same | unix ts |

## `<chapter>` element → source mapping

Source: `set_source_table('book_chapters', ['bookid' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `book_chapters.id` | |
| `<pagenum>` | `book_chapters.pagenum` | int — sort order |
| `<subchapter>` | `book_chapters.subchapter` | bool — 1 if this is a child of the previous top-level chapter |
| `<title>` | `book_chapters.title` | CHAR(255) |
| `<content>` | `book_chapters.content` | TEXT — chapter HTML body |
| `<contentformat>` | `book_chapters.contentformat` | int — 0/1/2/4 |
| `<hidden>` | `book_chapters.hidden` | bool |
| `<timemcreated>` | `book_chapters.timecreated` | ⚠️ note the **typo**: XML element is `timemcreated`, DB column is `timecreated`. Not a `set_source_alias` — it's the literal element name in the stepslib. |
| `<timemodified>` | `book_chapters.timemodified` | |
| `<importsrc>` | `book_chapters.importsrc` | CHAR(255) — set when the chapter came from an import (e.g. HTML/Word) |

## `<tag>` (chaptertags) → source mapping

Source (only when `core_tag_tag::is_enabled('mod_book', 'book_chapters')`):

```sql
SELECT t.id, ti.itemid, t.rawname
  FROM {tag} t JOIN {tag_instance} ti ON ti.tagid = t.id
 WHERE ti.itemtype = 'book_chapters'
   AND ti.component = 'mod_book'
   AND ti.contextid = :contextid
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `tag.id` |
| `<itemid>` | `tag_instance.itemid` (the `book_chapters.id` that's tagged) |
| `<rawname>` | `tag.rawname` |

## Source aliases

None.

The `<timemcreated>` (under `<chapter>`) is **not** a `set_source_alias` —
it's a misspelling baked into the element list in the stepslib. The DB
column is `book_chapters.timecreated`; the XML tag is `<timemcreated>`.
The restore reader expects `<timemcreated>`. Use the misspelled element
name verbatim.

## File areas

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_book` | `intro` | `null` | `<intro>` body images |
| `mod_book` | `chapter` | `book_chapters.id` | `<content>` body images per chapter |

## ID annotations

None. (`tag` element values are not `annotate_ids` — tags get matched on
restore by `rawname` rather than id remap.)

## Scope

| Element | We emit? |
|---|---|
| `<book>` (activity-level row) | ✅ yes — content |
| `<chapters>` / `<chapter>` | ✅ yes — content |
| `<chaptertags>` / `<tag>` | ⚠️ optional — only if tagging is enabled site-wide. Safe to omit (empty wrapper). |

No `if ($userinfo)` branches — the book stepslib has no student-data
section to suppress (chapter content is course content, not per-user).

## Activity task

`backup_book_activity_task::define_my_steps()` adds one step
(`backup_book_activity_structure_step` → `book.xml`).

`encode_content_links()` rewrites five URL forms:

- `/mod/book/index.php?id=` → `$@BOOKINDEX*<id>@$`
- `/mod/book/view.php?id=<cmid>&chapterid=<chid>` → `$@BOOKVIEWBYIDCH*<cmid>*<chid>@$`
- `/mod/book/view.php?id=<cmid>` → `$@BOOKVIEWBYID*<cmid>@$`
- `/mod/book/view.php?b=<bookid>&chapterid=<chid>` → `$@BOOKVIEWBYBCH*<bookid>*<chid>@$`
- `/mod/book/view.php?b=<bookid>` → `$@BOOKVIEWBYB*<bookid>@$`

We don't run these encoders ourselves (HTML comes from Canvas), but a
Moodle-produced `.mbz` will contain these sentinels in body text.
