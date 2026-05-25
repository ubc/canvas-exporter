# `qtype_calculatedmulti`

**Source:** `question/type/calculatedmulti/backup/moodle2/backup_qtype_calculatedmulti_plugin.class.php` (40 lines).
Class extends `backup_qtype_calculated_plugin` — the body is empty.
All structure, sources, aliases, and file areas are inherited verbatim
from `qtype_calculated`. The only difference is the wrapper name (the
abstract base uses `get_recommended_name()`, which is derived from the
concrete class's `$this->pluginname` — i.e. `'calculatedmulti'`).

**Output:** `<plugin_qtype_calculatedmulti_question>` subtree under each
`<question qtype="calculatedmulti">` in `questions.xml`.

## Tree

Identical to `qtype_calculated.md` with the wrapper renamed:

```
<plugin_qtype_calculatedmulti_question>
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

`calculatedmulti` is the multi-choice flavour of `calculated` — the
user picks from a list of expressions instead of typing a number — and
the `<calculated_option>.single` flag controls radio vs. checkbox just
like in `qtype_multichoice`.

## Element → source mapping

See `qtype_calculated.md`. Every `set_source_table()` and
`set_source_alias()` call lives on the inherited base class; the source
tables (`question_calculated`, `question_calculated_options`,
`question_dataset_definitions`, `question_dataset_items`,
`question_numerical_units`, `question_numerical_options`, and
`question_answers`) are the same across all three calculated variants
— they don't have per-qtype option tables.

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<answer>` (shared) | `question_answers.answer` | `<answertext>` |
| `<dataset_item>` | `question_dataset_items.itemnumber` | `<number>` |

## File areas

Inherited from `qtype_calculated` — **declared against the `qtype_calculated` component**, not `qtype_calculatedmulti`, because `backup_qtype_calculated_plugin::get_qtype_fileareas()` is not overridden:

| Component | Area | Mapping name |
|---|---|---|
| `qtype_calculated` | `instruction` | `question_created` |
| `qtype_calculated` | `correctfeedback` | `question_created` |
| `qtype_calculated` | `partiallycorrectfeedback` | `question_created` |
| `qtype_calculated` | `incorrectfeedback` | `question_created` |

⚠️ Because `backup_qtype_plugin::get_components_and_fileareas()` keys
the registration on the **concrete plugin name** (`qtype_calculatedmulti`)
but the inherited static method returns areas keyed under `qtype_calculated`,
restore code looks up files via the upstream `qtype_calculated`
component. This is upstream Moodle behaviour and not a bug we can fix.

## Scope

Like `qtype_calculated`, calculatedmulti is intentionally
**downgraded to `description`** in our emitter — see the convention
note in `../../CLAUDE.md`. We do not emit any of the structure above;
this file documents what we'd be emitting *if* we ever did.
