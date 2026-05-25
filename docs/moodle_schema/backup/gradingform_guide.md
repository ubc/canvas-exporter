# `gradingform_guide` (marking guide)

**Source:** `grade/grading/form/guide/backup/moodle2/backup_gradingform_guide_plugin.class.php` (122 lines).
Class extends `backup_gradingform_plugin`.

**Output:** Two subtrees inside `grading.xml` (see `grading_xml.md`):

- `<plugin_gradingform_guide_definition>` — attached under each `<definition>` whose `<method>` is `guide`. Carries the marking guide template (criteria + reusable comment bank).
- `<plugin_gradingform_guide_instance>` — attached under each `<instance>` whose ancestor `<definition>`'s method is `guide`. Carries one grader's per-criterion score and remark.

## ⚠️ Element names are run-together (no underscore)

The marking guide plugin uses **run-together** names — `<guidecriteria>`,
`<guidecriterion>`, `<guidecomments>`, `<guidecomment>` — *not*
`<guide_criteria>` / `<guide_criterion>` etc. as one might assume from
the table names (`gradingform_guide_criteria`).

If you write `<guide_criteria>` / `<guide_criterion>`, Moodle silently
drops them and the assignment ends up with "Marking guide" selected as
its grading method but no criteria. Same failure mode as the rubric
trap, same diagnostic.

Compare with `gradingform_rubric.md` where the names *omit* the `rubric_`
prefix entirely (`<criteria>`, `<criterion>`). Two different
conventions in two sibling plugins — there's no rule, you have to look.

## Definition tree (`<plugin_gradingform_guide_definition>`)

```
<plugin_gradingform_guide_definition>
  <guidecriteria>                        ← run-together; NOT <guide_criteria>
    <guidecriterion id>                  ← run-together; NOT <guide_criterion>
      sortorder, shortname,
      description, descriptionformat,
      descriptionmarkers, descriptionmarkersformat,
      maxscore
  <guidecomments>                        ← reusable frequently-used comments
    <guidecomment id>
      sortorder, description, descriptionformat
```

### `<guidecriterion>` element → source mapping

Source: `set_source_table('gradingform_guide_criteria', ['definitionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `gradingform_guide_criteria.id` | |
| `<sortorder>` | `gradingform_guide_criteria.sortorder` | |
| `<shortname>` | `gradingform_guide_criteria.shortname` | display label (CHAR) |
| `<description>` | `gradingform_guide_criteria.description` | TEXT — visible to students |
| `<descriptionformat>` | `gradingform_guide_criteria.descriptionformat` | |
| `<descriptionmarkers>` | `gradingform_guide_criteria.descriptionmarkers` | TEXT — visible only to graders |
| `<descriptionmarkersformat>` | `gradingform_guide_criteria.descriptionmarkersformat` | |
| `<maxscore>` | `gradingform_guide_criteria.maxscore` | NUMBER(10,5) — apply `max_number(10, 5)` |

### `<guidecomment>` element → source mapping

Source: `set_source_table('gradingform_guide_comments', ['definitionid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `gradingform_guide_comments.id` |
| `<sortorder>` | `gradingform_guide_comments.sortorder` |
| `<description>` | `gradingform_guide_comments.description` (the saved comment text) |
| `<descriptionformat>` | `gradingform_guide_comments.descriptionformat` |

These are the "frequently used comments" the marker can quickly insert.
Optional — if the rubric author didn't define any, emit
`<guidecomments></guidecomments>` (the wrapper must still be present).

## Instance tree (`<plugin_gradingform_guide_instance>`)

```
<plugin_gradingform_guide_instance>
  <fillings>
    <filling id>
      criterionid, remark, remarkformat, score
```

### `<filling>` element → source mapping

Source: `set_source_table('gradingform_guide_fillings', ['instanceid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `gradingform_guide_fillings.id` |
| `<criterionid>` | `gradingform_guide_fillings.criterionid` |
| `<remark>` | `gradingform_guide_fillings.remark` (per-criterion grader comment) |
| `<remarkformat>` | `gradingform_guide_fillings.remarkformat` |
| `<score>` | `gradingform_guide_fillings.score` (NUMBER) |

We don't emit `<filling>` rows (student grading data).

## Source aliases

None.

## File areas

None declared. As with rubric, the source notes "one day when criterion
definition supports embedded files, they must be annotated here."

## Scope

| Element | We emit? |
|---|---|
| `<plugin_gradingform_guide_definition>` (and `<guidecriteria>`/`<guidecriterion>` + `<guidecomments>`/`<guidecomment>`) | ✅ yes — content (the marking guide the instructor authored) |
| `<plugin_gradingform_guide_instance>` (and `<fillings>`/`<filling>`) | ❌ no — per-student grading data |
