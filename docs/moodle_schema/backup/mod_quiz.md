# `mod_quiz` — `quiz.xml` (and shared `questions.xml`)

**Source:** `mod/quiz/backup/moodle2/backup_quiz_stepslib.php` →
`backup_quiz_activity_structure_step::define_structure()` (169 lines).
Class extends `backup_questions_activity_structure_step`, inheriting the
question-attempt traits.

**Output files:**

- `quiz.xml` — quiz settings, slot structure, sections, feedback bands, optional overrides/grades/attempts.
- `questions.xml` — sibling file with the actual question content, written by `backup_calculate_question_categories` + the shared `backup_questions_structure_step`. See `questions_xml.md`.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <quiz id>
    name, intro, introformat,
    timeopen, timeclose, timelimit, overduehandling, graceperiod,
    preferredbehaviour, canredoquestions, attempts_number,    ⚠️ alias of `attempts`
    attemptonlast, grademethod, decimalpoints, questiondecimalpoints,
    reviewattempt, reviewcorrectness, reviewmaxmarks, reviewmarks,
    reviewspecificfeedback, reviewgeneralfeedback,
    reviewrightanswer, reviewoverallfeedback,
    questionsperpage, navmethod, shuffleanswers,
    sumgrades, grade, timecreated, timemodified,
    password, subnet, browsersecurity,
    delay1, delay2, showuserpicture, showblocks,
    completionattemptsexhausted, completionminattempts, allowofflineattempts

    ── access-rule subplugins (quizaccess_*) ──
    <plugin_quizaccess_*_quiz>...                    ← attached via add_subplugin_structure

    ── grade items (4.5+ multi-grade-item quizzes) ──
    <quiz_grade_items>
      <quiz_grade_item id> sortorder, name

    ── slot structure (the question slots) ──
    <question_instances>
      <question_instance id>
        quizid, slot, page, displaynumber,
        requireprevious, maxmark, quizgradeitemid
        <question_reference id>
          usingcontextid, component, questionarea, questionbankentryid, version
        <question_set_reference id>
          usingcontextid, component, questionarea, questionscontextid, filtercondition

    ── sections (page-break / heading boundaries) ──
    <sections>
      <section id> firstslot, heading, shufflequestions

    ── overall feedback bands ──
    <feedbacks>
      <feedback id> feedbacktext, feedbacktextformat, mingrade, maxgrade

    ── per-user / per-group overrides ──
    <overrides>
      <override id> userid, groupid, timeopen, timeclose, timelimit, attempts, password

    ── student data (gated on userinfo) ──
    <grades>
      <grade id> userid, gradeval, timemodified           ⚠️ gradeval = alias of `grade`
    <attempts>
      <attempt id>
        userid, attemptnum,                                 ⚠️ attemptnum = alias of `attempt`
        uniqueid, layout, currentpage, preview,
        state, timestart, timefinish, timemodified,
        timemodifiedoffline, timecheckstate, sumgrades,
        gradednotificationsenttime
        <question_usage id> component, preferredbehaviour
          <question_attempts>
            <question_attempt id> slot, behaviour, questionid, variant,
                                  maxmark, minfraction, maxfraction,
                                  flagged, questionsummary, rightanswer,
                                  responsesummary, timemodified
              <steps>
                <step id> sequencenumber, state, fraction, timecreated, userid
                  <response>
                    <variable name="..."> value
              ...
        <plugin_quizaccess_*_attempt>...
