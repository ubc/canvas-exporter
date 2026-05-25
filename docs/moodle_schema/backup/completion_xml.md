# `completion.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_course_completion_structure_step::define_structure()` (lines ~2962–3039 at tag `v4.5.11`).

Scheduled by `backup/moodle2/backup_final_task.class.php` line 96:

```php
$this->add_step(new backup_course_completion_structure_step('course_completion', 'completion.xml'));
```

**Output file:** `completion.xml` at the **.mbz root** (alongside `moodle_backup.xml`, `groups.xml`, `scales.xml`, `outcomes.xml`).

Course-level completion configuration: the criteria for marking the *course* complete, the aggregation method that combines them, and (when `userscompletion` is on) per-user completion records.

⚠️ **Not to be confused with the per-activity `completion.xml`** written by `backup_userscompletion_structure_step` (lines ~1311–1358), scheduled in `backup_activity_task.class.php` line 179. That file lives at `activities/<mod>_<cmid>/completion.xml` and stores `course_modules_completion` rows (per-user, per-cm completion state). Course-level here; per-activity-user there.

## Conditional execution

The step runs only when both conditions hold (`execute_condition`, lines ~2964–2975):

1. `$this->get_courseid() != SITEID` — no completion on the front page.
2. `!$this->task->is_excluding_activities()` — at least one activity must be included; criteria reference activities by `moduleinstance` and would dangle if those activities aren't in the backup.

When the step is skipped, the file is **not written at all** — restore handles its absence gracefully. Sites with `enablecompletion = 0` will still emit the file if a course happens to have rows; the *file* presence is decided by the conditions above, not by the course's `enablecompletion` flag (which lives in `course.xml`).

## Tree

```
<course_completion>                      ← root
  <course_completion_criteria id>
    course, criteriatype, module, moduleinstance,
    courseinstanceshortname, enrolperiod,
    timeend, gradepass, role, roleshortname
    <course_completion_crit_completions>
      <course_completion_crit_compl id>     ← user data (only with userscompletion=1)
        criteriaid, userid, gradefinal, unenrolled, timecompleted
  <course_completions>                      ← user data (only with userscompletion=1)
    <course_completion id>
      userid, course, timeenrolled, timestarted, timecompleted, reaggregate
  <course_completion_aggr_methd id>
    course, criteriatype, method, value
```

## `<course_completion_criteria>` element → source mapping

Source SQL — joins `course_completion_criteria` with `course` (for the referenced courseinstance's shortname) and `role` (for the role's shortname), so the restore can re-resolve by name if the IDs no longer match on the target site.

```sql
SELECT ccc.*, c.shortname AS courseinstanceshortname, r.shortname AS roleshortname
  FROM {course_completion_criteria} ccc
  LEFT JOIN {course} c ON c.id = ccc.courseinstance
  LEFT JOIN {role}   r ON r.id = ccc.role
 WHERE ccc.course = ?
```

| XML element | Source DB column / SQL | Notes |
|---|---|---|
| attribute `id` | `course_completion_criteria.id` | |
| `<course>` | `course_completion_criteria.course` | the parent course id |
| `<criteriatype>` | `course_completion_criteria.criteriatype` | int enum: `COMPLETION_CRITERIA_TYPE_SELF` (1), `_DATE` (2), `_UNENROL` (3), `_ACTIVITY` (4), `_DURATION` (5), `_GRADE` (6), `_ROLE` (7), `_COURSE` (8) |
| `<module>` | `course_completion_criteria.module` | modname (e.g. `quiz`, `assign`) — only set for `_ACTIVITY` |
| `<moduleinstance>` | `course_completion_criteria.moduleinstance` | the cmid the criterion references — only set for `_ACTIVITY`. Restore must remap this to the new cmid |
| `<courseinstanceshortname>` | joined `course.shortname` | for `_COURSE` criteria: the referenced course's shortname (allows restore to relink by shortname if the id doesn't match) |
| `<enrolperiod>` | `course_completion_criteria.enrolperiod` | seconds; for `_DURATION` |
| `<timeend>` | `course_completion_criteria.timeend` | unix ts; for `_DATE` |
| `<gradepass>` | `course_completion_criteria.gradepass` | for `_GRADE` |
| `<role>` | `course_completion_criteria.role` | role id; for `_ROLE` |
| `<roleshortname>` | joined `role.shortname` | name-based fallback for `_ROLE` re-resolution |

## `<course_completion_aggr_methd>` element → source mapping

Source: `set_source_table('course_completion_aggr_methd', ['course' => VAR_COURSEID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `course_completion_aggr_methd.id` | |
| `<course>` | `course_completion_aggr_methd.course` | |
| `<criteriatype>` | `course_completion_aggr_methd.criteriatype` | `0` = overall (across criteria types); other values = per-criteria-type aggregation |
| `<method>` | `course_completion_aggr_methd.method` | `1` = all, `2` = any |
| `<value>` | `course_completion_aggr_methd.value` | optional numeric param (rarely used) |

Note the run-together name `aggr_methd` (no second `o` in *method*) — this matches the DB table name exactly. Don't "fix" it on emit.

## `<course_completion_crit_compl>` element → source mapping (user data)

Source (only when `userscompletion = 1`): `set_source_table('course_completion_crit_compl', ['criteriaid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `course_completion_crit_compl.id` |
| `<criteriaid>` | `course_completion_crit_compl.criteriaid` |
| `<userid>` | `course_completion_crit_compl.userid` |
| `<gradefinal>` | `course_completion_crit_compl.gradefinal` |
| `<unenrolled>` | `course_completion_crit_compl.unenrolled` |
| `<timecompleted>` | `course_completion_crit_compl.timecompleted` |

## `<course_completion>` element → source mapping (user data)

Source (only when `userscompletion = 1`): `set_source_table('course_completions', ['course' => VAR_COURSEID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `course_completions.id` |
| `<userid>` | `course_completions.userid` |
| `<course>` | `course_completions.course` |
| `<timeenrolled>` | `course_completions.timeenrolled` |
| `<timestarted>` | `course_completions.timestarted` |
| `<timecompleted>` | `course_completions.timecompleted` |
| `<reaggregate>` | `course_completions.reaggregate` |

## Source aliases

None.

## File annotations

None — this step does not call `annotate_files`.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<course_completion_criteria>` | `role` | `role` |
| `<course_completion_crit_compl>` | `user` | `userid` |
| `<course_completion>` (the user-completion one) | `user` | `userid` |

## Scope

We don't emit `completion.xml`. Our exports target pre-enrolment courses with no users, and we don't currently translate Canvas's "module completion requirements" / "course requirements" features into Moodle completion criteria. The step's `execute_condition` would skip the file anyway if we restored without activities, but the cleaner option is to omit it.

If we later add support, the **two user-data subtrees** (`course_completion_crit_completions` / `course_completion_crit_compl` + `course_completions`) must stay empty regardless — those are per-user state.

The per-activity `completion.xml` (different step, different scope) is what carries `course_modules_completion` rows; we emit an **empty `<completions/>`** there as part of the standard activity envelope. See `module_xml.md` for the cm-level completion flags themselves (`completion`, `completionview`, `completiongradeitemnumber`, `completionpassgrade`, `completionexpected`), which live in `module.xml`, not here.
