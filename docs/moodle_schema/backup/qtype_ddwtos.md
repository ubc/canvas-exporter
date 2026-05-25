# `qtype_ddwtos`

**Source:** `question/type/ddwtos/backup/moodle2/backup_qtype_ddwtos_plugin.class.php` (75 lines).
Class extends `backup_qtype_plugin`. The name stands for "drag-drop
**w**ords-in**to**-**s**entences": authors write a passage with `[[1]]`,
`[[2]]`, … placeholders and students drag word fragments into them.

**Output:** `<plugin_qtype_ddwtos_question>` subtree under each
`<question qtype="ddwtos">` in `questions.xml`.

## Tree

```
<plugin_qtype_ddwtos_question>
  <answers>                              ← from add_question_question_answers (parent helper)
    <answer id>
      answertext, answerformat, fraction, feedback, feedbackformat
                  ↑ filled from question_answers.answer (alias)
  <ddwtos id>
    shuffleanswers,
    correctfeedback, correctfeedbackformat,
    partiallycorrectfeedback, partiallycorrectfeedbackformat,
    incorrectfeedback, incorrectfeedbackformat,
    shownumcorrect
```

The draggable word fragments are stored as `question_answers` rows —
each row is one drag, with `answertext` carrying the word and
`feedback` carrying an encoded `group:fraction` pair (per the upstream
ddwtos convention; the structure has no separate drags/drops tables).

## Element → source mapping

### `<answer>` (shared, from `add_question_question_answers`)

Source: `set_source_table('question_answers', ['question' => VAR_PARENTID], 'id ASC')`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_answers.id` | |
| `<answertext>` | **`question_answers.answer`** ⚠️ | **alias** — the drag word/fragment |
| `<answerformat>` | `question_answers.answerformat` | |
| `<fraction>` | `question_answers.fraction` | usually 0 for ddwtos; per-blank scoring is computed from placeholder index, not this column |
| `<feedback>` | `question_answers.feedback` | ddwtos encodes `group:infinite-flag` here, not per-answer feedback |
| `<feedbackformat>` | `question_answers.feedbackformat` | |

### `<ddwtos>`

Source: `set_source_table('question_ddwtos', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_ddwtos.id` | |
| `<shuffleanswers>` | `question_ddwtos.shuffleanswers` | bool |
| `<correctfeedback>` | `question_ddwtos.correctfeedback` | HTML |
| `<correctfeedbackformat>` | same | format enum |
| `<partiallycorrectfeedback>` | same | HTML |
| `<partiallycorrectfeedbackformat>` | same | |
| `<incorrectfeedback>` | same | HTML |
| `<incorrectfeedbackformat>` | same | |
| `<shownumcorrect>` | `question_ddwtos.shownumcorrect` | bool |

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<answer>` | `question_answers.answer` | `<answertext>` |

## File areas

| Component | Area | Mapping name |
|---|---|---|
| `qtype_ddwtos` | `correctfeedback` | `question_created` |
| `qtype_ddwtos` | `partiallycorrectfeedback` | `question_created` |
| `qtype_ddwtos` | `incorrectfeedback` | `question_created` |

Declared via `get_qtype_fileareas()`. No images on drags — fragments
are plain text — so there is no `dragimage`/`bgimage` equivalent.

## Scope

Everything is course content. `qtype_ddwtos` is **structurally very
close to `qtype_gapselect`** (same option fields, same use of
`question_answers` for the fragments) — the only difference is the
UI: ddwtos uses drag handles, gapselect uses `<select>` dropdowns.
Our emitter does not produce either form today; New Quizzes
`rich-fill-blank` (drag) is currently mapped to `shortanswer` for v1.
