# `qtype_gapselect`

**Source:** `question/type/gapselect/backup/moodle2/backup_qtype_gapselect_plugin.class.php` (66 lines).
Class extends `backup_qtype_plugin`. "Select missing words" — the
dropdown-driven sibling of `qtype_ddwtos`: authors write a passage with
`[[1]]`, `[[2]]`, … placeholders and students pick from a `<select>`
at each slot.

**Output:** `<plugin_qtype_gapselect_question>` subtree under each
`<question qtype="gapselect">` in `questions.xml`.

## Tree

```
<plugin_qtype_gapselect_question>
  <answers>                              ← from add_question_question_answers (parent helper)
    <answer id>
      answertext, answerformat, fraction, feedback, feedbackformat
                  ↑ filled from question_answers.answer (alias)
  <gapselect id>
    shuffleanswers,
    correctfeedback, correctfeedbackformat,
    partiallycorrectfeedback, partiallycorrectfeedbackformat,
    incorrectfeedback, incorrectfeedbackformat,
    shownumcorrect
```

Identical shape to `qtype_ddwtos` — both use `question_answers` for
the choice list and store options in their own dedicated table.

## Element → source mapping

### `<answer>` (shared, from `add_question_question_answers`)

Source: `set_source_table('question_answers', ['question' => VAR_PARENTID], 'id ASC')`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_answers.id` | |
| `<answertext>` | **`question_answers.answer`** ⚠️ | **alias** — the choice text (one row per option) |
| `<answerformat>` | `question_answers.answerformat` | |
| `<fraction>` | `question_answers.fraction` | usually 0 — per-blank scoring is positional, not fraction-based |
| `<feedback>` | `question_answers.feedback` | gapselect encodes `group:0` here for choice grouping |
| `<feedbackformat>` | `question_answers.feedbackformat` | |

### `<gapselect>`

Source: `set_source_table('question_gapselect', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_gapselect.id` | |
| `<shuffleanswers>` | `question_gapselect.shuffleanswers` | bool |
| `<correctfeedback>` | `question_gapselect.correctfeedback` | HTML |
| `<correctfeedbackformat>` | same | format enum |
| `<partiallycorrectfeedback>` | same | HTML |
| `<partiallycorrectfeedbackformat>` | same | |
| `<incorrectfeedback>` | same | HTML |
| `<incorrectfeedbackformat>` | same | |
| `<shownumcorrect>` | `question_gapselect.shownumcorrect` | bool |

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<answer>` | `question_answers.answer` | `<answertext>` |

## File areas

None declared by this qtype — `get_qtype_fileareas()` is not
overridden on `backup_qtype_gapselect_plugin`, so the abstract base
returns `[]`. The four feedback HTML fields can still carry
`@@PLUGINFILE@@` references, but they're resolved through the parent
`question` component's standard areas via
`backup_annotate_all_question_files`.

## Scope

Everything is course content. Closest Canvas analogue is
`fill_in_multiple_blanks` (Classic) / `rich-fill-blank with selectable
choices` (New Quizzes "dropdown" variant), but our emitter currently
maps `fill_in_multiple_blanks` to `multianswer` (CLOZE) — see the
unsupported-types convention in CLAUDE.md. This file documents the
structure for future reference.
