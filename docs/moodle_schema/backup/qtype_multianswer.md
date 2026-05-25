# `qtype_multianswer` (CLOZE)

**Source:** `question/type/multianswer/backup/moodle2/backup_qtype_multianswer_plugin.class.php` (69 lines).
Class extends `backup_qtype_plugin`.

**Output:** `<plugin_qtype_multianswer_question>` subtree under each `<question qtype="multianswer">` in `questions.xml`.

## How `multianswer` differs from other qtypes

A multianswer (CLOZE) question is a **container** for sub-questions. The
sub-questions are real question rows of other types (typically
`shortanswer`, `numerical`, `multichoice`) that live alongside the
parent multianswer question in the same `<questions>` block — pointed at
via `<sequence>`. The parent's `<questiontext>` carries the prose with
`{N:TYPE:percentage:answer~answer~…}` markup whose `N` references one of
the sub-question rows by id.

This means restoring a multianswer requires **all** referenced
sub-question ids to also be present in `questions.xml`. The
`<sequence>` element is a comma-separated list of those ids.

## Tree

```
<plugin_qtype_multianswer_question>
  <answers>                              ← from add_question_question_answers (parent helper)
    <answer id>
      answertext, answerformat, fraction, feedback, feedbackformat
                  ↑ filled from question_answers.answer (alias)
  <multianswer id>
    question, sequence
```

## Element → source mapping

### `<answer>` (shared)

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_answers.id` | |
| `<answertext>` | **`question_answers.answer`** ⚠️ alias | |
| `<answerformat>` | `question_answers.answerformat` | |
| `<fraction>` | `question_answers.fraction` | |
| `<feedback>` | `question_answers.feedback` | |
| `<feedbackformat>` | `question_answers.feedbackformat` | |

The parent multianswer row itself has no answers — these come from the
sub-questions referenced by `<sequence>`.

### `<multianswer>`

Source: `set_source_table('question_multianswer', ['question' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_multianswer.id` | |
| `<question>` | `question_multianswer.question` | id of the parent multianswer question (self-reference) |
| `<sequence>` | `question_multianswer.sequence` | comma-separated list of sub-question ids in `{N:…}` order |

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<answer>` (shared) | `question_answers.answer` | `<answertext>` |

## File areas

None declared.

## Scope

Everything is course content. We use `qtype_multianswer` as the Moodle
target for Canvas Classic Quizzes' `fill_in_multiple_blanks` and
`multiple_dropdowns` types — see the convention notes in
`../../CLAUDE.md` for the integer-weight quirk Moodle's CLOZE regex
imposes.

## Restore-side caveat

Be careful when emitting this qtype: the sub-question rows referenced by
`<sequence>` must:

1. Exist in the same `<questions>` block (so they get restored first or
   at least in the same backup).
2. Have correct `qtype` values matching the type letters used in the
   parent's `<questiontext>` markup (`SA` shortanswer, `NM` numerical,
   `MC*` multichoice, etc.).
3. Be flagged with `parent = <multianswer question id>` in the `question`
   table. The shared `backup_questions_structure_step` emits this via
   the standard `<parent>` element on `<question>`.
