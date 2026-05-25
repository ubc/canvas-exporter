# `mod_workshop` — `workshop.xml`

**Source:** `mod/workshop/backup/moodle2/backup_workshop_stepslib.php` →
`backup_workshop_activity_structure_step::define_structure()` (220 lines).

**Output file:** `workshop.xml`.

Workshop is a peer-assessment activity with **two subplugin families** wired
into the stepslib at multiple points:

- `workshopform_*` — grading strategies (`accumulative`, `comparison`,
  `numerrors`, `rubric`). The strategy plugin defines the assessment
  form (dimensions / criteria) and the per-assessment grades along each
  dimension. Attached at four nodes: the workshop itself (form
  definition), the reference assessment of each example submission, and
  the per-user `exampleassessment` + `assessment` rows.
- `workshopeval_*` — grading-grade evaluators (`best` is the only
  bundled one). Computes how well a reviewer assessed compared to others.
  Attached once at the workshop level.

Both subplugin trees are emitted via `$this->add_subplugin_structure(...)`
calls (the wrappers are `<grade_strategy>` and `<grade_evaluation>` once
the subplugin name is appended). We don't document the subplugin
internals here; fetch
`mod/workshop/form/<strategy>/backup/moodle2/backup_workshopform_<strategy>_subplugin.class.php`
or
`mod/workshop/eval/<eval>/backup/moodle2/backup_workshopeval_<eval>_subplugin.class.php`
when needed.

## Tree

```
<activity ...>                               ← envelope (see conventions.md)
  <workshop id>
    name, intro, introformat,
    instructauthors, instructauthorsformat,
    instructreviewers, instructreviewersformat,
    timemodified, phase, useexamples,
    usepeerassessment, useselfassessment,
    grade, gradinggrade,
    strategy, evaluation, gradedecimals,
    submissiontypetext, submissiontypefile, nattachments,
    submissionfiletypes, latesubmissions, maxbytes,
    examplesmode, submissionstart, submissionend,
    assessmentstart, assessmentend,
    conclusion, conclusionformat,
    overallfeedbackmode, overallfeedbackfiles,
    overallfeedbackfiletypes, overallfeedbackmaxbytes

    ── workshopform_* subplugin (grading strategy form definition) ──
    <plugin_workshopform_*_workshop>...           ← attached via add_subplugin_structure

    ── workshopeval_* subplugin (grading evaluator settings) ──
    <plugin_workshopeval_*_workshop>...           ← attached via add_subplugin_structure

    ── example submissions (course content) ──
    <examplesubmissions>
      <examplesubmission id>
        timecreated, timemodified, title, content, contentformat,
        contenttrust, attachment

        ── reference assessment (the "ideal" assessment, course content) ──
        <referenceassessment id>
          timecreated, timemodified, grade,
          feedbackauthor, feedbackauthorformat, feedbackauthorattachment

          ── workshopform_* subplugin (per-dimension grades on the reference) ──
          <plugin_workshopform_*_referenceassessment>...

        ── student data: assessments students made of the example ──
        <exampleassessments>
          <exampleassessment id>
            reviewerid, weight, timecreated, timemodified, grade,
            gradinggrade, gradinggradeover, gradinggradeoverby,
            feedbackauthor, feedbackauthorformat, feedbackauthorattachment,
            feedbackreviewer, feedbackreviewerformat
            <plugin_workshopform_*_exampleassessment>...

    ── student data: user submissions ──
    <submissions>
      <submission id>
        authorid, timecreated, timemodified, title, content, contentformat,
        contenttrust, attachment, grade, gradeover, gradeoverby,
        feedbackauthor, feedbackauthorformat, timegraded, published, late

        ── student data: peer/self assessments of this submission ──
        <assessments>
          <assessment id>
            reviewerid, weight, timecreated, timemodified, grade,
            gradinggrade, gradinggradeover, gradinggradeoverby,
            feedbackauthor, feedbackauthorformat, feedbackauthorattachment,
            feedbackreviewer, feedbackreviewerformat
            <plugin_workshopform_*_assessment>...

    ── student data: per-user aggregated grading-grade ──
    <aggregations>
      <aggregation id> userid, gradinggrade, timegraded
```

## `<workshop>` element → source mapping