```

## `<quiz>` element → source mapping

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `quiz.id` | activity id |
| `<name>` | `quiz.name` | CHAR(255) |
| `<intro>` | `quiz.intro` | TEXT — quiz description |
| `<introformat>` | `quiz.introformat` | |
| `<timeopen>`, `<timeclose>` | same | unix ts; 0 = none |
| `<timelimit>` | `quiz.timelimit` | seconds; 0 = none |
| `<overduehandling>` | `quiz.overduehandling` | enum: `autoabandon`, `autosubmit`, `graceperiod` |
| `<graceperiod>` | `quiz.graceperiod` | seconds (only when `overduehandling = graceperiod`) |
| `<preferredbehaviour>` | `quiz.preferredbehaviour` | qbehaviour name (`deferredfeedback`, `interactive`, `immediatefeedback`, `adaptive`, …) |
| `<canredoquestions>` | `quiz.canredoquestions` | bool |
| **`<attempts_number>`** ⚠️ | **`quiz.attempts`** | **alias** — DB column is `attempts`; XML is `<attempts_number>` |
| `<attemptonlast>` | `quiz.attemptonlast` | bool |
| `<grademethod>` | `quiz.grademethod` | enum: 1 highest, 2 average, 3 first, 4 last |
| `<decimalpoints>`, `<questiondecimalpoints>` | same | |
| `<reviewattempt>`, `<reviewcorrectness>`, `<reviewmaxmarks>`, `<reviewmarks>`, `<reviewspecificfeedback>`, `<reviewgeneralfeedback>`, `<reviewrightanswer>`, `<reviewoverallfeedback>` | same column names | bitfields encoding when each piece of feedback is shown (during/immediately/later/after-close) |
| `<questionsperpage>` | `quiz.questionsperpage` | int — 0 = all on one page |
| `<navmethod>` | `quiz.navmethod` | enum: `free`, `sequential` |
| `<shuffleanswers>` | `quiz.shuffleanswers` | bool — quiz-wide answer shuffle default |
| `<sumgrades>` | `quiz.sumgrades` | NUMBER(10,5) — sum of all slot maxmarks. Apply `max_number(10, 5)`. |
| `<grade>` | `quiz.grade` | NUMBER(10,5) — final grade scale (typically 100). Apply `max_number(10, 5)`. |
| `<timecreated>`, `<timemodified>` | same | |
| `<password>` | `quiz.password` | CHAR(255) — quiz-entry password |
| `<subnet>` | `quiz.subnet` | CHAR(255) — IP allowlist |
| `<browsersecurity>` | `quiz.browsersecurity` | qbrowsersecurity name (`-`, `securewindow`) |
| `<delay1>`, `<delay2>` | same | seconds between attempts |
| `<showuserpicture>`, `<showblocks>` | same | bool |
| `<completionattemptsexhausted>`, `<completionminattempts>` | same | activity-completion thresholds |
| `<allowofflineattempts>` | `quiz.allowofflineattempts` | bool (mobile app) |

Source: `set_source_table('quiz', ['id' => backup::VAR_ACTIVITYID])`.

## `<question_instance>` element → source mapping

Source: `set_source_table('quiz_slots', ['quizid' => backup::VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `quiz_slots.id` |
| `<quizid>` | `quiz_slots.quizid` |
| `<slot>` | `quiz_slots.slot` |
| `<page>` | `quiz_slots.page` |
| `<displaynumber>` | `quiz_slots.displaynumber` |
| `<requireprevious>` | `quiz_slots.requireprevious` |
| `<maxmark>` | `quiz_slots.maxmark` (NUMBER(12,7)) |
| `<quizgradeitemid>` | `quiz_slots.quizgradeitemid` (multi-grade-item linkage) |

Each `<question_instance>` then carries:

- One `<question_reference>` (single fixed question), via `add_question_references($qinstance, 'mod_quiz', 'slot')`. Source: `question_references` filtered on `usingcontextid=context, component='mod_quiz', questionarea='slot', itemid=slot.id`.
- One `<question_set_reference>` (random pull from a category), via `add_question_set_references($qinstance, 'mod_quiz', 'slot')`. Source: `question_set_references` with the same filter shape.

A given slot has **either** a `<question_reference>` (fixed question) **or** a `<question_set_reference>` (random pool), not both. The actual `<question>` content lives in `questions.xml` and is keyed by `questionbankentryid` + `version`. Random-pool slots reference a `qtype="random"` question record that carries no per-qtype plugin payload — see `qtype_random.md` for the filter-condition JSON shape and why the plugin subtree is empty.

## `<section>` element → source mapping

Source: `set_source_table('quiz_sections', ['quizid' => backup::VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `quiz_sections.id` |
| `<firstslot>` | `quiz_sections.firstslot` |
| `<heading>` | `quiz_sections.heading` |
| `<shufflequestions>` | `quiz_sections.shufflequestions` |

## `<feedback>` element → source mapping

Source: `set_source_table('quiz_feedback', ['quizid' => backup::VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `quiz_feedback.id` |
| `<feedbacktext>` | `quiz_feedback.feedbacktext` |
| `<feedbacktextformat>` | `quiz_feedback.feedbacktextformat` |
| `<mingrade>`, `<maxgrade>` | same | |

## `<override>` element → source mapping

Source: `set_source_table('quiz_overrides', $overrideparams)` — params filter on `quiz` (the quiz id) and (when userinfo/groups is off) suppress user/group rows by setting their column param to `null`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `quiz_overrides.id` |
| `<userid>`, `<groupid>` | same |
| `<timeopen>`, `<timeclose>`, `<timelimit>` | same |
| `<attempts>` | `quiz_overrides.attempts` (NB: **not** aliased here) |
| `<password>` | `quiz_overrides.password` |

## `<grade>` (per student) → source mapping

Source (only when `userinfo`): `set_source_table('quiz_grades', ['quiz' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `quiz_grades.id` | |
| `<userid>` | `quiz_grades.userid` | |
| **`<gradeval>`** ⚠️ | **`quiz_grades.grade`** | **alias** — DB column is `grade`; XML is `<gradeval>` |
| `<timemodified>` | `quiz_grades.timemodified` | |

## `<attempt>` → source mapping

Source (only when `userinfo`): `set_source_sql('SELECT * FROM {quiz_attempts} WHERE quiz = :quiz AND preview = 0', ['quiz' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `quiz_attempts.id` | |
| `<userid>` | `quiz_attempts.userid` | |
| **`<attemptnum>`** ⚠️ | **`quiz_attempts.attempt`** | **alias** — DB column is `attempt`; XML is `<attemptnum>` |
| `<uniqueid>`, `<layout>`, `<currentpage>`, `<preview>`, `<state>`, `<timestart>`, `<timefinish>`, `<timemodified>`, `<timemodifiedoffline>`, `<timecheckstate>`, `<sumgrades>`, `<gradednotificationsenttime>` | same | |

The nested `<question_usage>` / `<question_attempts>` / `<step>` / `<response>` subtree is built by `add_question_usages($attempt, 'uniqueid')` (defined in `backup_questions_attempt_data_trait`, see `core_backup_stepslib.php` line ~150). It records every interaction step a student made; we never emit any of it.

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<quiz>` | `quiz.attempts` | `<attempts_number>` |
| `<grade>` (under `<grades>`) | `quiz_grades.grade` | `<gradeval>` |
| `<attempt>` (under `<attempts>`) | `quiz_attempts.attempt` | `<attemptnum>` |

These three are easy to get wrong — `install.xml` shows the column names
(`attempts`, `grade`, `attempt`), but the restore code reads the
*element* names. Use the right-hand column.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_quiz` | `intro` | `null` | `<intro>` body images |
| `mod_quiz` | `feedback` | `id` (feedback row id) | `<feedback><feedbacktext>` body images |

Per-question file annotations (`question`, `qtype_*`, `qbank_*` fileareas) are handled at the activity-task level by `backup_annotate_all_question_files`, not here.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<override>` | `user` | `userid` |
| `<override>` | `group` | `groupid` |
| `<grade>` | `user` | `userid` |
| `<attempt>` | `user` | `userid` |

## Subplugin hooks

```php
$this->add_subplugin_structure('quizaccess', $quiz, true);     // settings (e.g. seb config)
$this->add_subplugin_structure('quizaccess', $attempt, true);  // per-attempt access state
```

We emit empty wrappers for the `quizaccess_*` subplugins.

## Scope

| Element | We emit? |
|---|---|
| `<quiz>` (activity-level row) | ✅ yes — content |
| `<quiz_grade_items>` / `<quiz_grade_item>` | ❌ no today (default single grade item) — flagged in `../README.md` |
| `<question_instances>` / `<question_instance>` (+ `<question_reference>`) | ✅ yes — content |
| `<question_set_reference>` | ✅ yes — emitted for slots that hold a random pull (e.g. Canvas NQ `BankEntry` items with a resolvable `bank_id`; filter JSON targets the bank's question_category). See `qtype_random.md`. |
| `<sections>` / `<section>` | ✅ yes — content |
| `<feedbacks>` / `<feedback>` | ✅ yes — content (overall feedback bands) |
| `<overrides>` / `<override>` | ❌ no — no per-student state |
| `<grades>` / `<attempts>` (and the entire question_usage subtree) | ❌ no — student data |

## Activity task

`backup_quiz_activity_task` adds three steps:

1. `backup_quiz_activity_structure_step` → `quiz.xml`.
2. `backup_calculate_question_categories` — populates `backup_ids_temp` with the question categories that are referenced by this quiz's slots.
3. `backup_delete_temp_questions` — cleans up the temp question ids after categories have been resolved.

The `backup_questions_structure_step` (which writes `questions.xml`) runs
later as part of the standard activity-task pipeline, picking up the
categories that step 2 above flagged.

`encode_content_links()` rewrites three URL forms: quiz index
(`/mod/quiz/index.php?id=`), quiz view by cmid (`view.php?id=`), and quiz
view by quiz id (`view.php?q=`).
