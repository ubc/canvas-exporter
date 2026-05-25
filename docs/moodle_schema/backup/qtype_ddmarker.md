# `qtype_ddmarker`

**Source:** `question/type/ddmarker/backup/moodle2/backup_qtype_ddmarker_plugin.class.php` (104 lines).
Class extends `backup_qtype_plugin`.

**Output:** `<plugin_qtype_ddmarker_question>` subtree under each
`<question qtype="ddmarker">` in `questions.xml`. This is the
"drag markers onto image" variant — students drag labelled markers onto
named regions (circles, rectangles, polygons) defined by pixel
coordinates over a background image.

## Tree

```
<plugin_qtype_ddmarker_question>
  <ddmarker id>
    shuffleanswers,
    correctfeedback, correctfeedbackformat,
    partiallycorrectfeedback, partiallycorrectfeedbackformat,
    incorrectfeedback, incorrectfeedbackformat,
    shownumcorrect, showmisplaced
  <drags>
    <drag id>
      no, infinite, label, noofdrags
  <drops>
    <drop id>
      no, shape, coords, choice
```

Notice: **no `<answers>` block.** Like `qtype_ddimageortext`, the
pairing between drags and drops is encoded by `drag.no` and
`drop.choice`, not `question_answers`.

## Element → source mapping

### `<ddmarker>`

Source: `set_source_table('qtype_ddmarker', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_ddmarker.id` | |
| `<shuffleanswers>` | `qtype_ddmarker.shuffleanswers` | bool |
| `<correctfeedback>` | `qtype_ddmarker.correctfeedback` | HTML |
| `<correctfeedbackformat>` | same | format enum |
| `<partiallycorrectfeedback>` | same | HTML |
| `<partiallycorrectfeedbackformat>` | same | |
| `<incorrectfeedback>` | same | HTML |
| `<incorrectfeedbackformat>` | same | |
| `<shownumcorrect>` | `qtype_ddmarker.shownumcorrect` | bool |
| `<showmisplaced>` | `qtype_ddmarker.showmisplaced` | bool — `ddmarker`-only: highlight misplaced markers |

`<showmisplaced>` is the only field that differs from `ddimageortext`
— `ddmarker` adds it to the option set.

### `<drag>`

Source: `set_source_table('qtype_ddmarker_drags', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_ddmarker_drags.id` | |
| `<no>` | `qtype_ddmarker_drags.no` | int — marker number; `drop.choice` references this |
| `<infinite>` | `qtype_ddmarker_drags.infinite` | bool — marker can be reused |
| `<label>` | `qtype_ddmarker_drags.label` | TEXT — visible label on the marker |
| `<noofdrags>` | `qtype_ddmarker_drags.noofdrags` | int — number of instances (ignored if `infinite=1`) |

Unlike `ddimageortext`, `ddmarker` drags carry **no draggable image**
(no `dragimage` filearea). Markers are rendered from `label` plus
client-side styling.

### `<drop>`

Source: `set_source_table('qtype_ddmarker_drops', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_ddmarker_drops.id` | |
| `<no>` | `qtype_ddmarker_drops.no` | int — drop region number |
| `<shape>` | `qtype_ddmarker_drops.shape` | CHAR(255) — `circle`, `rectangle`, or `polygon` |
| `<coords>` | `qtype_ddmarker_drops.coords` | TEXT — shape coordinates (semicolon-separated, format depends on `shape`) |
| `<choice>` | `qtype_ddmarker_drops.choice` | int — the `drag.no` that belongs in this region |

`ddmarker` has no `label` column on drops (unlike `ddimageortext`) —
the region is defined geometrically, not labelled.

## Source aliases

None.

## File areas

| Component | Area | Mapping name |
|---|---|---|
| `qtype_ddmarker` | `correctfeedback` | `question_created` |
| `qtype_ddmarker` | `partiallycorrectfeedback` | `question_created` |
| `qtype_ddmarker` | `incorrectfeedback` | `question_created` |
| `qtype_ddmarker` | `bgimage` | `question_created` |

Declared via `get_qtype_fileareas()`. Only the background image
(`bgimage`, one per question) carries files — markers are text-only,
so there is no `dragimage` area here.

## Scope

Everything is course content. We do **not** currently emit this qtype
from Canvas — there is no Canvas analogue; New Quizzes `hot-spot`
(the closest shape) is downgraded to `description`. This file
documents the structure for future reference.
