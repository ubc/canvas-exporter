# `competencies.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
- `class backup_course_competencies_structure_step::define_structure()` (lines ~1896–1958 at tag `v4.5.11`)
- `class backup_activity_competencies_structure_step::define_structure()` (lines ~1963–2000)

**Output file(s):** Two distinct step classes (different trees) both write `competencies.xml`:

| Step class | Scheduled in | Output path inside .mbz | Setting that enables it |
|---|---|---|---|
| `backup_course_competencies_structure_step` | `backup_course_task.class.php` line 133 | `course/competencies.xml` | root `competencies` setting (which is itself gated on `core_competency\api::is_enabled()` site-wide) |
| `backup_activity_competencies_structure_step` | `backup_activity_task.class.php` line 208 | `activities/<mod>_<cmid>/competencies.xml` | same `competencies` setting |

⚠️ **Filename is `competencies.xml` (plural), not `competency.xml`.** The PHP `add_step` calls confirm this.

`core_competency` (4.x competency framework) lets a course link to existing site-wide *competencies* in a *framework*, and lets each course module link to a subset of the course's competencies. The actual framework definitions live at site level and are **never embedded in a course backup** — only references to them are.

Both step classes have an `execute_condition()` that returns `false` if `$this->get_setting_value('competencies')` is off, so a "competencies disabled" backup skips the file entirely.

## Course-scope tree (`backup_course_competencies_structure_step`)

```
<course_competencies>                     ← root
  <settings id>                           ← course_competency_settings row
    pushratingstouserplans
  <competencies>
    <competency>                          ← no id key — see below
      id, idnumber, ruleoutcome,
      sortorder, frameworkid, frameworkidnumber
  <user_competencies>                     ← user data (only with users=1)
    <user_competency>                     ← no id key
      userid, competencyid, proficiency, grade
```

Note `<user_competencies>` is **always present in the tree shape**, but its `<user_competency>` child is added only when `users = 1`. With `users = 0`, the wrapper exists with no contents.

## `<settings>` element → source mapping

Source SQL:

```sql
SELECT s.pushratingstouserplans
  FROM {course_competency_settings} s
 WHERE s.courseid = :courseid
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `course_competency_settings.id` | declared as `'id'` key |
| `<pushratingstouserplans>` | `course_competency_settings.pushratingstouserplans` | bool — when grading a course competency, propagate the rating to the user's learning plans |

## Course-scope `<competency>` element → source mapping

Source SQL — joins `course_competency` (link table) to `competency` and `competency_framework` so the restore can resolve by `idnumber` (which is stable across sites) rather than the in-DB ids:

```sql
SELECT c.id, c.idnumber,
       cc.ruleoutcome, cc.sortorder,
       f.id        AS frameworkid,
       f.idnumber  AS frameworkidnumber
  FROM {competency_coursecompetency} cc
  JOIN {competency} c                  ON c.id = cc.competencyid
  JOIN {competency_framework} f        ON f.id = c.competencyframeworkid
 WHERE cc.courseid = :courseid
 ORDER BY cc.sortorder
```

| XML element | Source | Notes |
|---|---|---|
| `<id>` | `competency.id` | the site-level competency id (treated as a child element, NOT an attribute — `define_structure` passes `null` as the keys array) |
| `<idnumber>` | `competency.idnumber` | the **stable identifier** used to re-link on restore |
| `<ruleoutcome>` | `competency_coursecompetency.ruleoutcome` | int enum: `0` none, `1` evidence, `2` complete, `3` recommend — what happens to the competency when the course is completed |
| `<sortorder>` | `competency_coursecompetency.sortorder` | display order |
| `<frameworkid>` | `competency_framework.id` | site-level framework id |
| `<frameworkidnumber>` | `competency_framework.idnumber` | the **stable identifier** for the framework — restore uses this to find the framework on the target site |

`<competency>` has no `id` attribute — `backup_nested_element('competency', null, [...])` passes `null` for keys (so attributes), and the `id` appears as a *child* element inside the row instead. Same for the user_competency wrapper below. This is deliberate: there's no `competency_coursecompetency.id` worth preserving across sites; the join key is the pair `(competency.idnumber, framework.idnumber)`.

## `<user_competency>` element → source mapping (user data)

Only present when `users = 1`. Source SQL:

```sql
SELECT ucc.userid, ucc.competencyid, ucc.proficiency, ucc.grade
  FROM {competency_usercompcourse} ucc
 WHERE ucc.courseid = :courseid
   AND ucc.grade IS NOT NULL
