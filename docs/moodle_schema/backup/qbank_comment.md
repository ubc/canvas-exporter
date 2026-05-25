# `qbank_comment`

**Source:** `question/bank/comment/backup/moodle2/backup_qbank_comment_plugin.class.php` (66 lines).
Class extends `backup_qbank_plugin` (the empty abstract base in
`backup/moodle2/backup_qbank_plugin.class.php`).

**Plugin family / parent class:** `backup_qbank_plugin` → `backup_plugin`.
Question-bank cross-cutting plugin, hooked at the question level via
`add_plugin_structure('qbank', $question, true)` in the shared
`backup_questions_structure_step` (see `questions_xml.md`).

**Output:** A single subtree inside `questions.xml`:

- `<plugin_qbank_comment_question>` — attached under each `<question>`.
  Carries per-question comment threads (entries in the core `mdl_comments`
  table that are tagged `component = 'qbank_comment'`, `commentarea = 'question'`).

## Tree

```
<plugin_qbank_comment_question>
  <comments>
    <comment id>
      component, commentarea, itemid, contextid,
      content, format, userid, timecreated
```

## `<comment>` element → source mapping

Source SQL — pulls from the core `comments` table filtered to `qbank_comment` / `question` area:

```sql
SELECT c.*
  FROM {comments} c
 WHERE c.contextid = :contextid
   AND c.component = 'qbank_comment'
   AND c.commentarea = 'question'
   AND c.itemid = :itemid
```

⚠️ **`contextid` is hardcoded to `context_system::instance()->id`** in
`backup_helper::is_sqlparam(...)` — qbank comments live in system
context, *not* the question's own context. The `:itemid` is the question
id (from `VAR_PARENTID`).

| XML element | Source DB column |
|---|---|
| attribute `id` | `comments.id` |
| `<component>` | `comments.component` (always `'qbank_comment'`) |
| `<commentarea>` | `comments.commentarea` (always `'question'`) |
| `<itemid>` | `comments.itemid` (the question id) |
| `<contextid>` | `comments.contextid` (always system context) |
| `<content>` | `comments.content` |
| `<format>` | `comments.format` |
| `<userid>` | `comments.userid` |
| `<timecreated>` | `comments.timecreated` |

## Source aliases

None.

## File areas

None declared.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<comment>` | `user` | `userid` |

Restores need a remapped userid; the annotation registers the original
userid so the restore-side resolver can rewrite it.

## Scope

| Element | We emit? |
|---|---|
| `<plugin_qbank_comment_question>` wrapper | ✅ empty wrapper — the backup framework iterates registered qbank plugins for every question we write |
| `<comments>` / `<comment>` rows | ❌ no — Canvas has no per-question instructor comment thread analogue |

If we ever need to round-trip Canvas question-bank annotations, the
`<comment>` rows are where they'd go — but note the system-context
constraint above.