Source: `set_source_table('workshop', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `workshop.id` | activity id |
| `<name>` | `workshop.name` | CHAR(255) |
| `<intro>` | `workshop.intro` | TEXT — short description |
| `<introformat>` | `workshop.introformat` | |
| `<instructauthors>` | `workshop.instructauthors` | TEXT — instructions for submitters |
| `<instructauthorsformat>` | `workshop.instructauthorsformat` | |
| `<instructreviewers>` | `workshop.instructreviewers` | TEXT — instructions for assessors |
| `<instructreviewersformat>` | `workshop.instructreviewersformat` | |
| `<timemodified>` | same | |
| `<phase>` | `workshop.phase` | enum: 10 setup, 20 submission, 30 assessment, 40 evaluation, 50 closed |
| `<useexamples>` | `workshop.useexamples` | bool |
| `<usepeerassessment>`, `<useselfassessment>` | same | bool |
| `<grade>` | `workshop.grade` | max grade for submission |
| `<gradinggrade>` | `workshop.gradinggrade` | max grade for assessment quality |
| `<strategy>` | `workshop.strategy` | enum: `workshopform_*` plugin name (`accumulative`, `comparison`, `numerrors`, `rubric`) |
| `<evaluation>` | `workshop.evaluation` | enum: `workshopeval_*` plugin name (typically `best`) |
| `<gradedecimals>` | `workshop.gradedecimals` | int — grade rounding |
| `<submissiontypetext>` | `workshop.submissiontypetext` | enum: 0=disabled, 1=optional, 2=required |
| `<submissiontypefile>` | `workshop.submissiontypefile` | enum (same as above) |
| `<nattachments>` | `workshop.nattachments` | int — max attachments per submission |
| `<submissionfiletypes>` | `workshop.submissionfiletypes` | accepted file-extension list |
| `<latesubmissions>` | `workshop.latesubmissions` | bool |
| `<maxbytes>` | `workshop.maxbytes` | int — max attachment size |
| `<examplesmode>` | `workshop.examplesmode` | enum: 0 voluntary, 1 before-own, 2 before-assessing |
| `<submissionstart>`, `<submissionend>` | same | unix ts; 0 = none |
| `<assessmentstart>`, `<assessmentend>` | same | unix ts; 0 = none |
| `<conclusion>` | `workshop.conclusion` | TEXT — shown in phase 50 |
| `<conclusionformat>` | `workshop.conclusionformat` | |
| `<overallfeedbackmode>` | `workshop.overallfeedbackmode` | enum: 0 disabled, 1 enabled, 2 required |
| `<overallfeedbackfiles>` | `workshop.overallfeedbackfiles` | int — max overall-feedback attachments |
| `<overallfeedbackfiletypes>` | `workshop.overallfeedbackfiletypes` | accepted extension list |
| `<overallfeedbackmaxbytes>` | `workshop.overallfeedbackmaxbytes` | int |

## `<examplesubmission>` element → source mapping

Source (always, regardless of `userinfo` — examples are course content):

```sql
SELECT * FROM {workshop_submissions} WHERE workshopid = ? AND example = 1
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `workshop_submissions.id` |
| `<timecreated>`, `<timemodified>` | same |
| `<title>` | `workshop_submissions.title` |
| `<content>` | `workshop_submissions.content` (TEXT) |
| `<contentformat>` | `workshop_submissions.contentformat` |
| `<contenttrust>` | `workshop_submissions.contenttrust` |
| `<attachment>` | `workshop_submissions.attachment` (bool — has attachment) |

`example = 1` distinguishes course-content examples from user
submissions. Note that `authorid`, `grade`, `feedbackauthor`, etc. are
**not** emitted on example submissions — example rows that have those
values populated are still filtered down to just the columns listed.

## `<referenceassessment>` element → source mapping

Source (always — the reference is course content):

```sql
SELECT * FROM {workshop_assessments} WHERE weight = 1 AND submissionid = ?
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `workshop_assessments.id` |
| `<timecreated>`, `<timemodified>` | same |
| `<grade>` | `workshop_assessments.grade` |
| `<feedbackauthor>` | `workshop_assessments.feedbackauthor` |
| `<feedbackauthorformat>` | `workshop_assessments.feedbackauthorformat` |
| `<feedbackauthorattachment>` | `workshop_assessments.feedbackauthorattachment` |

`weight = 1` marks the reference assessment (the "ideal" assessment the
instructor sets up so students have something to compare to). Per-row
`workshopform_*` subplugin data (the grades along each dimension) is
attached underneath.

## `<exampleassessment>` element → source mapping (student data)

Source (only when `userinfo`):

```sql
SELECT * FROM {workshop_assessments} WHERE weight = 0 AND submissionid = ?
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `workshop_assessments.id` |
| `<reviewerid>` | `workshop_assessments.reviewerid` |
| `<weight>` | `workshop_assessments.weight` (always 0 here) |
| `<timecreated>`, `<timemodified>` | same |
| `<grade>` | `workshop_assessments.grade` |
| `<gradinggrade>` | `workshop_assessments.gradinggrade` |
| `<gradinggradeover>`, `<gradinggradeoverby>` | same |
| `<feedbackauthor>`, `<feedbackauthorformat>`, `<feedbackauthorattachment>` | same |
| `<feedbackreviewer>`, `<feedbackreviewerformat>` | same |

These are practice assessments students do against the example
submission. Filtered to `weight = 0` to exclude the reference row that
also lives in `workshop_assessments`.

## `<submission>` element → source mapping (student data)

Source (only when `userinfo`):

