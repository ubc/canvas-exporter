# `assignfeedback_editpdf`

**Source:** `mod/assign/feedback/editpdf/backup/moodle2/backup_assignfeedback_editpdf_subplugin.class.php` (79 lines).
Class extends `backup_subplugin`. The most complex assign subplugin —
three separate child trees plus three file areas, used for inline PDF
annotation feedback.

**Plugin family / parent class:** `backup_subplugin`. Hooked under the
per-student `<grade>` element via
`add_subplugin_structure('assignfeedback', $grade, true)` in
`mod/assign/backup/moodle2/backup_assign_stepslib.php`.

**Output:** A subtree inside `assign.xml`:

- `<plugin_assignfeedback_editpdf_grade>` — attached under each
  `<grade>` row. Wraps four parallel siblings: a stub for file
  anchoring, the annotation set, the comment set, and the page rotation
  set.

> ℹ️ **No `_assignment` hook in v4.5.11.** The `enabled` flag for the
> editpdf method travels as a row in `<plugin_config>` inside `<assign>`
> (see `mod_assign.md`). The stepslib only hooks the feedback side.

## Tree

```
<plugin_assignfeedback_editpdf_grade>
  <feedback_editpdf_files>
    gradeid                                ← stub row; just for file annotation anchor
  <feedback_editpdf_annotations>
    <annotation>
      gradeid, pageno, type, x, y, endx, endy, colour, path, draft
  <feedback_editpdf_comments>
    <comment>
      gradeid, pageno, x, y, width, rawtext, colour, draft
  <feedback_editpdf_rotation>
    <pagerotation>
      gradeid, pageno, pathnamehash, isrotated, degree
```

Note that the wrapper-row pattern flips between the three branches:

- `<feedback_editpdf_files>` is a **single row** holding only `gradeid`
  (no `<file>` inner element) — it exists solely as a container that the
  file-area annotation hangs off (see file areas below).
- `<feedback_editpdf_annotations>` / `<feedback_editpdf_comments>` /
  `<feedback_editpdf_rotation>` are standard parent-of-many wrappers
  whose inner item element is `<annotation>` / `<comment>` /
  `<pagerotation>` respectively.

⚠️ **The element names are flat** (`feedback_editpdf_*`, with underscores
preserved verbatim). The inner item element names drop the prefix
(`<annotation>` not `<editpdf_annotation>`, `<comment>` not
`<editpdf_comment>`, `<pagerotation>` not `<editpdf_pagerotation>`). The
inner `<comment>` shares its tag with `qbank_comment`'s element name —
they're disambiguated by their wrapper, not the tag itself.

## `<feedback_editpdf_files>` element → source mapping

Source SQL:

```sql
SELECT id AS gradeid FROM {assign_grades} WHERE id = :gradeid
```

with `gradeid => VAR_PARENTID`. The single column emitted is `<gradeid>`.
The row exists purely so file annotations have something to hang off
(see file areas below).

## `<annotation>` element → source mapping

Source: `set_source_table('assignfeedback_editpdf_annot', ['gradeid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| `<gradeid>` | `assignfeedback_editpdf_annot.gradeid` |
| `<pageno>` | `assignfeedback_editpdf_annot.pageno` |
| `<type>` | `assignfeedback_editpdf_annot.type` (`pen` / `line` / `rectangle` / `oval` / `highlight` / `stamp`) |
| `<x>`, `<y>`, `<endx>`, `<endy>` | annotation start/end coordinates |
| `<colour>` | annotation colour (`white` / `yellow` / `red` / `green` / `blue` / `black`) |
| `<path>` | pen-stroke path (for `pen`/`line` types) |
| `<draft>` | bool — whether the annotation is still a working draft |

## `<comment>` element → source mapping

Source: `set_source_table('assignfeedback_editpdf_cmnt', ['gradeid' => VAR_PARENTID])`.
**Note the table name is truncated: `_cmnt`, not `_comment`** — Moodle
table-name length limits.

| XML element | Source DB column |
|---|---|
| `<gradeid>` | `assignfeedback_editpdf_cmnt.gradeid` |
| `<pageno>` | `assignfeedback_editpdf_cmnt.pageno` |
| `<x>`, `<y>`, `<width>` | comment position + width |
| `<rawtext>` | `assignfeedback_editpdf_cmnt.rawtext` (the inline comment text) |
| `<colour>` | comment colour |
| `<draft>` | bool |

## `<pagerotation>` element → source mapping

Source: `set_source_table('assignfeedback_editpdf_rot', ['gradeid' => VAR_PARENTID])`.
**Table name is `_rot` not `_rotation`.**

| XML element | Source DB column |
|---|---|
| `<gradeid>` | `assignfeedback_editpdf_rot.gradeid` |
| `<pageno>` | `assignfeedback_editpdf_rot.pageno` |
| `<pathnamehash>` | hash referencing the rendered page image |
| `<isrotated>` | bool |
| `<degree>` | rotation in degrees |

## Source aliases

None — but watch the **truncated table names** (`_cmnt`, `_rot`,
`_annot`) when cross-referencing the install.xml or writing fixtures.

## File areas

All three annotations are attached to **`<feedback_editpdf_files>`** (not
to the per-row inner elements), with `itemid = 'gradeid'`:

| Component | Area | itemid | Notes |
|---|---|---|---|
| `assignfeedback_editpdf` | `final` (constant: `\assignfeedback_editpdf\document_services::FINAL_PDF_FILEAREA`) | `gradeid` | the rendered final-feedback PDF the student downloads |
| `assignfeedback_editpdf` | `pagerimagereadonly` (constant: `\assignfeedback_editpdf\document_services::PAGE_IMAGE_READONLY_FILEAREA`) | `gradeid` | per-page raster images of the original submission, used as canvas for annotations |
| `assignfeedback_editpdf` | `stamps` | `gradeid` | reusable annotation stamp images |

Source comment: "We only need to backup the files in the final pdf area,
and the readonly page images — the others can be regenerated." The
in-progress page-image cache, generated stamps, and intermediate state
are **not** backed up — restore re-renders them from the original
submission PDFs.

## ID annotations

None.

## Scope

| Element | We emit? |
|---|---|
| `<plugin_assignfeedback_editpdf_grade>` wrapper | ✅ empty wrapper — the backup framework iterates registered feedback subplugins for every `<grade>` we write |
| All four inner subtrees | ❌ no — per-student annotation data |
| All three file areas | ❌ no |

Pre-enrolment exports have no PDF annotations to round-trip. The
`enabled` flag for the editpdf method (whether instructors *can* use
inline PDF annotation on this assignment) is one `<plugin_config>` row
in `<assign>`.
