# `mod_assign` subplugins (`assignsubmission_*` / `assignfeedback_*`)

> **See per-subplugin detail:** `assignsubmission_file.md`,
> `assignsubmission_onlinetext.md`, `assignfeedback_comments.md`,
> `assignfeedback_editpdf.md`, `assignfeedback_file.md`. This file is
> the family overview — the per-subplugin files go deeper on tree shape,
> source-table mapping, and file-area annotations.

Subplugins of `mod_assign` extend the `<submission>` and `<grade>`
elements in `assign.xml` with their own subtrees. Each ships its own
`backup_<subtype>_<name>_subplugin.class.php`, and is enabled per-assign
through `assign_plugin_config` (which we *do* emit at activity scope —
see `mod_assign.md`).

**Hook points (from `mod_assign/backup/moodle2/backup_assign_stepslib.php`):**

```php
$this->add_subplugin_structure('assignsubmission', $submission, true);  // hooks under each <submission>
$this->add_subplugin_structure('assignfeedback', $grade, true);          // hooks under each <grade>
```

So `assignsubmission_*` subtrees appear inside `<submission>` (which
itself only exists when `userinfo` is on). `assignfeedback_*` subtrees
appear inside `<grade>` (likewise).

**Wrapper naming:** `<plugin_assignsubmission_<name>_submission>` and
`<plugin_assignfeedback_<name>_grade>` (`get_recommended_name()`
output).

**Scope:** All of these subtrees only carry per-student data, so we
emit none of them today. We *do* configure which are enabled via
`<plugin_config>` rows in `assign.xml` — that's separate from these
subtrees.

---

## `assignsubmission_comments`

**Source:** `mod/assign/submission/comments/backup/moodle2/backup_assignsubmission_comments_subplugin.class.php` — **does not exist** (this subplugin has no backup file).

`assignsubmission_comments` is configuration-only. The "comments"
submission method is implemented through Moodle's core comments system,
which is backed up separately. Nothing for this subplugin to emit.

---

## `assignsubmission_file`

**Source:** `mod/assign/submission/file/backup/moodle2/backup_assignsubmission_file_subplugin.class.php` (66 lines).

### Tree

```
<plugin_assignsubmission_file_submission>
  <submission_file>
    numfiles, submission
```

### Element → source mapping

Source: `set_source_table('assignsubmission_file', ['submission' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| `<numfiles>` | `assignsubmission_file.numfiles` |
| `<submission>` | `assignsubmission_file.submission` |

### File areas

| Component | Area | itemid |
|---|---|---|
| `assignsubmission_file` | `submission_files` | `submission` (assignsubmission_file.submission, which equals assign_submission.id) |

The actual uploaded files. Itemid is the parent submission row id.

---

## `assignsubmission_onlinetext`

**Source:** `mod/assign/submission/onlinetext/backup/moodle2/backup_assignsubmission_onlinetext_subplugin.class.php` (66 lines).

### Tree

```
<plugin_assignsubmission_onlinetext_submission>
  <submission_onlinetext>
    onlinetext, onlineformat, submission
```

### Element → source mapping

Source: `set_source_table('assignsubmission_onlinetext', ['submission' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| `<onlinetext>` | `assignsubmission_onlinetext.onlinetext` (TEXT — the typed response) |
| `<onlineformat>` | `assignsubmission_onlinetext.onlineformat` |
| `<submission>` | `assignsubmission_onlinetext.submission` |

### File areas

| Component | Area | itemid |
|---|---|---|
| `assignsubmission_onlinetext` | `submissions_onlinetext` | `submission` |

Inline images / files embedded in the online-text response.

---

## `assignfeedback_comments`

**Source:** `mod/assign/feedback/comments/backup/moodle2/backup_assignfeedback_comments_subplugin.class.php` (67 lines).

### Tree

```
<plugin_assignfeedback_comments_grade>
  <feedback_comments>
    commenttext, commentformat, grade
```

### Element → source mapping

Source: `set_source_table('assignfeedback_comments', ['grade' => VAR_PARENTID])` — note: parent here is `assign_grades.id`, not `assign_submission.id`.

| XML element | Source DB column |
|---|---|
| `<commenttext>` | `assignfeedback_comments.commenttext` (TEXT) |
| `<commentformat>` | `assignfeedback_comments.commentformat` |
| `<grade>` | `assignfeedback_comments.grade` (assign_grades.id) |

### File areas

| Component | Area | itemid |
|---|---|---|
| `assignfeedback_comments` | `feedback` | `grade` |

---

## `assignfeedback_file`

**Source:** `mod/assign/feedback/file/backup/moodle2/backup_assignfeedback_file_subplugin.class.php` (59 lines).

### Tree

```
<plugin_assignfeedback_file_grade>
  <feedback_file>
    numfiles, grade
```

### Element → source mapping

Source: `set_source_table('assignfeedback_file', ['grade' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| `<numfiles>` | `assignfeedback_file.numfiles` |
| `<grade>` | `assignfeedback_file.grade` |

### File areas

| Component | Area | itemid |
|---|---|---|
| `assignfeedback_file` | `feedback_files` | `grade` |

---

## `assignfeedback_editpdf`

**Source:** `mod/assign/feedback/editpdf/backup/moodle2/backup_assignfeedback_editpdf_subplugin.class.php` (79 lines).

The most complex assign subplugin — three separate sub-trees plus three file areas. Used for inline PDF annotation feedback.

### Tree

```
<plugin_assignfeedback_editpdf_grade>
  <feedback_editpdf_files>
    gradeid                              ← from assign_grades, just for file annotation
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

### Element → source mappings

| Wrapper | Source SQL |
|---|---|
| `<feedback_editpdf_files>` | `SELECT id AS gradeid FROM {assign_grades} WHERE id = :gradeid` (used to anchor file annotations) |
| `<annotation>` | `set_source_table('assignfeedback_editpdf_annot', ['gradeid' => VAR_PARENTID])` |
| `<comment>` | `set_source_table('assignfeedback_editpdf_cmnt', ['gradeid' => VAR_PARENTID])` |
| `<pagerotation>` | `set_source_table('assignfeedback_editpdf_rot', ['gradeid' => VAR_PARENTID])` |

### File areas

| Component | Area | itemid | Notes |
|---|---|---|---|
| `assignfeedback_editpdf` | `final` (constant: `FINAL_PDF_FILEAREA`) | `gradeid` | the rendered final-feedback PDF |
| `assignfeedback_editpdf` | `pagerimagereadonly` (constant: `PAGE_IMAGE_READONLY_FILEAREA`) | `gradeid` | per-page raster images |
| `assignfeedback_editpdf` | `stamps` | `gradeid` | reusable annotation stamp images |

> "We only need to backup the files in the final pdf area, and the readonly page images - the others can be regenerated."

---

## `assignfeedback_offline`

**Source:** `mod/assign/feedback/offline/backup/moodle2/backup_assignfeedback_offline_subplugin.class.php` — **does not exist**.

`assignfeedback_offline` is the "download grading worksheet, upload feedback CSV" workflow. It has no per-student stored state — nothing to back up.

---

## What we emit

| Subplugin | Subtree |
|---|---|
| All `assignsubmission_*` and `assignfeedback_*` | ❌ none — student data only |

We *do* enable the standard set via `<plugin_config>` rows in `assign.xml` (see `mod_assign.md`'s `<plugin_config>` section). The subtrees defined here would only matter if we expanded scope to per-student submission/feedback data.
