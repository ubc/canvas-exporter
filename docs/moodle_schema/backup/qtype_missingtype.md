# `qtype_missingtype`

**Source:** *no backup plugin file exists*. The
`question/type/missingtype/` directory has no `backup/` folder at all
— the qtype ships `questiontype.php`, `question.php`, `renderer.php`,
`lang/`, `pix/`, and `tests/`, but nothing under `backup/moodle2/`.

**Output:** Nothing is ever emitted for this qtype. A
`<plugin_qtype_missingtype_question>` wrapper does not exist in any
backup file we'd write, and `qtype='missingtype'` should never appear
on a `<question>` row in a backup we produce.

## What `qtype_missingtype` is for

It's a **runtime placeholder** Moodle shows on the question editing /
preview screen when it tries to render a question whose original qtype
plugin **isn't installed on the current site**. For example: a backup
imported from a site that had a third-party `qtype_xyz` installed,
restored onto a site that doesn't, leaves those questions stranded —
Moodle marks them `qtype='missingtype'` (post-restore) so the editor
can display "Missing question type: xyz, restore the plugin to see it"
instead of crashing.

There is no `qtype_missingtype` options table, no answers, no carrier
of data — it has no schema of its own beyond the bare `question` row.
That row already has `questiontext`, `name`, `defaultmark`, etc., from
the parent skeleton.

## Why no backup plugin file

A backup plugin declares the qtype-specific subtree to emit when a
question is being **written out**. Since `qtype_missingtype` is purely
a fallback indicator created during **restore** (when the real qtype
plugin is missing), there's nothing to write out — the question would
have been authored as some other qtype, and any backup we produce
should faithfully use that original qtype's name on the `<question>`
row.

If, hypothetically, a site did contain `qtype='missingtype'` rows and
backed them up, the backup engine would simply emit the parent
`<question>` skeleton (per `questions_xml.md`) with no plugin
subtree, and restore would land them as missing-type again on the
target site.

## Tree

If it ever appears in a backup (in practice: only on a site that
already had unresolved missing-type rows), it looks like
`qtype_description`:

```
<question qtype="missingtype" id>        ← from shared questions_xml.md structure
  parent, name, questiontext, questiontextformat,
  generalfeedback, generalfeedbackformat,
  defaultmark, penalty,
  qtype="missingtype",
  length, stamp, timecreated, timemodified, createdby, modifiedby
  <question_hints>
  <tags>
```

There is **no** `<plugin_qtype_missingtype_question>` wrapper.

## Source aliases

None.

## File areas

None.

## Scope

We never produce `qtype='missingtype'` rows ourselves — every
Canvas-sourced question lands as a real, supported Moodle qtype
(`multichoice`, `truefalse`, `essay`, `match`, `numerical`,
`shortanswer`, `multianswer`, or `description` for downgrades). This
file exists only to document that a missing backup plugin file here
is intentional, not an upstream omission.
