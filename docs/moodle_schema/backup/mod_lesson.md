# `mod_lesson` — `lesson.xml`

**Source:** `mod/lesson/backup/moodle2/backup_lesson_stepslib.php` →
`backup_lesson_activity_structure_step::define_structure()` (211 lines).

**Output file:** `lesson.xml`.

Lesson is a **branching-navigation** activity: each `lesson_pages` row is
either a content page (with `lesson_branch_tables` jumps) or a question
page (with `lesson_answers` rows). Answers carry `jumpto` values that
form the navigation graph. The branching/navigation graph is course
content; the per-user state (attempts on each answer, branch traversals,
timers, grades) is student data.

## Tree

```
<activity ...>                               ← envelope (see conventions.md)
  <lesson id>
    course, name, intro, introformat,
    practice, modattempts,
    usepassword, password,
    dependency, conditions, grade, custom, ongoing, usemaxgrade,
    maxanswers, maxattempts, review, nextpagedefault, feedback,
    minquestions, maxpages, timelimit, retake, activitylink,
    mediafile, mediaheight, mediawidth, mediaclose, slideshow,
    width, height, bgcolor,
    displayleft, displayleftif, progressbar,
    available, deadline, timemodified,
    completionendreached, completiontimespent, allowofflineattempts

    ── lesson pages (the branching graph) ──
    <pages>
      <page id>
        prevpageid, nextpageid, qtype, qoption, layout,
        display, timecreated, timemodified, title, contents, contentsformat

        ── answers for this page ──
        <answers>
          <answer id>
            jumpto, grade, score, flags, timecreated, timemodified,
            answer_text,                                ⚠️ alias of `answer`
            response, answerformat, responseformat

            ── student data (gated on userinfo) ──
            <attempts>
              <attempt id> userid, retry, correct, useranswer, timeseen

        ── branch-table traversals (gated on userinfo) ──
        <branches>
          <branch id> userid, retry, flag, timeseen, nextpageid

    ── student data (gated on userinfo) ──
    <grades>
      <grade id> userid, grade, late, completed
    <timers>
      <timer id> userid, starttime, lessontime, completed, timemodifiedoffline

    ── per-user / per-group overrides ──
    <overrides>
      <override id> groupid, userid, available, deadline, timelimit,
                    review, maxattempts, retake, password
```

Note the recursive shape: `<answers>` sits **inside** each `<page>`, and
`<attempts>` (student data) sits **inside** each `<answer>`. Pages also
contain `<branches>` (one per traversal of a branch table). This is
different from quiz's flatter `<question_instances>` / `<attempts>`
layout.

## `<lesson>` element → source mapping

