# `qtype_ddimageortext`

**Source:** `question/type/ddimageortext/backup/moodle2/backup_qtype_ddimageortext_plugin.class.php` (106 lines).
Class extends `backup_qtype_plugin`.

**Output:** `<plugin_qtype_ddimageortext_question>` subtree under each
`<question qtype="ddimageortext">` in `questions.xml`. This is
"drag-and-drop onto image" — text or image fragments dragged onto
target zones laid out over a background image.

## Tree

```
<plugin_qtype_ddimageortext_question>
  <ddimageortext id>
    shuffleanswers,
    correctfeedback, correctfeedbackformat,
    partiallycorrectfeedback, partiallycorrectfeedbackformat,
    incorrectfeedback, incorrectfeedbackformat,
    shownumcorrect
  <drags>
    <drag id>
      no, draggroup, infinite, label
  <drops>
    <drop id>
      no, xleft, ytop, choice, label
```

Notice: **no `<answers>` block.** `add_question_question_answers` is
not called; this qtype carries no `question_answers` rows. Pairing
between drags and drops is encoded by the integer `no` columns on
drags and `choice` (= the matching `drag.no`) on drops.

## Element → source mapping

### `<ddimageortext>`

Source: `set_source_table('qtype_ddimageortext', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_ddimageortext.id` | |
| `<shuffleanswers>` | `qtype_ddimageortext.shuffleanswers` | bool |
| `<correctfeedback>` | `qtype_ddimageortext.correctfeedback` | HTML |
| `<correctfeedbackformat>` | same | format enum |
| `<partiallycorrectfeedback>` | same | HTML |
| `<partiallycorrectfeedbackformat>` | same | |
| `<incorrectfeedback>` | same | HTML |
| `<incorrectfeedbackformat>` | same | |
| `<shownumcorrect>` | `qtype_ddimageortext.shownumcorrect` | bool |

### `<drag>`

Source: `set_source_table('qtype_ddimageortext_drags', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_ddimageortext_drags.id` | |
| `<no>` | `qtype_ddimageortext_drags.no` | int — drag number; `drop.choice` references this |
| `<draggroup>` | `qtype_ddimageortext_drags.draggroup` | int — group id for "drags must match by group" |
| `<infinite>` | `qtype_ddimageortext_drags.infinite` | bool — drag can be reused |
| `<label>` | `qtype_ddimageortext_drags.label` | TEXT — alt label / text fragment |

The drag image itself isn't stored in the DB row — it's a file in the
`dragimage` filearea keyed on `qtype_ddimageortext_drags.id`.

### `<drop>`

Source: `set_source_table('qtype_ddimageortext_drops', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_ddimageortext_drops.id` | |
| `<no>` | `qtype_ddimageortext_drops.no` | int — drop slot number |
| `<xleft>` | `qtype_ddimageortext_drops.xleft` | int — px from the left edge of the background |
| `<ytop>` | `qtype_ddimageortext_drops.ytop` | int — px from the top edge |
| `<choice>` | `qtype_ddimageortext_drops.choice` | int — the `drag.no` that belongs in this drop |
| `<label>` | `qtype_ddimageortext_drops.label` | TEXT — alt label for the drop region |

## Source aliases

None.

## File areas

| Component | Area | Mapping name |
|---|---|---|
| `qtype_ddimageortext` | `correctfeedback` | `question_created` |
| `qtype_ddimageortext` | `partiallycorrectfeedback` | `question_created` |
| `qtype_ddimageortext` | `incorrectfeedback` | `question_created` |
| `qtype_ddimageortext` | `bgimage` | `question_created` |
| `qtype_ddimageortext` | `dragimage` | `qtype_ddimageortext_drags` |

Declared via `get_qtype_fileareas()`. The `bgimage` area holds the
background image (one per question). The `dragimage` area holds the
draggable images, keyed on `qtype_ddimageortext_drags.id` (so each
drag row picks up its own file by mapping name).

## Scope

Everything is course content. We do **not** currently emit this qtype
from Canvas — `qtype_ddimageortext` has no analogue in Canvas Classic
Quizzes or New Quizzes; the only NQ shape that could feasibly map here
is `hot-spot`, and we downgrade that to `description` (see CLAUDE.md
unsupported-types convention). This file documents the structure for
future reference.
