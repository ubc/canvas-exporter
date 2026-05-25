# Backup primitives & conventions

What every per-module / per-qtype digest in this folder is built on. Skim
once; refer back when a notation surprises you.

## `backup_nested_element($name, $attrs, $children)`

Defines one XML element. The three constructor args:

```php
new backup_nested_element('answer', array('id'), array(
    'answertext', 'answerformat', 'fraction', 'feedback', 'feedbackformat'));
```

produces:

```xml
<answer id="...">
  <answertext>...</answertext>
  <answerformat>...</answerformat>
  ...
</answer>
```

Three things to know:

1. The **first argument** is the literal XML element name. This is the
   answer to "what does the restore code look for?"
2. The **second argument** is a list of XML *attributes* on the element,
   not children. Almost always just `['id']`.
3. The **third argument** lists XML *child elements*, one per simple-text
   value. Each child name is also the column name in the source row by
   default — but `set_source_alias` (below) overrides that mapping.

## `set_source_table($table, $params [, $orderby])`

Tells the structure how to populate one or more instances of the element
from a DB table. The `$params` map keys to one of three sentinels:

| Sentinel | Means |
|---|---|
| `backup::VAR_ACTIVITYID` | The current activity's id (e.g. `mdl_quiz.id`). Used at the root element. |
| `backup::VAR_PARENTID` | The id of the *parent* element in the tree. |
| `backup::VAR_CONTEXTID` | The activity's context id. |
| `backup_helper::is_sqlparam(<v>)` | A literal value (e.g. an enum, or `null` to suppress group/user rows). |

Example:

```php
$post->set_source_table('forum_posts',
    array('discussion' => backup::VAR_PARENTID), 'id ASC');
```

means: "for each parent `<discussion>` element, emit one `<post>` per
`forum_posts` row whose `discussion` column matches the parent's id,
ordered by `id` ascending."

## `set_source_sql($sql, $params)`

Same as `set_source_table` but with a custom query. Used when the
selection needs joins (e.g. forum tags) or filters (`preview = 0` for
non-preview quiz attempts).

## `set_source_alias($db_column, $xml_element)` ⚠️

**This is the trap install.xml cannot show.** The DB column on the left
fills the XML element on the right — when they differ, the XML element
name is what the restore code reads.

```php
$rating->set_source_alias('rating', 'value');
```

means: the DB column `mdl_rating.rating` (the actual numeric rating
value) gets emitted as `<value>` inside `<rating>`. If you write
`<rating>` here, the field silently drops on restore.

Every alias in our scope is catalogued in `README.md`. Fewer than ten
exist across all the modules we emit, but each one matters.

## `annotate_files($component, $area, $itemid_field_or_null)`

Marks files in `mdl_files` for inclusion in the backup's `files.xml`.
Three args:

- `$component` — `mod_quiz`, `mod_forum`, `qtype_essay`, etc.
- `$area` — the file area name within the component, e.g. `intro`,
  `attachment`, `content`, `feedback`, `graderinfo`.
- `$itemid_field_or_null` — name of the column on the current element
  whose value is the `mdl_files.itemid`, or `null` if that area uses no
  itemid (i.e., one logical bucket per element).

The `<files>` block in `files.xml` ends up at the backup root; per-mod
XML files only contain the *annotation* hints.

## `annotate_ids($itemtype, $field)`

Records that the value of `$field` on the current element refers to a
`$itemtype` (e.g. `user`, `group`, `scale`). Restore uses this to
remap ids when the target site has different ids than the source. We
mostly **don't emit user/group ids** (no enrolments), so most
`annotate_ids` calls are inert for our exports.

## `add_subplugin_structure($subplugin_type, $element, $multiple)`

Lets sub-plugins (e.g. `assignsubmission_*`, `quizaccess_*`) hook
their own elements onto the parent. We typically emit empty wrappers
or skip these entirely.

## `add_plugin_structure($plugin_type, $element, $multiple)`

Same pattern but for top-level plugins (`format`, `report`, `local`,
`tool`, `qtype`, `qbank`). The `qtype` and `qbank` hooks are how
`questions.xml` ends up containing per-qtype subtrees inside each
`<question>` (see `questions_xml.md`).

## `prepare_activity_structure($element)` — the outer envelope

Every activity stepslib's `define_structure()` returns
`$this->prepare_activity_structure($element)`. This wraps the inner
element in:

```xml
<activity id="..." moduleid="..." modulename="..." contextid="...">
  <{modulename}>...</{modulename}>
</activity>
```

So `quiz.xml` is `<activity><quiz>…</quiz></activity>`, not bare
`<quiz>`. This wrapper is **not in the per-mod stepslib**; it lives in
the parent `backup_activity_structure_step`. Don't redefine it
yourself — emit the inner element verbatim and let the envelope come
from the surrounding structure.

## `prepare_activity_structure` companions in other XML files

Equivalent envelopes wrap other backup files:

| File | Envelope |
|---|---|
| `module.xml` (per cm) | `<module id="..." version="...">…</module>` |
| `section.xml` (per section) | `<section id="...">…</section>` |
| `course.xml` | `<course id="..." contextid="...">…</course>` |
| `inforef.xml` | `<inforef>…</inforef>` (id annotations live here) |
| `roles.xml` | `<roles>…</roles>` |
| `questions.xml` | `<question_categories>…</question_categories>` (no extra envelope; see `questions_xml.md`) |
| `files.xml` | `<files>…</files>` (the global file index) |

## What the per-file digests **do not** cover

- The `inforef.xml` companion file generated automatically from `annotate_ids` / `annotate_files`. Restore uses it to remap ids; our exports rely on Moodle's auto-generation working.
- Subplugin trees (`assignsubmission_file`, `quizaccess_seb`, etc.). We emit empty stubs.
- The tag system (`<tags>` blocks under modules and questions) — we don't emit user-applied tags.

When you need any of these, fetch the upstream PHP — `README.md` has the
`gh api` commands.
