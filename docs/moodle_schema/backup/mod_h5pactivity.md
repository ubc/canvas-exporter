# `mod_h5pactivity` — `h5pactivity.xml`

**Source:** `mod/h5pactivity/backup/moodle2/backup_h5pactivity_stepslib.php` →
`backup_h5pactivity_activity_structure_step::define_structure()` (88 lines).

**Output file:** `h5pactivity.xml`.

`mod_h5pactivity` is Moodle 4.x's native H5P activity wrapper (distinct
from the older `mod_hvp` Joubel plugin). Like SCORM, the load-bearing
artefact is the **package zip** (`.h5p` file) sitting in the `package`
filearea — the activity row is mostly thin metadata; H5P core does the
content parsing at runtime via Moodle's `core_h5p` subsystem.

The interesting xAPI-style attempt data (each interaction within the
H5P content fires statements) lives in `h5pactivity_attempts` and
`h5pactivity_attempts_results`. All of that is student data.

## Tree

```
<activity ...>                               ← envelope (see conventions.md)
  <h5pactivity id>
    name, timecreated, timemodified, intro, introformat,
    grade, displayoptions, enabletracking, grademethod, reviewmode

    ── student data (gated on userinfo) ──
    <attempts>
      <attempt id>
        h5pactivityid, userid, timecreated, timemodified, attempt,
        rawscore, maxscore, duration, completion, success, scaled

        ── per-interaction xAPI results within this attempt ──
        <results>
          <result id>
            attemptid, subcontent, timecreated, interactiontype,
            description, correctpattern, response, additionals,
            rawscore, maxscore, duration, completion, success
```

The simplest tree of the five modules in this batch — the activity row
plus a two-level student-data branch.

## `<h5pactivity>` element → source mapping

Source: `set_source_table('h5pactivity', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `h5pactivity.id` | activity id |
| `<name>` | `h5pactivity.name` | CHAR(255) |
| `<timecreated>`, `<timemodified>` | same | |
| `<intro>` | `h5pactivity.intro` | TEXT |
| `<introformat>` | `h5pactivity.introformat` | |
| `<grade>` | `h5pactivity.grade` | grade-scale spec — positive = max grade, negative = scale id, 0 = no grade |
| `<displayoptions>` | `h5pactivity.displayoptions` | bitfield: download button, embed button, copyright, frame |
| `<enabletracking>` | `h5pactivity.enabletracking` | bool — record xAPI statements |
| `<grademethod>` | `h5pactivity.grademethod` | enum: 1 highest, 2 average, 3 last, 4 first, 5 manual |
| `<reviewmode>` | `h5pactivity.reviewmode` | enum: 1 none, 2 on completion, 3 always |

That's the entire activity row — H5P's content settings (which library,
what params) are inside the `.h5p` zip, not in this table.

## `<attempt>` element → source mapping (student data)

Source (only when `userinfo`):
`set_source_table('h5pactivity_attempts', ['h5pactivityid' => backup::VAR_PARENTID], 'id ASC')`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `h5pactivity_attempts.id` | |
| `<h5pactivityid>` | `h5pactivity_attempts.h5pactivityid` | parent activity id (redundant with structure but written explicitly) |
| `<userid>` | `h5pactivity_attempts.userid` | |
| `<timecreated>`, `<timemodified>` | same | |
| `<attempt>` | `h5pactivity_attempts.attempt` | int — attempt number for this user |
| `<rawscore>` | `h5pactivity_attempts.rawscore` | int — raw score |
| `<maxscore>` | `h5pactivity_attempts.maxscore` | int — max possible score |
| `<duration>` | `h5pactivity_attempts.duration` | int — seconds spent |
| `<completion>` | `h5pactivity_attempts.completion` | bool — H5P-reported completion |
| `<success>` | `h5pactivity_attempts.success` | tristate: 0=fail, 1=pass, null=unknown |
| `<scaled>` | `h5pactivity_attempts.scaled` | NUMBER — scaled score 0–1 |

## `<result>` element → source mapping (student data)

Source (only when `userinfo`):
`set_source_table('h5pactivity_attempts_results', ['attemptid' => backup::VAR_PARENTID], 'id ASC')`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `h5pactivity_attempts_results.id` | |
| `<attemptid>` | `h5pactivity_attempts_results.attemptid` | |
| `<subcontent>` | `h5pactivity_attempts_results.subcontent` | xAPI subcontent id — addresses an interaction inside the H5P |
| `<timecreated>` | `h5pactivity_attempts_results.timecreated` | |
| `<interactiontype>` | `h5pactivity_attempts_results.interactiontype` | xAPI interaction type (`choice`, `fill-in`, `matching`, `true-false`, `compound`, etc.) |
| `<description>` | `h5pactivity_attempts_results.description` | TEXT — interaction prompt |
| `<correctpattern>` | `h5pactivity_attempts_results.correctpattern` | TEXT — xAPI correct-responses-pattern (e.g. `1[,]3` for multiselect) |
| `<response>` | `h5pactivity_attempts_results.response` | TEXT — user's response |
| `<additionals>` | `h5pactivity_attempts_results.additionals` | TEXT — JSON blob with extra xAPI extensions |
| `<rawscore>`, `<maxscore>` | same | per-interaction scores |
| `<duration>` | `h5pactivity_attempts_results.duration` | int — seconds |
| `<completion>` | `h5pactivity_attempts_results.completion` | bool |
| `<success>` | `h5pactivity_attempts_results.success` | tristate |

Each `<result>` is one xAPI statement; an H5P content with multiple
interactions (e.g. a Question Set or Interactive Video) produces many
result rows per attempt.

## Source aliases

None.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_h5pactivity` | `intro` | `null` | `<intro>` body images |
| `mod_h5pactivity` | `package` | `null` | the `.h5p` zip blob (the actual H5P content) |

That's it. The H5P-runtime-cached files (extracted libraries, generated
images, etc.) are managed by `core_h5p` and **not** carried in the
backup — restore re-extracts from `package`.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<attempt>` | `user` | `userid` |

## Subplugin hooks

None. `mod_h5pactivity` does not declare any subplugin trees.

## Scope

| Element | We emit? |
|---|---|
| `<h5pactivity>` (activity-level row) | n/a — not in our emitter today |
| `<attempts>` / `<attempt>` | student data — suppress |
| `<results>` / `<result>` | student data — suppress |

If we ever emit `mod_h5pactivity`, the `.h5p` package zip in the
`package` filearea is the load-bearing artefact — like SCORM, without
it the restored activity has metadata but no content.

## Activity task

`backup_h5pactivity_activity_task::define_my_steps()` adds one step:

1. `backup_h5pactivity_activity_structure_step` → `h5pactivity.xml`.

`encode_content_links()` rewrites two URL forms:

| Sentinel | Source URL pattern |
|---|---|
| `$@H5PACTIVITYINDEX*<courseid>@$` | `/mod/h5pactivity/index.php?id=<courseid>` |
| `$@H5PACTIVITYVIEWBYID*<cmid>@$` | `/mod/h5pactivity/view.php?id=<cmid>` |
