# `mod_bigbluebuttonbn` — `bigbluebuttonbn.xml`

**Source:** `mod/bigbluebuttonbn/backup/moodle2/backup_bigbluebuttonbn_stepslib.php` →
`backup_bigbluebuttonbn_activity_structure_step::define_structure()` (93 lines).

**Output file:** `bigbluebuttonbn.xml`.

`mod_bigbluebuttonbn` (BBB) is the BigBlueButton conference integration.
The activity row stores the meeting configuration (passwords, recording
flags, completion rules); the actual meeting state — who joined, what
got recorded — lives on the BBB server, with stub references in
`bigbluebuttonbn_logs` (events) and `bigbluebuttonbn_recordings`
(recording metadata). Both are user-correlated data; we'd suppress
them.

BBB exposes a **`bbbext` subplugin family** (extensions for the BBB
integration); the stepslib attaches it at the workshop root.

## Tree

```
<activity ...>                               ← envelope (see conventions.md)
  <bigbluebuttonbn id>
    type, course, name, intro, introformat,
    meetingid, moderatorpass, viewerpass,
    wait, record, recordallfromstart, recordhidebutton,
    welcome, voicebridge, openingtime, closingtime,
    timecreated, timemodified,
    presentation, participants, userlimit,
    recordings_html, recordings_deleted, recordings_imported, recordings_preview,
    clienttype, muteonstart,
    completionattendance,
    completionengagementchats, completionengagementtalks,
    completionengagementraisehand, completionengagementpollvotes,
    completionengagementemojis,
    guestallowed, mustapproveuser, showpresentation

    ── bbbext_* subplugin extensions ──
    <plugin_bbbext_*_bigbluebuttonbn>...          ← attached via add_subplugin_structure

    ── student data (gated on userinfo) ──
    <logs>
      <log id>
        courseid, bigbluebuttonbnid, userid, timecreated,
        meetingid, log, meta

    ── recording metadata (gated on userinfo) ──
    <recordings>
      <recording id>
        courseid, bigbluebuttonbnid, groupid, recordingid,
        headlesss, imported, status, importeddata, timecreated
                                                  ⚠️ `headlesss` (three s's) is upstream
```

## `<bigbluebuttonbn>` element → source mapping

