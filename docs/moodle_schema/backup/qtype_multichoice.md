# `qtype_multichoice`

**Source:** `question/type/multichoice/backup/moodle2/backup_qtype_multichoice_plugin.class.php` (74 lines).
Class extends `backup_qtype_plugin`.

**Output:** `<plugin_qtype_multichoice_question>` subtree under each `<question qtype="multichoice">` in `questions.xml`.

## Tree

```
<plugin_qtype_multichoice_question>
  <answers>                              ← from add_question_question_answers (parent helper)
    <answer id>
      answertext, answerformat, fraction, feedback, feedbackformat
                  ↑ filled from question_answers.answer (alias)
  <multichoice id>
    layout, single, shuffleanswers,
    correctfeedback, correctfeedbackformat,
    partiallycorrectfeedback, partiallycorrectfeedbackformat,
    incorrectfeedback, incorrectfeedbackformat,
    answernumbering, shownumcorrect, showstandardinstruction
```

## Element → source mapping

### `<answer>` (shared, from `add_question_question_answers`)

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_answers.id` | |
| `<answertext>` | **`question_answers.answer`** ⚠️ | **alias** |
| `<answerformat>` | `question_answers.answerformat` | typically 1 (HTML) for multichoice |
| `<fraction>` | `question_answers.fraction` | NUMBER(12,7) — 1.0 for correct, 0.0 (or partial) for distractors. Negative = penalty. Apply `max_number(12, 7)`. |
| `<feedback>` | `question_answers.feedback` | per-choice feedback |
| `<feedbackformat>` | `question_answers.feedbackformat` | |

Source: `set_source_table('question_answers', ['question' => VAR_PARENTID], 'id ASC')`.

### `<multichoice>`

Source: `set_source_table('qtype_multichoice_options', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_multichoice_options.id` | |
| `<layout>` | `qtype_multichoice_options.layout` | int — 0 vertical, 1 horizontal |
| `<single>` | `qtype_multichoice_options.single` | bool — 1 = pick one (radio); 0 = pick many (checkbox) |
| `<shuffleanswers>` | `qtype_multichoice_options.shuffleanswers` | bool — overrides quiz-level setting if both are on |
| `<correctfeedback>` | `qtype_multichoice_options.correctfeedback` | shown when fully correct |
| `<correctfeedbackformat>` | same | |
| `<partiallycorrectfeedback>` | same | shown when partially correct (multi-answer only) |
| `<partiallycorrectfeedbackformat>` | same | |
| `<incorrectfeedback>` | same | |
| `<incorrectfeedbackformat>` | same | |
| `<answernumbering>` | `qtype_multichoice_options.answernumbering` | enum: `none`, `abc`, `ABCD`, `123`, `iii`, `IIII` |
| `<shownumcorrect>` | `qtype_multichoice_options.shownumcorrect` | bool — show "n out of m correct" |
| `<showstandardinstruction>` | `qtype_multichoice_options.showstandardinstruction` | bool — show "Select one:" / "Select all that apply:" prompt |

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<answer>` | `question_answers.answer` | `<answertext>` |

## File areas

None declared by this qtype — but the four feedback fields (`correctfeedback`, `partiallycorrectfeedback`, `incorrectfeedback`, plus per-answer `feedback`) are HTML and may carry `@@PLUGINFILE@@` references resolved through the parent `question` component's standard areas (handled by `backup_annotate_all_question_files` upstream).

## Scope

Everything is course content. New Quizzes "Choice" and "Multiple Answer" item types both render as `qtype_multichoice` with `<single>` set accordingly.