```sql
SELECT * FROM {workshop_submissions} WHERE workshopid = ? AND example = 0
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `workshop_submissions.id` |
| `<authorid>` | `workshop_submissions.authorid` |
| `<timecreated>`, `<timemodified>` | same |
| `<title>` | `workshop_submissions.title` |
| `<content>`, `<contentformat>`, `<contenttrust>` | same |
| `<attachment>` | `workshop_submissions.attachment` |
| `<grade>` | `workshop_submissions.grade` |
| `<gradeover>`, `<gradeoverby>` | same |
| `<feedbackauthor>`, `<feedbackauthorformat>` | same |
| `<timegraded>` | `workshop_submissions.timegraded` |
| `<published>`, `<late>` | same |

`example = 0` is the opposite filter to `<examplesubmission>` — these are
real user submissions.

## `<assessment>` element → source mapping (student data)

Source (only when `userinfo`):
`set_source_table('workshop_assessments', ['submissionid' => backup::VAR_PARENTID])`.

Same columns as `<exampleassessment>` above. The difference is that
`<assessment>` rows hang under `<submission>` (real user submissions),
whereas `<exampleassessment>` hangs under `<examplesubmission>` (example
content). Both pull from the same `workshop_assessments` table; the
subtree placement is what distinguishes them.

## `<aggregation>` element → source mapping (student data)

Source (only when `userinfo`):
`set_source_table('workshop_aggregations', ['workshopid' => backup::VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `workshop_aggregations.id` |
| `<userid>` | `workshop_aggregations.userid` |
| `<gradinggrade>` | `workshop_aggregations.gradinggrade` |
| `<timegraded>` | `workshop_aggregations.timegraded` |

Per-user aggregated grading grade (how well this user assessed others,
averaged across all their assessments).

## Source aliases

None. `mod_workshop` does not call `set_source_alias()` anywhere.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_workshop` | `intro` | `null` | `<intro>` body images |
| `mod_workshop` | `instructauthors` | `null` | `<instructauthors>` body images |
| `mod_workshop` | `instructreviewers` | `null` | `<instructreviewers>` body images |
| `mod_workshop` | `conclusion` | `null` | `<conclusion>` body images |
| `mod_workshop` | `submission_content` | `id` (submission id) | files embedded in `<content>` of `<examplesubmission>` and `<submission>` |
| `mod_workshop` | `submission_attachment` | `id` (submission id) | submission attachment blobs |
| `mod_workshop` | `overallfeedback_content` | `id` (assessment id) | files in `<feedbackauthor>` (on reference, example, and peer assessments) |
| `mod_workshop` | `overallfeedback_attachment` | `id` (assessment id) | overall-feedback attachment blobs |

Note that `submission_content` / `submission_attachment` are annotated
on both `<examplesubmission>` (course content) and `<submission>`
(student data); the userinfo gate determines which itemids actually
have rows.

Subplugin file areas (one set per `workshopform_*` strategy) are
declared by the subplugin classes, not here.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<exampleassessment>` | `user` | `reviewerid` |
| `<submission>` | `user` | `authorid`, `gradeoverby` |
| `<assessment>` | `user` | `reviewerid`, `gradinggradeoverby` |
| `<aggregation>` | `user` | `userid` |

## Subplugin hooks

```php
$this->add_subplugin_structure('workshopform', $workshop, true);              // form definition
$this->add_subplugin_structure('workshopeval', $workshop, true);              // evaluator settings
$this->add_subplugin_structure('workshopform', $referenceassessment, true);   // per-dimension grades on reference
$this->add_subplugin_structure('workshopform', $exampleassessment, true);     // per-dimension grades on example assessment
$this->add_subplugin_structure('workshopform', $assessment, true);            // per-dimension grades on peer assessment
```

Five subplugin attach points in total — one for `workshopeval`, four for
`workshopform`. The same `workshopform_*` strategy is reused at all four
form-attach points, but its inner element wrapper changes name based on
the attach context (`_workshop`, `_referenceassessment`,
`_exampleassessment`, `_assessment` suffix).

## Scope

| Element | We emit? |
|---|---|
| `<workshop>` (activity-level row) | n/a — not in our emitter; would be content if it were |
| `<plugin_workshopform_*_workshop>` (form definition) | content |
| `<plugin_workshopeval_*_workshop>` (evaluator settings) | content |
| `<examplesubmissions>` / `<examplesubmission>` | content |
| `<referenceassessment>` (+ `<plugin_workshopform_*_referenceassessment>`) | content |
| `<exampleassessments>` / `<exampleassessment>` | student data — suppress |
| `<submissions>` / `<submission>` | student data — suppress |
| `<assessments>` / `<assessment>` (inside `<submission>`) | student data — suppress |
| `<aggregations>` / `<aggregation>` | student data — suppress |

Example submissions and the reference assessment **are course content**
even though they look like submissions/assessments structurally — they're
exemplars the instructor builds for the assessment phase. The
`example = 1` and `weight = 1` filters in the SQL are not gated on
`userinfo`.

## Activity task

`backup_workshop_activity_task::define_my_steps()` adds one step:

1. `backup_workshop_activity_structure_step` → `workshop.xml`.

`encode_content_links()` rewrites two URL forms:

| Sentinel | Source URL pattern |
|---|---|
| `$@WORKSHOPINDEX*<courseid>@$` | `/mod/workshop/index.php?id=<courseid>` |
| `$@WORKSHOPVIEWBYID*<cmid>@$` | `/mod/workshop/view.php?id=<cmid>` |
