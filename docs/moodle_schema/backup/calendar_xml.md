# `calendar.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_calendarevents_structure_step::define_structure()` (lines ~1043–1097 at tag `v4.5.11`).

**Output file(s):** Two scopes write the *same* tree shape into `calendar.xml`:

| Step name | Scheduled in | Output path inside .mbz | Filter |
|---|---|---|---|
| `course_calendar` | `backup_course_task.class.php` line 119 | `course/calendar.xml` | `eventtype IN ('course', 'group')` for this course |
| `activity_calendar` | `backup_activity_task.class.php` line 192 | `activities/<mod>_<cmid>/calendar.xml` | events for this cmid, excluding `CALENDAR_EVENT_TYPE_ACTION` |

Both are gated on the root `calendarevents` setting being on (default `true`). The step uses `$this->name` to pick which SQL branch to run, so the same class produces two structurally identical files with different row sets. Each scope's parent task wraps the resulting file in its own directory.

Calendar events Moodle tracks: assignment due dates, quiz open/close, forum due dates, lesson availability, course-wide announcements/dates, group events, and user override events. Type "action" (CALENDAR_EVENT_TYPE_ACTION = `2`) is the per-user "this needs your attention" derived event used by the Dashboard timeline — never backed up.

## Tree

Identical at both scopes:

```
<events>                                  ← root
  <event id>
    name, description, format, courseid, groupid, userid,
    repeatid, modulename, instance, type, eventtype,
    timestart, timeduration, timesort,
    visible, uuid, sequence, timemodified,
    priority, location
```

## `<event>` element → source mapping

### Course-scope branch (`$this->name == 'course_calendar'`)

```sql
SELECT *
  FROM {event}
 WHERE courseid = :courseid
   AND (eventtype = 'course' OR eventtype = 'group')
```

Only `course` and `group` event types. Notably **not** `user` (per-user dashboard reminders), `site` (admin-set), `category`, or `open`/`close` (those are activity-scoped and emitted with the activity).

### Activity-scope branch (`$this->name == 'activity_calendar'`)

```sql
SELECT *
  FROM {event}
 WHERE instance = :instance
   AND type     <> :type            -- exclude CALENDAR_EVENT_TYPE_ACTION
   AND modulename = :modulename
   [AND courseid = :courseid]       -- only when userinfo = 0
```

The `courseid = :courseid` clause is **added only when `userinfo` is off**: user-override events have `courseid = 0`, so filtering by courseid drops them. With `userinfo = 1`, override events come through.

### Field map (both branches)

| XML element | Source DB column (`event` table) | Notes |
|---|---|---|
| attribute `id` | `event.id` | |
| `<name>` | `event.name` | display title |
| `<description>` | `event.description` | TEXT — may contain Pluginfile refs to `calendar/event_description/<event.id>/…` |
| `<format>` | `event.format` | format of description (0–4) |
| `<courseid>` | `event.courseid` | 0 for user-override and site events |
| `<groupid>` | `event.groupid` | for group events |
| `<userid>` | `event.userid` | non-zero ⇒ user override (student data) |
| `<repeatid>` | `event.repeatid` | links recurring events in a series |
| `<modulename>` | `event.modulename` | e.g. `assign`, `quiz` |
| `<instance>` | `event.instance` | the activity's instance id (NOT cmid) |
| `<type>` | `event.type` | `CALENDAR_EVENT_TYPE_STANDARD` (1) or `_ACTION` (2 — never backed up) |
| `<eventtype>` | `event.eventtype` | string: `course`, `group`, `user`, `site`, `category`, `open`, `close`, `due`, `gradingdue`, … |
| `<timestart>` | `event.timestart` | unix ts |
| `<timeduration>` | `event.timeduration` | seconds (0 = point in time) |
| `<timesort>` | `event.timesort` | unix ts — the timeline sort anchor (often = timestart) |
| `<visible>` | `event.visible` | bool |
| `<uuid>` | `event.uuid` | iCal UID — preserved verbatim for round-trip |
| `<sequence>` | `event.sequence` | iCal SEQUENCE — bumped on each edit |
| `<timemodified>` | `event.timemodified` | unix ts |
| `<priority>` | `event.priority` | override priority (null normally) |
| `<location>` | `event.location` | free-text location string |

## Source aliases

None.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `calendar` | `event_description` | `id` (event.id) | `<event><description>` body images |

Both scopes call `annotate_files('calendar', 'event_description', 'id')` — same component+area regardless of scope.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<event>` | `user` | `userid` |
| `<event>` | `group` | `groupid` |

## Scope

### Course-scope `course/calendar.xml`

We emit `<events/>` (empty). Canvas's course "events" (announcements, calendar entries) don't currently map to Moodle calendar events — Canvas announcements become forum posts in our pipeline, and per-course dates aren't translated.

### Activity-scope `activities/<mod>_<cmid>/calendar.xml`

We emit `<events/>` (empty). Moodle would *normally* auto-create open/close/due events from each activity's date fields when the activity is created on restore — so we lose nothing by not emitting them: the restore regenerates them from `quiz.timeopen`/`assign.duedate`/etc. in the activity's own XML.

### Student data to suppress in both scopes

When `userinfo = 1`, the activity-scope query lets through events with `userid != 0` and `courseid = 0` — **per-user overrides** (e.g., an instructor extended one student's quiz deadline). These are student data and must be suppressed for our exports. Our standard "no userinfo" stance handles this implicitly.
