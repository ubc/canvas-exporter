# `qtype_calculatedsimple`

**Source:** `question/type/calculatedsimple/backup/moodle2/backup_qtype_calculatedsimple_plugin.class.php` (40 lines).
Class extends `backup_qtype_calculated_plugin` — the body is empty.
Like `calculatedmulti`, this is a thin wrapper over the calculated
backup plugin. The only behavioural difference between the three
variants is the wrapper element name and how the question authoring UI
treats them; the persisted backup XML uses the same tables.

**Output:** `<plugin_qtype_calculatedsimple_question>` subtree under each
`<question qtype="calculatedsimple">` in `questions.xml`.

## Tree

Identical to `qtype_calculated.md` with the wrapper renamed:

```
<plugin_qtype_calculatedsimple_question>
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
          number, value                  ← number filled from itemnumber (alias)
  <calculated_records>
    <calculated_record id>
      answer, tolerance, tolerancetype,
      correctanswerlength, correctanswerformat
  <calculated_options>
    <calculated_option id>
      synchronize, single, shuffleanswers,
      correctfeedback, correctfeedbackformat,
      partiallycorrectfeedback, partiallycorrectfeedbackformat,
      incorrectfeedback, incorrectfeedbackformat,
      answernumbering, shownumcorrect
```

`calculatedsimple` is the "all in one form" authoring flavour — the
authoring UI generates and stores the dataset items locally without
the shared dataset machinery — but the backed-up shape is identical to
`calculated`.

## Element → source mapping

See `qtype_calculated.md`. Same source tables (`question_calculated`,
`question_calculated_options`, `question_dataset_definitions`,
`question_dataset_items`, `question_numerical_units`,
`question_numerical_options`, `question_answers`).

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<answer>` (shared) | `question_answers.answer` | `<answertext>` |
| `<dataset_item>` | `question_dataset_items.itemnumber` | `<number>` |

## File areas

Inherited from `qtype_calculated` — declared against the
`qtype_calculated` component (same caveat as `qtype_calculatedmulti`):

| Component | Area | Mapping name |
|---|---|---|
| `qtype_calculated` | `instruction` | `question_created` |
| `qtype_calculated` | `correctfeedback` | `question_created` |
| `qtype_calculated` | `partiallycorrectfeedback` | `question_created` |
| `qtype_calculated` | `incorrectfeedback` | `question_created` |

## Scope

Like `qtype_calculated`, calculatedsimple is intentionally
**downgraded to `description`** in our emitter — see the convention
note in `../../CLAUDE.md`. We do not emit any of the structure above;
this file documents what we'd be emitting *if* we ever did.