Source: `set_source_table('lesson', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `lesson.id` | activity id |
| `<course>` | `lesson.course` | course id (rewritten on restore) |
| `<name>` | `lesson.name` | CHAR(255) |
| `<intro>` | `lesson.intro` | TEXT — lesson description |
| `<introformat>` | `lesson.introformat` | |
| `<practice>` | `lesson.practice` | bool — practice mode (no grade recorded) |
| `<modattempts>` | `lesson.modattempts` | bool — allow attempt re-take |
| `<usepassword>`, `<password>` | same | optional password gate |
| `<dependency>` | `lesson.dependency` | id of another lesson that must be completed first |
| `<conditions>` | `lesson.conditions` | TEXT — serialized dependency conditions |
| `<grade>` | `lesson.grade` | grade-scale spec — positive = max grade, negative = scale id, 0 = no grade |
| `<custom>`, `<ongoing>`, `<usemaxgrade>` | same | scoring flags |
| `<maxanswers>` | `lesson.maxanswers` | int — max answers per page |
| `<maxattempts>` | `lesson.maxattempts` | int |
| `<review>` | `lesson.review` | bool — show review button |
| `<nextpagedefault>` | `lesson.nextpagedefault` | enum: action when answer is correct |
| `<feedback>` | `lesson.feedback` | bool — display default feedback |
| `<minquestions>` | `lesson.minquestions` | int — minimum questions for grading |
| `<maxpages>` | `lesson.maxpages` | int — for cluster pages |
| `<timelimit>` | `lesson.timelimit` | seconds; 0 = none |
| `<retake>` | `lesson.retake` | bool |
| `<activitylink>` | `lesson.activitylink` | linked next-activity id |
| `<mediafile>` | `lesson.mediafile` | filename (blob stored in `mediafile` filearea) |
| `<mediaheight>`, `<mediawidth>`, `<mediaclose>` | same | media popup geometry |
| `<slideshow>` | `lesson.slideshow` | bool — slideshow mode |
| `<width>`, `<height>`, `<bgcolor>` | same | slideshow dimensions |
| `<displayleft>`, `<displayleftif>` | same | left-menu controls |
| `<progressbar>` | `lesson.progressbar` | bool |
| `<available>`, `<deadline>` | same | unix ts; 0 = none |
| `<timemodified>` | same | |
| `<completionendreached>`, `<completiontimespent>` | same | activity-completion thresholds |
| `<allowofflineattempts>` | same | bool (mobile app) |

## `<page>` element → source mapping

Source: `set_source_table('lesson_pages', ['lessonid' => backup::VAR_PARENTID], 'prevpageid ASC')`.

The `prevpageid ASC` ordering is **required**: restore walks the
linked-list of pages by following `prevpageid` references, and pages
must appear in traversal order or restore writes a broken graph.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `lesson_pages.id` | |
| `<prevpageid>` | `lesson_pages.prevpageid` | id of previous page in linked list (0 = first) |
| `<nextpageid>` | `lesson_pages.nextpageid` | id of next page (0 = last) |
| `<qtype>` | `lesson_pages.qtype` | enum: lesson page type (1 shortanswer, 2 truefalse, 3 multichoice, 5 matching, 8 numerical, 10 essay, 20 branchtable, 21 endofbranch, 30 cluster, 31 endofcluster) |
| `<qoption>` | `lesson_pages.qoption` | qtype-specific bool |
| `<layout>` | `lesson_pages.layout` | bool — display layout |
| `<display>` | `lesson_pages.display` | bool — display in menu |
| `<timecreated>`, `<timemodified>` | same | |
| `<title>` | `lesson_pages.title` | CHAR(255) — page heading |
| `<contents>` | `lesson_pages.contents` | TEXT — page body (HTML) |
| `<contentsformat>` | `lesson_pages.contentsformat` | format enum |

## `<answer>` element → source mapping

Source: `set_source_table('lesson_answers', ['pageid' => backup::VAR_PARENTID], 'id ASC')`.

The `id ASC` ordering is required so restore replays answers in the same
order they were created (matching page-form expectations).

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `lesson_answers.id` | |
| `<jumpto>` | `lesson_answers.jumpto` | int — next page id (or sentinel: 0=this page, -1=next page, -9=end of lesson, …) |
| `<grade>` | `lesson_answers.grade` | int — percentage (0–100) |
| `<score>` | `lesson_answers.score` | int — custom score |
| `<flags>` | `lesson_answers.flags` | bitfield (matching: case-sensitive, regex, etc.) |
| `<timecreated>`, `<timemodified>` | same | |
| **`<answer_text>`** ⚠️ | **`lesson_answers.answer`** | **alias** — DB column is `answer`; XML is `<answer_text>` |
| `<response>` | `lesson_answers.response` | TEXT — feedback shown for this answer |
| `<answerformat>` | `lesson_answers.answerformat` | format enum |
| `<responseformat>` | `lesson_answers.responseformat` | format enum |

⚠️ `<answer_text>` is **lesson-specific** — the `question_answers.answer`
column in qbank uses a different alias (`<answertext>`, no underscore).
Don't confuse them.

## `<branch>` element → source mapping (student data)

Source (only when `userinfo`): `set_source_table('lesson_branch', ['pageid' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `lesson_branch.id` | |
| `<userid>` | `lesson_branch.userid` | |
| `<retry>` | `lesson_branch.retry` | int — attempt number |
| `<flag>` | `lesson_branch.flag` | int |
| `<timeseen>` | `lesson_branch.timeseen` | unix ts |
| `<nextpageid>` | `lesson_branch.nextpageid` | id of page the user jumped to |

A `<branch>` row records one user's traversal of one branch-table page.

## `<attempt>` element → source mapping (student data)

Source (only when `userinfo`): `set_source_table('lesson_attempts', ['answerid' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `lesson_attempts.id` | |
| `<userid>` | `lesson_attempts.userid` | |
| `<retry>` | `lesson_attempts.retry` | int |
| `<correct>` | `lesson_attempts.correct` | bool |
| `<useranswer>` | `lesson_attempts.useranswer` | TEXT — what the user typed/selected |
| `<timeseen>` | `lesson_attempts.timeseen` | unix ts |

## `<grade>` element → source mapping (student data)

Source (only when `userinfo`): `set_source_table('lesson_grades', ['lessonid' => backup::VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `lesson_grades.id` |
| `<userid>` | `lesson_grades.userid` |
| `<grade>` | `lesson_grades.grade` |
| `<late>` | `lesson_grades.late` |
| `<completed>` | `lesson_grades.completed` |

## `<timer>` element → source mapping (student data)

Source (only when `userinfo`): `set_source_table('lesson_timer', ['lessonid' => backup::VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `lesson_timer.id` |
| `<userid>` | `lesson_timer.userid` |
| `<starttime>` | `lesson_timer.starttime` |
| `<lessontime>` | `lesson_timer.lessontime` |
| `<completed>` | `lesson_timer.completed` |
| `<timemodifiedoffline>` | `lesson_timer.timemodifiedoffline` |

## `<override>` element → source mapping

Source: `set_source_table('lesson_overrides', $overrideparams)` —
`$overrideparams` filters on `lessonid` and (when `userinfo`/`groups`
are off) suppresses user/group rows by setting their column param to
`null`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `lesson_overrides.id` |
| `<groupid>`, `<userid>` | same |
| `<available>`, `<deadline>`, `<timelimit>` | same |
| `<review>`, `<maxattempts>`, `<retake>` | same |
| `<password>` | `lesson_overrides.password` |

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<answer>` (inside `<answers>`) | `lesson_answers.answer` | `<answer_text>` |

This is the **only** alias in `mod_lesson`. Don't mistake it for the
qbank `<answertext>` alias used in `questions.xml` (different
underscore convention).

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_lesson` | `intro` | `null` | `<intro>` body images |
| `mod_lesson` | `mediafile` | `null` | the `mediafile` popup blob |
| `mod_lesson` | `page_contents` | `id` (page id) | `<contents>` body images for each page |
| `mod_lesson` | `page_answers` | `id` (answer id) | files in `<answer_text>` |
| `mod_lesson` | `page_responses` | `id` (answer id) | files in `<response>` |
| `mod_lesson` | `essay_responses` | `id` (attempt id) | files attached to essay-question user responses (student data) |
| `mod_lesson` | `essay_answers` | `id` (attempt id) | files attached to essay-question grader feedback (student data) |

The two `essay_*` fileareas live under `<attempt>` (student data), so
they're suppressed alongside the rest of the userinfo branches.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<attempt>` | `user` | `userid` |
| `<branch>` | `user` | `userid` |
| `<grade>` | `user` | `userid` |
| `<timer>` | `user` | `userid` |
| `<override>` | `user` | `userid` |
| `<override>` | `group` | `groupid` |

## Subplugin hooks

None. Lesson does not declare any subplugin trees in its backup
stepslib.

## Scope

| Element | We emit? |
|---|---|
| `<lesson>` (activity-level row) | n/a — we don't currently emit `mod_lesson`, but if we did this would be content |
| `<pages>` / `<page>` | content (the navigation graph) |
| `<answers>` / `<answer>` | content |
| `<attempts>` / `<attempt>` (inside `<answer>`) | student data — suppress |
| `<branches>` / `<branch>` (inside `<page>`) | student data — suppress |
| `<grades>` / `<grade>` | student data — suppress |
| `<timers>` / `<timer>` | student data — suppress |
| `<overrides>` / `<override>` | suppress — no per-user/group state in scope |

## Activity task

`backup_lesson_activity_task::define_my_steps()` adds one step:

1. `backup_lesson_activity_structure_step` → `lesson.xml`.

`encode_content_links()` rewrites eight URL forms, all under
`/mod/lesson/`:

| Sentinel | Source URL pattern |
|---|---|
| `$@LESSONINDEX*<courseid>@$` | `/mod/lesson/index.php?id=<courseid>` |
| `$@LESSONVIEWBYID*<cmid>@$` | `/mod/lesson/view.php?id=<cmid>` |
| `$@LESSONVIEWPAGE*<cmid>*<pageid>@$` | `/mod/lesson/view.php?id=<cmid>&pageid=<pageid>` |
| `$@LESSONEDIT*<cmid>@$` | `/mod/lesson/edit.php?id=<cmid>` |
| `$@LESSONEDITPAGE*<cmid>*<pageid>@$` | `/mod/lesson/editpage.php?id=<cmid>&pageid=<pageid>` |
| `$@LESSONESSAY*<cmid>@$` | `/mod/lesson/essay.php?id=<cmid>` |
| `$@LESSONREPORT*<cmid>@$` | `/mod/lesson/report.php?id=<cmid>` |
| `$@LESSONMEDIAFILE*<cmid>@$` | `/mod/lesson/mediafile.php?id=<cmid>` |

We don't run this encoder — Canvas HTML doesn't contain Moodle URLs —
but a Moodle-produced lesson `.mbz` will have these sentinels embedded
in `<contents>`, `<response>`, and similar HTML fields.
