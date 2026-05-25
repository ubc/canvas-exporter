# `qtype_ordering`

**Source:** `question/type/ordering/backup/moodle2/backup_qtype_ordering_plugin.class.php` (61 lines).
Class extends `backup_qtype_plugin`. `qtype_ordering` was a popular
third-party plugin (2013, Gordon Bateson) **promoted into Moodle core
in 4.5**. Pin restore-side lookups to `v4.5.11` — older Moodle releases
don't ship it.

**Output:** `<plugin_qtype_ordering_question>` subtree under each
`<question qtype="ordering">` in `questions.xml`.

## Tree

```
<plugin_qtype_ordering_question>
  <answers>                              ← from add_question_question_answers (parent helper)
    <answer id>
      answertext, answerformat, fraction, feedback, feedbackformat
                  ↑ filled from question_answers.answer (alias)
  <ordering id>
    layouttype, selecttype, selectcount,
    gradingtype, showgrading, numberingstyle,
    correctfeedback, correctfeedbackformat,
    incorrectfeedback, incorrectfeedbackformat,
    partiallycorrectfeedback, partiallycorrectfeedbackformat,
    shownumcorrect
```

The orderable items are stored as `question_answers` rows in the
**author-intended order** — `fraction` typically carries the sort key
(positive integers), and the renderer shuffles them at attempt time.

## Element → source mapping

### `<answer>` (shared, from `add_question_question_answers`)

Source: `set_source_table('question_answers', ['question' => VAR_PARENTID], 'id ASC')`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `question_answers.id` | |
| `<answertext>` | **`question_answers.answer`** ⚠️ | **alias** — the orderable item text |
| `<answerformat>` | `question_answers.answerformat` | |
| `<fraction>` | `question_answers.fraction` | NUMBER(12,7) — encodes the correct position (sort key) |
| `<feedback>` | `question_answers.feedback` | per-item feedback |
| `<feedbackformat>` | `question_answers.feedbackformat` | |

### `<ordering>`

Source: `set_source_table('qtype_ordering_options', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_ordering_options.id` | |
| `<layouttype>` | `qtype_ordering_options.layouttype` | int — 0 vertical, 1 horizontal |
| `<selecttype>` | `qtype_ordering_options.selecttype` | int — `0` all items, `1` random subset, `2` contiguous subset |
| `<selectcount>` | `qtype_ordering_options.selectcount` | int — number of items to select (when `selecttype != 0`) |
| `<gradingtype>` | `qtype_ordering_options.gradingtype` | int — one of the `GRADING_*` constants (absolute / relative / etc.) |
| `<showgrading>` | `qtype_ordering_options.showgrading` | bool — show per-item grade calc to the student |
| `<numberingstyle>` | `qtype_ordering_options.numberingstyle` | CHAR(10) — `none`, `abc`, `ABCD`, `123`, `iii`, `IIII` |
| `<correctfeedback>` | `qtype_ordering_options.correctfeedback` | HTML |
| `<correctfeedbackformat>` | same | format enum |
| `<incorrectfeedback>` | same | HTML |
| `<incorrectfeedbackformat>` | same | |
| `<partiallycorrectfeedback>` | same | HTML |
| `<partiallycorrectfeedbackformat>` | same | |
| `<shownumcorrect>` | `qtype_ordering_options.shownumcorrect` | bool |

⚠️ The element order in `<ordering>` is `correctfeedback`,
`incorrectfeedback`, `partiallycorrectfeedback` (not the usual
correct → partial → incorrect order). This matches the field array in
the source PHP and must be preserved for byte-identical re-runs.

## Source aliases

| Where | DB column | XML element |
|---|---|---|
| `<answer>` | `question_answers.answer` | `<answertext>` |

## File areas

None declared by this qtype — `get_qtype_fileareas()` is not
overridden on `backup_qtype_ordering_plugin`, so the abstract base
returns `[]`. The three feedback HTML fields can still carry
`@@PLUGINFILE@@` references, resolved through the parent `question`
component's standard areas via `backup_annotate_all_question_files`.

## Scope

Everything is course content. **We emit `qtype_ordering` for Canvas
New Quizzes `ordering` items.** Each NQ `interaction_data.choices`
entry referenced from `scoring_data.value` becomes one `<answer>` whose
`answertext` is the item's `item_body` and `fraction` is the 1-based
position in the correct order. The `<ordering>` options block pins
`gradingtype=-1` (GRADING_ALL_OR_NOTHING) so Moodle matches NQ's
`DeepEquals` scoring — the student must reproduce the full order to
score. Author-supplied `top_label` / `bottom_label` strings have no
direct slot in `qtype_ordering`; we append them to the stem so
direction is preserved.

Caveat: an older Moodle target (pre-4.5) doesn't carry the qtype.
Re-exporting against such a target would require a fallback (e.g. to
`match` with positions × items, which we used pre-#60-followups).
