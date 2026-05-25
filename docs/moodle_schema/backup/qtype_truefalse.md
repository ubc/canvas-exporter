# `qtype_truefalse`

**Source:** `question/type/truefalse/backup/moodle2/backup_qtype_truefalse_plugin.class.php` (69 lines).
Class extends `backup_qtype_plugin` (the parent class — *not* `extrafields`).

**Output:** `<plugin_qtype_truefalse_question>` subtree under each `<question qtype="truefalse">` in `questions.xml`.

## Tree

```
<plugin_qtype_truefalse_question>
  <answers>                              ← from add_question_question_answers (parent helper)
    <answer id>
      answertext, answerformat, fraction, feedback, feedbackformat
                  ↑ filled from question_answers.answer (alias)
  <truefalse id>
    trueanswer, falseanswer, showstandardinstruction
```

The `<answers>` block carries exactly two rows: one for "True" and one
for "False", each with a `<fraction>` (1.0 for the correct one, 0.0 for
the other) and optional `<feedback>`.

## Element → source mapping

### `<answer>` (shared, from `add_question_question_answers`)

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_answers.id` | |
| `<answertext>` | **`question_answers.answer`** ⚠️ | **alias** — DB column is `answer`; XML element is `<answertext>` |
| `<answerformat>` | `question_answers.answerformat` | usually 0 (plain) for true/false |
| `<fraction>` | `question_answers.fraction` | NUMBER(12,7); 1.0 for the right answer, 0.0 for the wrong |
| `<feedback>` | `question_answers.feedback` | shown after the answer is selected |
| `<feedbackformat>` | `question_answers.feedbackformat` | |

Source: `set_source_table('question_answers', ['question' => VAR_PARENTID], 'id ASC')`.

### `<truefalse>`

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_truefalse.id` | |
| `<trueanswer>` | `question_truefalse.trueanswer` | id of the `<answer>` row that represents True |
| `<falseanswer>` | `question_truefalse.falseanswer` | id of the `<answer>` row that represents False |
| `<showstandardinstruction>` | `question_truefalse.showstandardinstruction` | bool — show "Select one:" prompt |

Source: `set_source_table('question_truefalse', ['question' => VAR_PARENTID])`.

## Source aliases

Inherited from the parent helper:

| Where | DB column | XML element |
|---|---|---|
| `<answer>` | `question_answers.answer` | `<answertext>` |

## File areas

None declared — true/false answers don't carry images beyond what the
parent `<question>` already covers.

## Scope

Everything is course content.
