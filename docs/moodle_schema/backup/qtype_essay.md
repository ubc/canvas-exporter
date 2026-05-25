# `qtype_essay`

**Source:** `question/type/essay/backup/moodle2/backup_qtype_essay_plugin.class.php` (79 lines).
Class extends `backup_qtype_plugin`.

**Output:** `<plugin_qtype_essay_question>` subtree under each `<question qtype="essay">` in `questions.xml`.

## Tree

```
<plugin_qtype_essay_question>
  <essay id>
    responseformat, responserequired, responsefieldlines,
    minwordlimit, maxwordlimit,
    attachments, attachmentsrequired,
    graderinfo, graderinfoformat,
    responsetemplate, responsetemplateformat,
    filetypeslist, maxbytes
```

Notice: **no `<answers>` block.** Essay has no machine-checkable answers
— grading is manual — so the parent `add_question_question_answers`
helper is not called.

## Element → source mapping

### `<essay>`

Source: `set_source_table('qtype_essay_options', ['questionid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `qtype_essay_options.id` | |
| `<responseformat>` | `qtype_essay_options.responseformat` | enum: `editor`, `editorfilepicker`, `plain`, `monospaced`, `noinline` |
| `<responserequired>` | `qtype_essay_options.responserequired` | bool — 1 = require online text |
| `<responsefieldlines>` | `qtype_essay_options.responsefieldlines` | int — number of input lines |
| `<minwordlimit>` | `qtype_essay_options.minwordlimit` | int — 0 = no minimum |
| `<maxwordlimit>` | `qtype_essay_options.maxwordlimit` | int — 0 = no maximum |
| `<attachments>` | `qtype_essay_options.attachments` | int — `-1` unlimited, `0` none, `n` max files |
| `<attachmentsrequired>` | `qtype_essay_options.attachmentsrequired` | int — minimum required attachments |
| `<graderinfo>` | `qtype_essay_options.graderinfo` | TEXT — instructions shown only to graders |
| `<graderinfoformat>` | `qtype_essay_options.graderinfoformat` | format enum |
| `<responsetemplate>` | `qtype_essay_options.responsetemplate` | TEXT — pre-fills the editor |
| `<responsetemplateformat>` | `qtype_essay_options.responsetemplateformat` | format enum |
| `<filetypeslist>` | `qtype_essay_options.filetypeslist` | comma-separated list of allowed extensions/groups |
| `<maxbytes>` | `qtype_essay_options.maxbytes` | int — per-file size limit |

## Source aliases

None.

## File areas

| Component | Area | Mapping name |
|---|---|---|
| `qtype_essay` | `graderinfo` | `question_created` |

Declared via `get_qtype_fileareas()`. The `graderinfo` field is HTML and
may carry `@@PLUGINFILE@@` references resolving to this area.

## Scope

Everything is course content. We use `qtype_essay` (with
`responseformat='editorfilepicker'` and `attachments=-1`) as the Moodle
target for Canvas `file_upload_question` and any New Quizzes
`file-upload` items that fall back to this type.
