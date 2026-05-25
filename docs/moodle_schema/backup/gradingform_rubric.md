# `gradingform_rubric`

**Source:** `grade/grading/form/rubric/backup/moodle2/backup_gradingform_rubric_plugin.class.php` (124 lines).
Class extends `backup_gradingform_plugin` (an empty abstract base in
`backup/moodle2/backup_gradingform_plugin.class.php`).

**Output:** Two subtrees inside `grading.xml` (see `grading_xml.md`):

- `<plugin_gradingform_rubric_definition>` — attached under each `<definition>` whose `<method>` is `rubric`. Carries the rubric template (criteria + their level scales).
- `<plugin_gradingform_rubric_instance>` — attached under each `<instance>` whose ancestor `<definition>`'s method is `rubric`. Carries one grader's selection for one student (which level was chosen for each criterion, plus per-criterion remarks).

The two structures are independent — the plugin calls
`get_plugin_element(null, '../../method', 'rubric')` for the definition
side and `'../../../../method'` for the instance side, each with its own
XPath relative to where it gets attached.

## ⚠️ The element-name trap that just bit us

These element names are **not** prefixed with the plugin name. The
`<plugin_gradingform_rubric_definition>` wrapper is built from
`get_recommended_name()` (which adds the prefix), but **the children
inside it are plain `<criteria>`, `<criterion>`, `<levels>`, `<level>`,
`<fillings>`, `<filling>`** — no `rubric_` prefix.

If you write `<rubric_criteria>` / `<rubric_criterion>`, Moodle silently
drops them and the assignment ends up with "Rubric" selected as its
grading method but **no criteria**, leaving the gradebook unable to
score submissions. Tests can't catch this without restoring into a real
Moodle instance.

This is the kind of gotcha `install.xml` cannot tell you about: the
table is `gradingform_rubric_criteria` (with the `_` and the prefix),
but the **XML element name is `<criteria>`**. Source aliases aren't
involved — it's just the literal first arg to `new
backup_nested_element('criteria', …)` that wins.

## Definition tree (`<plugin_gradingform_rubric_definition>`)

```
<plugin_gradingform_rubric_definition>
  <criteria>                             ← NOT <rubric_criteria>
    <criterion id>                       ← NOT <rubric_criterion>
      sortorder, description, descriptionformat
      <levels>
        <level id>
          score, definition, definitionformat
```

### `<criterion>` element → source mapping

Source: `set_source_table('gradingform_rubric_criteria', ['definitionid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `gradingform_rubric_criteria.id` |
| `<sortorder>` | `gradingform_rubric_criteria.sortorder` |
| `<description>` | `gradingform_rubric_criteria.description` (TEXT — what the criterion measures) |
| `<descriptionformat>` | `gradingform_rubric_criteria.descriptionformat` |

### `<level>` element → source mapping

Source: `set_source_table('gradingform_rubric_levels', ['criterionid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `gradingform_rubric_levels.id` |
| `<score>` | `gradingform_rubric_levels.score` (NUMBER — the points for this level) |
| `<definition>` | `gradingform_rubric_levels.definition` (TEXT — what this level looks like) |
| `<definitionformat>` | `gradingform_rubric_levels.definitionformat` |

## Instance tree (`<plugin_gradingform_rubric_instance>`)

```
<plugin_gradingform_rubric_instance>
  <fillings>
    <filling id>
      criterionid, levelid, remark, remarkformat
```

### `<filling>` element → source mapping

Source SQL (with cross-join validation that the criterion belongs to the same definition):

```sql
SELECT rf.*
  FROM {gradingform_rubric_fillings} rf
  JOIN {grading_instances} gi ON gi.id = rf.instanceid
  JOIN {gradingform_rubric_criteria} rc
       ON rc.id = rf.criterionid AND gi.definitionid = rc.definitionid
 WHERE rf.instanceid = :instanceid
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `gradingform_rubric_fillings.id` |
| `<criterionid>` | `gradingform_rubric_fillings.criterionid` |
| `<levelid>` | `gradingform_rubric_fillings.levelid` |
| `<remark>` | `gradingform_rubric_fillings.remark` (per-criterion grader comment) |
| `<remarkformat>` | `gradingform_rubric_fillings.remarkformat` |

We don't emit `<filling>` rows (student grading data).

## Source aliases

None.

## File areas

None declared. The source explicitly notes "no need to annotate ids or
files yet (one day when criterion definition supports embedded files,
they must be annotated here)" — so HTML in `<description>` /
`<definition>` shouldn't carry `@@PLUGINFILE@@` references in current
Moodle.

## Scope

| Element | We emit? |
|---|---|
| `<plugin_gradingform_rubric_definition>` (and the `<criteria>`/`<criterion>`/`<levels>`/`<level>` template) | ✅ yes — content (this is the rubric the instructor authored) |
| `<plugin_gradingform_rubric_instance>` (and `<fillings>`/`<filling>`) | ❌ no — per-student grading data |
