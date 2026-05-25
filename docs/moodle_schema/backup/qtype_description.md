# `qtype_description`

**Source:** *no backup plugin file exists*. The
`question/type/description/` directory has no `backup/` folder.

**Output:** No `<plugin_qtype_description_question>` subtree is emitted —
just the bare `<question qtype="description">` row from the shared
`backup_questions_structure_step` (see `questions_xml.md`).

## Why no qtype-specific structure

`qtype_description` is content-only. It has:

- No options table (no `qtype_description_options` row exists per question — its `db/install.xml` is essentially empty).
- No answers — the question is just a passage shown to the student.
- No grading — it contributes 0 to the quiz grade.

So there's nothing for a `backup_qtype_description_plugin` to declare.
Restore code falls back to the parent skeleton (`<question>` with
common fields only).

## Tree

```
<question qtype="description" id>        ← from shared questions_xml.md structure
  parent, name, questiontext, questiontextformat,
  generalfeedback, generalfeedbackformat,
  defaultmark,                            ← always 0 for description
  penalty,                                ← always 0 for description
  qtype="description",
  length,                                 ← always 0 for description (so it doesn't count toward question count)
  stamp, timecreated, timemodified, createdby, modifiedby
  <question_hints>                        ← typically empty
  <tags>                                  ← typically empty
```

There is **no** `<plugin_qtype_description_question>` wrapper. The
`<question>` element ends after its standard children plus the empty
`<question_hints>` and `<tags>` blocks.

## Where Canvas content lands

Everything Canvas needs to convey lives in the `<questiontext>` HTML on
the parent `<question>` row:

- New Quizzes `stimulus` items (case-based reading passages) — concatenated `title` + `instructions` + `body` so none of the three rich-text fields are dropped.
- New Quizzes `hot-spot`, `ordering`, `categorization`, `formula`, `file-upload`, and `BankEntry` items that don't have a 1:1 Moodle equivalent — rendered as `description` with explanatory text.

For all of the above, `<defaultmark>` and `<length>` must be `0` so the
quiz's `<sumgrades>` and per-page numbering stay correct.

## Source aliases

None.

## File areas

None declared by this qtype. Images embedded in `<questiontext>` resolve
through the parent `question` component's standard file area, handled by
`backup_annotate_all_question_files`.

## Scope

Everything is course content.