Source: `set_source_table('bigbluebuttonbn', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `bigbluebuttonbn.id` | activity id |
| `<type>` | `bigbluebuttonbn.type` | enum: 0 room+recordings, 1 room only, 2 recordings only |
| `<course>` | `bigbluebuttonbn.course` | course id |
| `<name>` | `bigbluebuttonbn.name` | CHAR(255) |
| `<intro>` | `bigbluebuttonbn.intro` | TEXT |
| `<introformat>` | `bigbluebuttonbn.introformat` | |
| `<meetingid>` | `bigbluebuttonbn.meetingid` | external meeting id on BBB server |
| `<moderatorpass>` | `bigbluebuttonbn.moderatorpass` | moderator password (BBB-server credential) |
| `<viewerpass>` | `bigbluebuttonbn.viewerpass` | attendee password |
| `<wait>` | `bigbluebuttonbn.wait` | bool — wait for moderator to start |
| `<record>` | `bigbluebuttonbn.record` | bool — recording enabled |
| `<recordallfromstart>` | `bigbluebuttonbn.recordallfromstart` | bool |
| `<recordhidebutton>` | `bigbluebuttonbn.recordhidebutton` | bool — hide record toggle |
| `<welcome>` | `bigbluebuttonbn.welcome` | TEXT — welcome message |
| `<voicebridge>` | `bigbluebuttonbn.voicebridge` | int — dial-in PIN |
| `<openingtime>`, `<closingtime>` | same | unix ts; 0 = none |
| `<timecreated>`, `<timemodified>` | same | |
| `<presentation>` | `bigbluebuttonbn.presentation` | filename of default presentation (blob in `presentation` filearea) |
| `<participants>` | `bigbluebuttonbn.participants` | TEXT — JSON role-list of who can join + as what role |
| `<userlimit>` | `bigbluebuttonbn.userlimit` | int — max participants (0 = no limit) |
| `<recordings_html>` | `bigbluebuttonbn.recordings_html` | bool — show recordings as HTML |
| `<recordings_deleted>` | `bigbluebuttonbn.recordings_deleted` | bool — show deleted recordings |
| `<recordings_imported>` | `bigbluebuttonbn.recordings_imported` | bool |
| `<recordings_preview>` | `bigbluebuttonbn.recordings_preview` | bool |
| `<clienttype>` | `bigbluebuttonbn.clienttype` | enum: 0 html5 (only option in modern BBB) |
| `<muteonstart>` | `bigbluebuttonbn.muteonstart` | bool |
| `<completionattendance>` | `bigbluebuttonbn.completionattendance` | int — minimum attendance minutes for completion |
| `<completionengagementchats>` | `bigbluebuttonbn.completionengagementchats` | int — required chat messages |
| `<completionengagementtalks>` | `bigbluebuttonbn.completionengagementtalks` | int — required talk events |
| `<completionengagementraisehand>` | `bigbluebuttonbn.completionengagementraisehand` | int — required raise-hand events |
| `<completionengagementpollvotes>` | `bigbluebuttonbn.completionengagementpollvotes` | int — required poll votes |
| `<completionengagementemojis>` | `bigbluebuttonbn.completionengagementemojis` | int — required emoji reactions |
| `<guestallowed>` | `bigbluebuttonbn.guestallowed` | bool |
| `<mustapproveuser>` | `bigbluebuttonbn.mustapproveuser` | bool |
| `<showpresentation>` | `bigbluebuttonbn.showpresentation` | bool |

Note: the BBB `presentation` field in the DB is just a filename string;
the actual blob lives in the `presentation` filearea — except the
stepslib **does not call `annotate_files('mod_bigbluebuttonbn',
'presentation', ...)`**. Only `intro` is annotated (see below). If a
presentation blob exists, it won't be carried by the backup — it has to
be re-uploaded on restore. (Verify against `mod_bigbluebuttonbn` source
before relying on this; the omission may be intentional, since the
presentation may be hosted on the BBB server rather than in Moodle's
filestore.)

## `<log>` element → source mapping (student data)

Source (only when `userinfo`):
`set_source_table('bigbluebuttonbn_logs', ['bigbluebuttonbnid' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `bigbluebuttonbn_logs.id` | |
| `<courseid>` | `bigbluebuttonbn_logs.courseid` | |
| `<bigbluebuttonbnid>` | `bigbluebuttonbn_logs.bigbluebuttonbnid` | |
| `<userid>` | `bigbluebuttonbn_logs.userid` | |
| `<timecreated>` | `bigbluebuttonbn_logs.timecreated` | |
| `<meetingid>` | `bigbluebuttonbn_logs.meetingid` | external BBB meeting id |
| `<log>` | `bigbluebuttonbn_logs.log` | enum: `Create`, `Join`, `Logout`, `Add`, `Update`, `Delete`, `Import`, `Played`, … |
| `<meta>` | `bigbluebuttonbn_logs.meta` | JSON blob with event-specific metadata |

## `<recording>` element → source mapping (student data)

Source (only when `userinfo`):
`set_source_table('bigbluebuttonbn_recordings', ['bigbluebuttonbnid' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `bigbluebuttonbn_recordings.id` | |
| `<courseid>` | `bigbluebuttonbn_recordings.courseid` | |
| `<bigbluebuttonbnid>` | `bigbluebuttonbn_recordings.bigbluebuttonbnid` | |
| `<groupid>` | `bigbluebuttonbn_recordings.groupid` | |
| `<recordingid>` | `bigbluebuttonbn_recordings.recordingid` | external BBB recording id |
| **`<headlesss>`** ⚠️ | **`bigbluebuttonbn_recordings.headless`** | **upstream typo** — the XML element has **three** `s`'s (`headlesss`), the DB column has one (`headless`). This is a bug-for-bug carry in restore. Don't fix. |
| `<imported>` | `bigbluebuttonbn_recordings.imported` | bool — imported from another course |
| `<status>` | `bigbluebuttonbn_recordings.status` | enum: 0 awaiting, 1 dismissed, 2 deleted, 3 processed |
| `<importeddata>` | `bigbluebuttonbn_recordings.importeddata` | JSON of imported recording's metadata snapshot |
| `<timecreated>` | `bigbluebuttonbn_recordings.timecreated` | |

The `<recording>` row is just a **reference** to a recording on the BBB
server (or in another Moodle's recording set, if imported). The actual
recording media is on the external BBB server, never in Moodle's
filestore.

⚠️ The `<headlesss>` typo is real. The stepslib declares the element as
`headlesss` (three esses); Moodle's restore code reads
`headlesss` back. Looking at install.xml will not flag this because the
DB column is `headless`. There is **no `set_source_alias()` here** — the
mismatch is just an undetected upstream typo that has stuck around.
*Note:* this was the situation at v4.5.11; check the current Moodle
source if working with a newer release.

## Source aliases

None declared via `set_source_alias()`. The `<headlesss>` ↔ `headless`
mismatch documented above is a **typo**, not an alias.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_bigbluebuttonbn` | `intro` | `null` | `<intro>` body images |

Only `intro`. The `presentation` filearea is **not annotated** in this
stepslib — see the note under `<bigbluebuttonbn>` above.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<log>` | `user` | `userid` |

(No annotation on `<recording>` — `groupid` would normally be annotated
as `group`, but it isn't here. Verify if you ever populate
`<recordings>`.)

## Subplugin hooks

```php
$this->add_subplugin_structure('bbbext', $bigbluebuttonbn, true);
```

One subplugin attach point at the workshop root for the `bbbext_*`
subplugin family. Bundled `bbbext` plugins include `simple` (a no-op
example). Most installations don't have any active `bbbext` plugins, so
the wrapper is typically empty.

## Scope

| Element | We emit? |
|---|---|
| `<bigbluebuttonbn>` (activity-level row) | n/a — not in our emitter (Canvas has no BBB equivalent) |
| `<logs>` / `<log>` | student data — suppress |
| `<recordings>` / `<recording>` | student data — suppress (also external references) |
| `<plugin_bbbext_*_bigbluebuttonbn>` | n/a — no `bbbext` plugins active in default install |

## Activity task

`backup_bigbluebuttonbn_activity_task::define_my_steps()` adds one step:

1. `backup_bigbluebuttonbn_activity_structure_step` → `bigbluebuttonbn.xml`.

`encode_content_links()` rewrites two URL forms:

| Sentinel | Source URL pattern |
|---|---|
| `$@BIGBLUEBUTTONBNINDEX*<courseid>@$` | `/mod/bigbluebuttonbn/index.php?id=<courseid>` |
| `$@BIGBLUEBUTTONBNVIEWBYID*<cmid>@$` | `/mod/bigbluebuttonbn/view.php?id=<cmid>` |