```

| XML element | Source DB column |
|---|---|
| `<userid>` | `competency_usercompcourse.userid` |
| `<competencyid>` | `competency_usercompcourse.competencyid` |
| `<proficiency>` | `competency_usercompcourse.proficiency` |
| `<grade>` | `competency_usercompcourse.grade` |

The `AND grade IS NOT NULL` clause restricts to actually-rated user competencies — unrated rows aren't useful to round-trip.

## Activity-scope tree (`backup_activity_competencies_structure_step`)

```
<course_module_competencies>              ← root
  <competencies>
    <competency>                          ← no id key
      idnumber, ruleoutcome, sortorder,
      frameworkidnumber, overridegrade
```

No `<settings>` block, no `<user_competencies>` — competency *user evidence* is course-scoped only, not per-cm. The activity scope is purely the framework linkage.

## Activity-scope `<competency>` element → source mapping

Source SQL:

```sql
SELECT c.idnumber,
       cmc.ruleoutcome, cmc.overridegrade, cmc.sortorder,
       f.idnumber AS frameworkidnumber
  FROM {competency_modulecomp} cmc
  JOIN {competency} c                ON c.id = cmc.competencyid
  JOIN {competency_framework} f      ON f.id = c.competencyframeworkid
 WHERE cmc.cmid = :coursemoduleid
 ORDER BY cmc.sortorder
```

| XML element | Source | Notes |
|---|---|---|
| `<idnumber>` | `competency.idnumber` | the stable identifier — restore matches by this against the course's already-linked competencies |
| `<ruleoutcome>` | `competency_modulecomp.ruleoutcome` | same enum as course-scope |
| `<sortorder>` | `competency_modulecomp.sortorder` | |
| `<frameworkidnumber>` | `competency_framework.idnumber` | |
| `<overridegrade>` | `competency_modulecomp.overridegrade` | bool — whether this cm's rating override the course-level rating |

The activity scope **does not** emit the site-level `competency.id` or `framework.id` — only the idnumbers, because restore must resolve against the course-scope link table that was processed first.

## Source aliases

None at either scope.

## File annotations

None — neither step calls `annotate_files`.

## ID annotations

| Scope | Element | itemtype | field |
|---|---|---|---|
| course | `<user_competency>` | `user` | `userid` |

Only `userid` on the user evidence subtree gets remapped. No `annotate_ids` for the framework / competency references — they re-resolve by `idnumber` at restore.

## DB table names (Moodle 4.5.11)

The PHP refers to tables via class constants (`\core_competency\course_competency::TABLE` etc.) rather than literal table names. The actual table names from `competency/db/install.xml` (or `lib/db/install.xml`) are:

| PHP class constant | Table name |
|---|---|
| `course_competency::TABLE` | `competency_coursecompetency` |
| `course_module_competency::TABLE` | `competency_modulecomp` |
| `course_competency_settings::TABLE` | `competency_coursecompsetting` |
| `competency::TABLE` | `competency` |
| `competency_framework::TABLE` | `competency_framework` |
| `user_competency_course::TABLE` | `competency_usercompcourse` |

Confirm via `gh api 'repos/moodle/moodle/contents/competency/db/install.xml?ref=v4.5.11'` if these drift.

## Scope

### Course-scope `course/competencies.xml`

We don't emit competency data. Canvas Outcomes are conceptually similar to Moodle competencies but the data models don't line up:

- Moodle competencies live in **site-level frameworks** referenced by `idnumber`; Canvas Outcomes have a global-account-scoped GUID-ish id.
- Moodle's `ruleoutcome` enum doesn't have a clean Canvas analogue.
- The restore-time resolution depends on the target Moodle already having the framework imported — which isn't guaranteed in our deployment.

When omitted, emit:

```xml
<course_competencies>
  <settings/>
  <competencies/>
  <user_competencies/>
</course_competencies>
```

### Activity-scope `activities/<mod>_<cmid>/competencies.xml`

Same — emit:

```xml
<course_module_competencies>
  <competencies/>
</course_module_competencies>
```

### Student data to suppress

- Course-scope `<user_competency>` rows (`competency_usercompcourse`) — per-user competency ratings. Restore-time `users = 0` will drop them, but the cleanest emission is an empty `<user_competencies/>` regardless.
- Activity-scope has no user-data subtree.

Other competency-related tables that are **not** in this backup at all (so we don't need to filter them):

- `competency_usercomp` (site-level user competencies)
- `competency_usercompplan` (learning plan ratings)
- `competency_evidence` (the granular evidence log)
- `competency_plan` (user learning plans)

These belong to user-data backups (user-level / system-level), not course backups.
