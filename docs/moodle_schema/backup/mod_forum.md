# `mod_forum` — `forum.xml`

**Source:** `mod/forum/backup/moodle2/backup_forum_stepslib.php` →
`backup_forum_activity_structure_step::define_structure()` (223 lines).

**Output file:** `forum.xml`.

The forum activity. Today our emitter writes only the `<forum>` element
itself (description placed in `<intro>`); the discussion / post / rating
subtrees below are documented for reference and would only become
relevant if scope grows to per-thread emission.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <forum id>
    type, name, intro, introformat, duedate, cutoffdate,
    assessed, assesstimestart, assesstimefinish, scale,
    maxbytes, maxattachments, forcesubscribe, trackingtype,
    rsstype, rssarticles, timemodified, warnafter,
    blockafter, blockperiod, completiondiscussions, completionreplies,
    completionposts, displaywordcount, lockdiscussionafter, grade_forum

    ── content / discussions tree ──
    <discussions>
      <discussion id>
        name, firstpost, userid, groupid,
        assessed, timemodified, usermodified, timestart,
        timeend, pinned, timelocked
        <posts>
          <post id>
            parent, userid, created, modified,
            mailed, subject, message, messageformat,
            messagetrust, attachment, totalscore, mailnow, privatereplyto
            <ratings>
              <rating id>
                component, ratingarea, scaleid, value, userid, timecreated, timemodified
                                                  ↑ filled from DB column `rating` (see aliases)
        <discussion_subs>
          <discussion_sub id> userid, preference

    ── student-only subtrees (gated on userinfo) ──
    <subscriptions>  <subscription id>  userid
    <digests>        <digest id>        userid, maildigest
    <readposts>      <read id>          userid, discussionid, postid, firstread, lastread
    <trackedprefs>   <track id>         userid
    <grades>         <grade id>         forum, itemnumber, userid, grade, timecreated, timemodified

    ── tagging ──
    <poststags>      <tag id>           itemid, rawname
```

## `<forum>` element → source mapping

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `forum.id` | activity id |
| `<type>` | `forum.type` | enum: `general`, `single`, `eachuser`, `qanda`, `news`, `blog` |
| `<name>` | `forum.name` | CHAR(255) |
| `<intro>` | `forum.intro` | TEXT — description / first message for `single` type |
| `<introformat>` | `forum.introformat` | |
| `<duedate>`, `<cutoffdate>` | same column names | unix ts; 0 = none |
| `<assessed>`, `<assesstimestart>`, `<assesstimefinish>` | same | rating gating |
| `<scale>` | `forum.scale` | scale id (positive = grade scale, negative = id of `scale` row) |
| `<maxbytes>`, `<maxattachments>` | same | attachment limits |
| `<forcesubscribe>` | `forum.forcesubscribe` | enum 0/1/2/3 |
| `<trackingtype>` | `forum.trackingtype` | 0/1/2 |
| `<rsstype>`, `<rssarticles>` | same | RSS feed config |
| `<timemodified>` | `forum.timemodified` | |
| `<warnafter>`, `<blockafter>`, `<blockperiod>` | same | post-rate limits |
| `<completiondiscussions>`, `<completionreplies>`, `<completionposts>` | same | activity-completion thresholds |
| `<displaywordcount>` | `forum.displaywordcount` | bool |
| `<lockdiscussionafter>` | `forum.lockdiscussionafter` | seconds-since-last-post threshold |
| `<grade_forum>` | `forum.grade_forum` | whole-forum grade item value (0 if disabled) |

Source: `set_source_table('forum', ['id' => backup::VAR_ACTIVITYID])`.

## `<discussion>` element → source mapping

Source: `set_source_sql('SELECT * FROM {forum_discussions} WHERE forum = ?', [VAR_PARENTID])` (only when `userinfo` is set).

| XML element | Source DB column |
|---|---|
| attribute `id` | `forum_discussions.id` |
| `<name>` | `forum_discussions.name` |
| `<firstpost>` | `forum_discussions.firstpost` |
| `<userid>` | `forum_discussions.userid` |
| `<groupid>` | `forum_discussions.groupid` (or -1 for "all groups") |
| `<assessed>` | `forum_discussions.assessed` |
| `<timemodified>`, `<usermodified>`, `<timestart>`, `<timeend>` | same | |
| `<pinned>` | `forum_discussions.pinned` |
| `<timelocked>` | `forum_discussions.timelocked` |

## `<post>` element → source mapping

Source: `set_source_table('forum_posts', ['discussion' => VAR_PARENTID], 'id ASC')` (only when `userinfo` is set; `id ASC` is required so parent posts appear before children on restore).

| XML element | Source DB column |
|---|---|
| attribute `id` | `forum_posts.id` |
| `<parent>` | `forum_posts.parent` |
| `<userid>` | `forum_posts.userid` |
| `<created>`, `<modified>` | same | |
| `<mailed>` | `forum_posts.mailed` |
| `<subject>` | `forum_posts.subject` (CHAR 255) |
| `<message>` | `forum_posts.message` (TEXT) |
| `<messageformat>` | `forum_posts.messageformat` |
| `<messagetrust>` | `forum_posts.messagetrust` |
| `<attachment>` | `forum_posts.attachment` (CHAR 100) |
| `<totalscore>` | `forum_posts.totalscore` |
| `<mailnow>` | `forum_posts.mailnow` |
| `<privatereplyto>` | `forum_posts.privatereplyto` |

## `<rating>` element → source mapping

Source SQL (`set_source_table('rating', ...)` with multiple constants):

```php
$rating->set_source_table('rating', [
    'contextid'  => backup::VAR_CONTEXTID,
    'component'  => is_sqlparam('mod_forum'),
    'ratingarea' => is_sqlparam('post'),
    'itemid'     => backup::VAR_PARENTID,    // post id
]);
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `rating.id` | |
| `<component>` | `rating.component` | always `'mod_forum'` here |
| `<ratingarea>` | `rating.ratingarea` | always `'post'` here |
| `<scaleid>` | `rating.scaleid` | |
| `<value>` | **`rating.rating`** ⚠️ | **alias** — the DB column is `rating`, the XML element is `<value>` |
| `<userid>` | `rating.userid` | |
| `<timecreated>`, `<timemodified>` | same | |

