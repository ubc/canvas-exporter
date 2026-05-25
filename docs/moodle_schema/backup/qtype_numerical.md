# `qtype_numerical`

**Source:** `question/type/numerical/backup/moodle2/backup_qtype_numerical_plugin.class.php` (78 lines).
Class extends `backup_qtype_plugin`.

**Output:** `<plugin_qtype_numerical_question>` subtree under each `<question qtype="numerical">` in `questions.xml`.

## Tree

```
<plugin_qtype_numerical_question>
  <answers>                              ← from add_question_question_answers
    <answer id>
      answertext, answerformat, fraction, feedback, feedbackformat
                  ↑ filled from question_answers.answer (alias)
  <numerical_units>                      ← from add_question_numerical_units
    <numerical_unit id>
      multiplier, unit
  <numerical_options>                    ← from add_question_numerical_options
    <numerical_option id>
      showunits, unitsleft, unitgradingtype, unitpenalty
  <numerical_records>                    ← qtype-specific
    <numerical_record id>
      answer, tolerance
```

## Element → source mapping

### `<answer>` (shared)

| XML element | Source DB column |
|---|---|
| attribute `id` | `question_answers.id` |
| `<answertext>` | **`question_answers.answer`** ⚠️ alias — the numeric answer (as a string) |
| `<answerformat>` | `question_answers.answerformat` |
| `<fraction>` | `question_answers.fraction` |
| `<feedback>` | `question_answers.feedback` |
| `<feedbackformat>` | `question_answers.feedbackformat` |

Source: `set_source_table('question_answers', ['question' => VAR_PARENTID], 'id ASC')`.

### `<numerical_unit>` (shared)

Source: `set_source_table('question_numerical_units', ['question' => VAR_PARENTID], 'id ASC')`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `question_numerical_units.id` |
| `<multiplier>` | `question_numerical_units.multiplier` (e.g. `1` for m, `100` for cm) |
| `<unit>` | `question_numerical_units.unit` (the unit symbol) |

### `<numerical_option>` (shared)

Source: `set_source_table('question_numerical_options', ['question' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_numerical_options.id` | |
| `<showunits>` | `question_numerical_options.showunits` | enum — 0 text, 1 mc-radio, 2 mc-dropdown, 3 input |
| `<unitsleft>` | `question_numerical_options.unitsleft` | bool — unit before number |
| `<unitgradingtype>` | `question_numerical_options.unitgradingtype` | enum — 0 ignore, 1 fraction-of-question, 2 fraction-of-response |
| `<unitpenalty>` | `question_numerical_options.unitpenalty` | NUMBER — penalty applied if units wrong |

### `<numerical_record>`

Source: `set_source_table('question_numerical', ['question' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_numerical.id` | |
| `<answer>` | `question_numerical.answer` | id of the corresponding `<answer>` row |
| `<tolerance>` | `question_numerical.tolerance` | absolute or fractional tolerance (interpretation depends on Moodle config) |

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<answer>` (shared) | `question_answers.answer` | `<answertext>` |

## File areas

None declared.

## Scope

Everything is course content.
