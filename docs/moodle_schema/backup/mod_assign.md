# `mod_assign` — `assign.xml`

**Source:** `mod/assign/backup/moodle2/backup_assign_stepslib.php` →
`backup_assign_activity_structure_step::define_structure()` (217 lines).

**Output file:** `assign.xml`.

The most-customised activity in Moodle's stable set: it has two
sub-plugin trees (`assignsubmission_*` and `assignfeedback_*`) hooked at
the per-attempt level, plus separate group/user override rows. We emit
the `<assign>` activity row, plugin config defaults for the standard
submission/feedback plugins, and (optionally) overrides — never user
flags, submissions, or grades.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <assign id>
    name, intro, introformat, alwaysshowdescription,
    submissiondrafts, sendnotifications, sendlatenotifications,
    sendstudentnotifications, duedate, cutoffdate, gradingduedate,
    allowsubmissionsfromdate, grade, timemodified,
    completionsubmit, requiresubmissionstatement,
    teamsubmission, requireallteammemberssubmit, teamsubmissiongroupingid,
    blindmarking, hidegrader, revealidentities,
    attemptreopenmethod, maxattempts,
    markingworkflow, markingallocation, markinganonymous,
    preventsubmissionnotingroup,
    activity, activityformat,            ← NB: the long-form description (HTML)
    timelimit, submissionattachments

    <userflags>                          ← student data
      <userflag id> userid, assignment, mailed, locked,
                    extensionduedate, workflowstate, allocatedmarker

    <submissions>                        ← student data
      <submission id> userid, timecreated, timemodified, timestarted,
                      status, groupid, attemptnumber, latest
        ── assignsubmission_* subplugin subtrees ──

    <grades>                             ← student data
      <grade id> userid, timecreated, timemodified, grader, grade, attemptnumber
        ── assignfeedback_* subplugin subtrees ──

    <plugin_configs>                     ← per-plugin settings (we emit defaults)
      <plugin_config id> plugin, subtype, name, value

    <overrides>                          ← per-user / per-group due-date overrides
      <override id> groupid, userid, sortorder, allowsubmissionsfromdate,
                    duedate, cutoffdate, timelimit
```

## `<assign>` element → source mapping

Selected fields most likely to need attention; see source for the full list of ~30 columns.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `assign.id` | activity id |
| `<name>` | `assign.name` | CHAR(255) |
| `<intro>` | `assign.intro` | TEXT — short summary shown above the assignment |
| `<introformat>` | `assign.introformat` | |
| `<alwaysshowdescription>` | `assign.alwaysshowdescription` | bool — show intro before allowsubmissionsfromdate |
| `<duedate>`, `<cutoffdate>`, `<gradingduedate>`, `<allowsubmissionsfromdate>` | same | unix ts; 0 = none |
| `<grade>` | `assign.grade` | grade-scale spec — positive = max grade, negative = scale id, 0 = no grade |
| `<attemptreopenmethod>` | `assign.attemptreopenmethod` | enum: `none`, `manual`, `untilpass` |
| `<maxattempts>` | `assign.maxattempts` | int — `-1` = unlimited |
| `<teamsubmission>`, `<requireallteammemberssubmit>` | same | group submission flags |
| `<teamsubmissiongroupingid>` | `assign.teamsubmissiongroupingid` | annotated id (`grouping`) — see ID annotations below |
| `<blindmarking>`, `<hidegrader>`, `<revealidentities>` | same | anonymity controls |
| `<markingworkflow>`, `<markingallocation>`, `<markinganonymous>` | same | marking-flow toggles |
| `<requiresubmissionstatement>` | `assign.requiresubmissionstatement` | bool |
| `<activity>` | `assign.activity` | TEXT — the **long-form** assignment instructions (most Canvas content lands here) |
| `<activityformat>` | `assign.activityformat` | format enum (1 = HTML) |
| `<timelimit>` | `assign.timelimit` | seconds; 0 = none |
| `<submissionattachments>` | `assign.submissionattachments` | bool |
| `<timemodified>` | `assign.timemodified` | |

Source: `set_source_table('assign', ['id' => backup::VAR_ACTIVITYID])`.

## `<plugin_config>` element → source mapping

Source: `set_source_table('assign_plugin_config', ['assignment' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `assign_plugin_config.id` |
| `<plugin>` | `assign_plugin_config.plugin` (e.g. `file`, `onlinetext`, `comments`) |
| `<subtype>` | `assign_plugin_config.subtype` (`assignsubmission` or `assignfeedback`) |
| `<name>` | `assign_plugin_config.name` |
| `<value>` | `assign_plugin_config.value` (TEXT — typed by `<name>`) |

Per-row tuples enable/disable plugins and store their settings (e.g. `assignsubmission_file/maxfilesubmissions=20`). Our emitter writes the standard defaults (file + onlinetext enabled).

## `<override>` element → source mapping

Source: `set_source_table('assign_overrides', $params)` where `$params` filters on `assignid` and (if `userinfo`/`groups` is off) suppresses user/group rows.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `assign_overrides.id` | |
| `<groupid>` | `assign_overrides.groupid` | |
| `<userid>` | `assign_overrides.userid` | |
| `<sortorder>` | `assign_overrides.sortorder` | |
| `<allowsubmissionsfromdate>`, `<duedate>`, `<cutoffdate>` | same | |
| `<timelimit>` | `assign_overrides.timelimit` | |

We don't emit overrides today (no per-student state in the courses we
export; user overrides have no target user, group overrides have no
target group).

## `<userflag>`, `<submission>`, `<grade>` element → source mapping

All three are student data; sources are gated on the `userinfo` setting:

```php
$userflag->set_source_table('assign_user_flags', ['assignment' => VAR_PARENTID]);
$submission->set_source_table('assign_submission', $submissionparams);
$grade->set_source_table('assign_grades', ['assignment' => VAR_PARENTID]);
```

Subplugin subtrees attach via:

```php
$this->add_subplugin_structure('assignsubmission', $submission, true);
$this->add_subplugin_structure('assignfeedback', $grade, true);
```

We don't emit any of these.

## Source aliases

None.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_assign` | `intro` | `null` | `<intro>` body images |
| `mod_assign` | `introattachment` | `null` | files attached to the introduction |
| `mod_assign` | `activityattachment` | `null` | files attached to the long-form description |

Plus, for each enabled `assignsubmission_*` and `assignfeedback_*`
plugin, `annotate_plugin_config_files()` walks the plugin's
`get_config_file_areas()` and annotates them all (e.g.
`assignfeedback_comments/feedbackcomments_settings`).

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<assign>` | `grouping` | `teamsubmissiongroupingid` |
| `<userflag>` | `user` | `userid`, `allocatedmarker` |
| `<submission>` | `user` | `userid` |
| `<submission>` | `group` | `groupid` |
| `<grade>` | `user` | `userid`, `grader` |
| `<override>` | `user` | `userid` |
| `<override>` | `group` | `groupid` |

## Scope

| Element | We emit? |
|---|---|
| `<assign>` (activity-level row) | ✅ yes — content |
| `<plugin_configs>` / `<plugin_config>` | ✅ yes — defaults to enable file + onlinetext submission |
| `<userflags>`, `<submissions>` (with subplugin trees), `<grades>` (with subplugin trees) | ❌ no — student data |
| `<overrides>` | ❌ no — no per-student state in scope |

## Activity task

`backup_assign_activity_task::encode_content_links()` rewrites assign
index and view URLs. Not relevant to our exports.