⚠️ The alias `set_source_alias('rating', 'value')` flips column name `rating` to XML element `<value>`.

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<rating>` | `rating.rating` | `<value>` |

## File annotations

| Component | Area | itemid field | Used by |
|---|---|---|---|
| `mod_forum` | `intro` | `null` | `<intro>` body images |
| `mod_forum` | `post` | `id` (post id) | `<post><message>` body images |
| `mod_forum` | `attachment` | `id` (post id) | `<post><attachment>` files |

Our emitter only annotates `intro`; `post` and `attachment` are inert
because we don't emit posts.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<forum>` | `scale` | `scale` |
| `<discussion>` | `group` | `groupid` |
| `<post>`, `<discussionsub>`, `<rating>`, `<subscription>`, `<digest>`, `<read>`, `<track>`, `<grade>` | `user` | `userid` (and `grader` for posts via rating) |
| `<rating>` | `scale` | `scaleid` |
| `<grade>` | `forum` | `forum` |

## Scope

| Element | We emit? |
|---|---|
| `<forum>` (the activity-level row) | ✅ yes — content |
| `<discussions>` / `<discussion>` / `<posts>` / `<post>` | ❌ no — we put discussion content into `<intro>` and stop. Today's emitter never emits per-thread structure. |
| `<ratings>` / `<rating>` | ❌ no — student data |
| `<discussion_subs>` / `<subscriptions>` / `<digests>` / `<readposts>` / `<trackedprefs>` | ❌ no — student data, gated on `userinfo` upstream too |
| `<grades>` / `<grade>` | ❌ no — student data |
| `<poststags>` | ❌ no |

If scope ever grows to per-discussion emission, the columns to watch for
overflow are documented in `../README.md` ("Columns we **do not yet** write").

## Activity task

`backup_forum_activity_task::encode_content_links()` rewrites multiple
URL families: forum index, forum view by id (`f`), discussion view, and
"discussion view inside a parent" forms. Not relevant to our exports.
