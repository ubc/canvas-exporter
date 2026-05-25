# `qbank_*` subplugins (question bank plugins)

> **See per-subplugin detail:** `qbank_comment.md`, `qbank_customfields.md`.
> This file is the family overview; the per-plugin files include the
> tree, source mapping, file areas, and id annotations.

Plugins of type `qbank` extend the `<question>` element inside
`questions.xml` with their own subtrees. They're hooked at the question
level, *not* at the qtype level — so a single `<question>` can carry
both its `<plugin_qtype_<qt>_question>` (the qtype's content) AND
zero-or-more `<plugin_qbank_<x>_question>` (qbank cross-cutting data).

**Hook point (from `backup/moodle2/backup_stepslib.php` →
`backup_questions_structure_step`):**

```php
$this->add_plugin_structure('qbank', $question, true);  // multiple allowed
```

**Wrapper naming:** `<plugin_qbank_<name>_question>`.

## Coverage at v4.5.11

Of the ~17 qbank plugins shipped with Moodle 4.5, **only two have
backup files** (i.e., extra data to round-trip per question):

| Subplugin | Has backup file? | What it stores |
|---|---|---|
| `qbank_comment` | ✅ | per-question comment threads (`mdl_comments` rows) |
| `qbank_customfields` | ✅ | per-question custom field values |
| All others (`columnsortorder`, `deletequestion`, `editquestion`, `exportquestions`, `exporttoxml`, `history`, `importquestions`, `managecategories`, `previewquestion`, `statistics`, `tagquestion`, `usage`, `viewcreator`, `viewquestionname`, `viewquestiontext`, `viewquestiontype`, `bulkmove`) | ❌ | none — these are UI-only (column visibility, action buttons, listing renderers) |

For the UI-only plugins, restore re-derives behaviour from question
data already present (e.g., `qbank_history` uses `question_versions`
rows; `qbank_tagquestion` uses the `<tags>` block already on
`<question>`). Nothing for backup to add.

---

## `qbank_comment`

**Source:** `question/bank/comment/backup/moodle2/backup_qbank_comment_plugin.class.php` (66 lines).

Class extends `backup_qbank_plugin` (the empty parent in
`backup/moodle2/backup_qbank_plugin.class.php`).

### Tree

```
<plugin_qbank_comment_question>
  <comments>
    <comment id>
      component, commentarea, itemid, contextid,
      content, format, userid, timecreated
```

### Element → source mapping

Source SQL — pulls from the core `comments` table filtered to `qbank_comment` / `question` area:

```sql
SELECT c.*
  FROM {comments} c
 WHERE c.contextid = :contextid
   AND c.component = 'qbank_comment'
   AND c.commentarea = 'question'
   AND c.itemid = :itemid
```

⚠️ **`contextid` is hardcoded to `context_system::instance()->id`** here — qbank comments live in system context, not the activity/course context. The `:itemid` is the question id (from `VAR_PARENTID`).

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

### ID annotations

| Element | itemtype | field |
|---|---|---|
| `<comment>` | `user` | `userid` |

### Scope

We don't emit qbank comments. (No Canvas analogue today.)

---

## `qbank_customfields`

**Source:** `question/bank/customfields/backup/moodle2/backup_qbank_customfields_plugin.class.php` (65 lines).

Question-level custom fields configured site-wide (the admin defines
fields like "difficulty" or "Bloom's level", instructors fill them in
per question).

### Tree

```
<plugin_qbank_customfields_question>
  <customfields>
    <customfield id>
      shortname, type, value, valueformat, valuetrust
```

### Element → source mapping

Source SQL — joins `customfield_data` ↔ `customfield_field` ↔ `customfield_category` filtered to `qbank_customfields`/`question`:

```sql
SELECT cfd.id, cff.shortname, cff.type, cfd.value, cfd.valueformat, cfd.valuetrust
  FROM {customfield_data} cfd
  JOIN {customfield_field} cff ON cff.id = cfd.fieldid
  JOIN {customfield_category} cfc ON cfc.id = cff.categoryid
 WHERE cfc.component = 'qbank_customfields'
   AND cfc.area = 'question'
   AND cfd.instanceid = ?
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `customfield_data.id` |
| `<shortname>` | `customfield_field.shortname` (joined) |
| `<type>` | `customfield_field.type` (joined) |
| `<value>` | `customfield_data.value` |
| `<valueformat>` | `customfield_data.valueformat` |
| `<valuetrust>` | `customfield_data.valuetrust` |

### Scope

We don't emit qbank custom fields. If we ever want to round-trip
Canvas-side custom question metadata (Bloom's, difficulty, etc.),
this is the hook.

---

## Parent class (`backup_qbank_plugin`)

```php
abstract class backup_qbank_plugin extends backup_plugin {
}
```

Empty — qbank plugins extend it directly to mark their plugin family,
nothing inherited.

## What we emit

For every question we write, the backup framework iterates registered
qbank plugins and calls each one's `define_question_plugin_structure()`.
For the two with backup files, this means a `<plugin_qbank_comment_question>` and `<plugin_qbank_customfields_question>` wrapper appears under each question — empty in our case (no comments, no custom field values).
