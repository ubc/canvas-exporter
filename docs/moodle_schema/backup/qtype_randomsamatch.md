# `qtype_randomsamatch`

**Source:** `question/type/randomsamatch/backup/moodle2/backup_qtype_randomsamatch_plugin.class.php` (53 lines).
Class extends `backup_qtype_plugin`. "Random short-answer matching" —
at attempt time, Moodle pulls a handful of `qtype_shortanswer` questions
from a category and re-presents them as a matching exercise.

**Output:** `<plugin_qtype_randomsamatch_question>` subtree under each
`<question qtype="randomsamatch">` in `questions.xml`.

## Tree

```
<plugin_qtype_randomsamatch_question>
  <randomsamatch id>
    choose, subcats,
    correctfeedback, correctfeedbackformat,
    partiallycorrectfeedback, partiallycorrectfeedbackformat,
    incorrectfeedback, incorrectfeedbackformat,
    shownumcorrect
```

Notice: **no `<answers>` block, no `<matches>` block.** Unlike
`qtype_match`, randomsamatch carries no stored pairings — they're
chosen on the fly from the category each attempt. The backup tree
only persists the per-question option row; the source of left/right
pairs is the `qtype_shortanswer` questions discovered live by
`category` (the question's own `category` column on `question_versions`
→ `question_bank_entries`) and the `subcats` flag.

## Element → source mapping

### `<randomsamatch>`

Source: `set_source_table('qtype_randomsamatch_options', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_randomsamatch_options.id` | |
| `<choose>` | `qtype_randomsamatch_options.choose` | int — number of subquestions to pull (default 4) |
| `<subcats>` | `qtype_randomsamatch_options.subcats` | bool — include sub-categories when picking |
| `<correctfeedback>` | `qtype_randomsamatch_options.correctfeedback` | HTML |
| `<correctfeedbackformat>` | same | format enum |
| `<partiallycorrectfeedback>` | same | HTML |
| `<partiallycorrectfeedbackformat>` | same | |
| `<incorrectfeedback>` | same | HTML |
| `<incorrectfeedbackformat>` | same | |
| `<shownumcorrect>` | `qtype_randomsamatch_options.shownumcorrect` | bool |

## Source aliases

None. `add_question_question_answers` is **not** called — there are no
`question_answers` rows for this qtype.

## File areas

None declared. `backup_qtype_randomsamatch_plugin` does not override
`get_qtype_fileareas()`, so the abstract base returns `[]`. The three
feedback HTML fields can carry `@@PLUGINFILE@@` references, resolved
via the parent `question` component's standard file areas.

## Scope

Everything is course content. Crucially, the **subset of shortanswer
questions that randomsamatch will pull at attempt time is decided by
category lookup**, not by anything captured here — so a complete
backup needs to preserve the **whole question category** holding the
target shortanswer pool. If the target category is empty after restore,
randomsamatch fails at runtime ("not enough sub-questions").

We do **not** emit this qtype from Canvas; Canvas has no random-pull
shortanswer-matching shape. This file documents the structure for
future reference.
