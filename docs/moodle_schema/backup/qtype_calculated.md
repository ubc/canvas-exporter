# `qtype_calculated`

**Source:** `question/type/calculated/backup/moodle2/backup_qtype_calculated_plugin.class.php` (108 lines).
Class extends `backup_qtype_plugin`. The same class is reused via
`$this->pluginname` for `calculatedsimple` and `calculatedmulti` extensions.

**Output:** `<plugin_qtype_calculated_question>` subtree under each `<question qtype="calculated">` in `questions.xml`.

## Tree

```
<plugin_qtype_calculated_question>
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
  <dataset_definitions>                  ← from add_question_datasets
    <dataset_definition id>
      category, name, type, options, itemcount
      <dataset_items>
        <dataset_item id>
          number, value                   ← number filled from itemnumber (alias)
  <calculated_records>                   ← qtype-specific
    <calculated_record id>
      answer, tolerance, tolerancetype,
      correctanswerlength, correctanswerformat
  <calculated_options>                   ← qtype-specific
    <calculated_option id>
      synchronize, single, shuffleanswers,
      correctfeedback, correctfeedbackformat,
      partiallycorrectfeedback, partiallycorrectfeedbackformat,
      incorrectfeedback, incorrectfeedbackformat,
      answernumbering, shownumcorrect
```

## Element → source mapping

### `<answer>` (shared)

| XML element | Source DB column |
|---|---|
| attribute `id` | `question_answers.id` |
| `<answertext>` | **`question_answers.answer`** ⚠️ alias — the formula (e.g. `{a}+{b}`) |
| `<answerformat>` | `question_answers.answerformat` |
| `<fraction>` | `question_answers.fraction` |
| `<feedback>` | `question_answers.feedback` |
| `<feedbackformat>` | `question_answers.feedbackformat` |

### `<numerical_unit>`, `<numerical_option>` (shared)

See `qtype_numerical.md` — same source tables and columns.

### `<dataset_definition>` (shared, calculated-only)

Source SQL:

```sql
SELECT qdd.*
  FROM {question_dataset_definitions} qdd
  JOIN {question_datasets} qd ON qd.datasetdefinition = qdd.id
 WHERE qd.question = ?
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `question_dataset_definitions.id` |
| `<category>` | `question_dataset_definitions.category` |
| `<name>` | `question_dataset_definitions.name` (the wildcard, e.g. `a`, `b`) |
| `<type>` | `question_dataset_definitions.type` |
| `<options>` | `question_dataset_definitions.options` |
| `<itemcount>` | `question_dataset_definitions.itemcount` |

### `<dataset_item>` (shared, calculated-only)

Source: `set_source_table('question_dataset_items', ['definition' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_dataset_items.id` | |
| `<number>` | **`question_dataset_items.itemnumber`** ⚠️ | **alias** — DB column is `itemnumber`; XML element is `<number>` |
| `<value>` | `question_dataset_items.value` | |

### `<calculated_record>`

Source: `set_source_table('question_calculated', ['question' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `question_calculated.id` |
| `<answer>` | `question_calculated.answer` (id of the matching `<answer>` row) |
| `<tolerance>` | `question_calculated.tolerance` |
| `<tolerancetype>` | `question_calculated.tolerancetype` |
| `<correctanswerlength>` | `question_calculated.correctanswerlength` |
| `<correctanswerformat>` | `question_calculated.correctanswerformat` |

### `<calculated_option>`

Source: `set_source_table('question_calculated_options', ['question' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `question_calculated_options.id` |
| `<synchronize>` | `question_calculated_options.synchronize` |
| `<single>` | `question_calculated_options.single` |
| `<shuffleanswers>` | `question_calculated_options.shuffleanswers` |
| `<correctfeedback>` and `*format` | same |
| `<partiallycorrectfeedback>` and `*format` | same |
| `<incorrectfeedback>` and `*format` | same |
| `<answernumbering>` | `question_calculated_options.answernumbering` |
| `<shownumcorrect>` | `question_calculated_options.shownumcorrect` |

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<answer>` (shared) | `question_answers.answer` | `<answertext>` |
| `<dataset_item>` | `question_dataset_items.itemnumber` | `<number>` |

## File areas

| Component | Area | Mapping name |
|---|---|---|
| `qtype_calculated` | `instruction` | `question_created` |
| `qtype_calculated` | `correctfeedback` | `question_created` |
| `qtype_calculated` | `partiallycorrectfeedback` | `question_created` |
| `qtype_calculated` | `incorrectfeedback` | `question_created` |

## Scope

Calculated questions ARE emitted by the Canvas Classic
``calculated_question`` path and the Canvas New Quizzes ``formula``
interaction. Both feed through ``emitters/moodle/qbank/calculated.py``,
which produces:

- One ``<answer>`` whose ``answertext`` is the formula in
  ``{var}`` notation (Canvas Classic uses ``a+b``; NQ uses ``2 + y``;
  both rewrite to ``{a}+{b}`` / ``2 + {y}``).
- One ``<dataset_definition>`` per declared wildcard. ``<type>=1``
  (private to the question), ``<category>=0``, ``<options>`` formatted
  as ``uniform:{min}:{max}:{decimals}``.
- One ``<dataset_item>`` per pre-materialised variant per wildcard,
  numbered 1..N. Item N of every dataset_definition lines up
  ("attempt N" pulls value N from each dataset).
- One ``<calculated_record>`` linking the answer to tolerance /
  precision / format. Canvas Classic's ``answer_tolerance`` and NQ's
  ``scoring_data.value.numeric`` both map here; ``margin_type=percent``
  uses ``tolerancetype=1`` (relative) with the value scaled by 100;
  everything else is ``tolerancetype=2`` (nominal / absolute).

Question-text wildcards: Canvas Classic uses ``[a]`` for inline
substitution placeholders; we rewrite to Moodle's ``{a}`` so the
question's body shows the variant value at attempt time. Only
declared variable names are rewritten — unrelated bracket usage
(``[1]`` in references, etc.) passes through unchanged.
