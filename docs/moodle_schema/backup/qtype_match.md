# `qtype_match`

**Source:** `question/type/match/backup/moodle2/backup_qtype_match_plugin.class.php` (86 lines).
Class extends `backup_qtype_plugin`.

**Output:** `<plugin_qtype_match_question>` subtree under each `<question qtype="match">` in `questions.xml`.

## Tree

```
<plugin_qtype_match_question>
  <matchoptions id>                      ← per-question options
    shuffleanswers,
    correctfeedback, correctfeedbackformat,
    partiallycorrectfeedback, partiallycorrectfeedbackformat,
    incorrectfeedback, incorrectfeedbackformat,
    shownumcorrect
  <matches>
    <match id>                           ← one row per left/right pair
      questiontext, questiontextformat, answertext
```

Notice: **no `<answers>` block.** Match doesn't use `question_answers` —
the pairing data lives in `qtype_match_subquestions` instead.

## Element → source mapping

### `<matchoptions>`

Source: `set_source_table('qtype_match_options', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_match_options.id` | |
| `<shuffleanswers>` | `qtype_match_options.shuffleanswers` | bool |
| `<correctfeedback>` | `qtype_match_options.correctfeedback` | |
| `<correctfeedbackformat>` | same | |
| `<partiallycorrectfeedback>` | same | |
| `<partiallycorrectfeedbackformat>` | same | |
| `<incorrectfeedback>` | same | |
| `<incorrectfeedbackformat>` | same | |
| `<shownumcorrect>` | `qtype_match_options.shownumcorrect` | bool |

### `<match>`

Source: `set_source_table('qtype_match_subquestions', ['questionid' => VAR_PARENTID], 'id ASC')`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_match_subquestions.id` | |
| `<questiontext>` | `qtype_match_subquestions.questiontext` | the **left-side** prompt (HTML) |
| `<questiontextformat>` | `qtype_match_subquestions.questiontextformat` | usually 1 (HTML) |
| `<answertext>` | **`qtype_match_subquestions.answertext`** | the **right-side** match (CHAR(255), no format) |

⚠️ **`answertext` is hard-capped at 255 chars** by the schema, but New
Quizzes ships rich HTML on the right side. Our renderer
(`qbank/mapping.py::_render_match`) emits a `log.warning` whenever an
actual clip occurs — see the "Clip-and-warn pattern" note in
`../README.md`.

## Source aliases

None. `<answertext>` here is the *literal column name*; this is **not**
the `question_answers.answer` → `<answertext>` alias from the parent
helper (because match doesn't use that helper).

## File areas

| Component | Area | Mapping name |
|---|---|---|
| `qtype_match` | `subquestion` | `qtype_match_subquestions` |

Declared via `get_qtype_fileareas()`. The `<questiontext>` left-side
HTML can carry `@@PLUGINFILE@@` references into the `subquestion` area
keyed on `qtype_match_subquestions.id`.

## Scope

Everything is course content.
