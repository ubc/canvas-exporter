# `questions.xml` — shared question bank tree

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_questions_structure_step::define_structure()` (lines ~2545–2677
at tag `v4.5.11`).

**Output file:** `questions.xml` at the activity-task scope of any module
that emits a question bank (today: `mod_quiz`).

This file is shared. There is **one** `questions.xml` per quiz activity
backup, regardless of how many qtypes are inside. Each `<question>` element
carries a `<plugin_qtype_<qt>_question>` subtree contributed by that
qtype's plugin (see `qtype_*.md`).

## Tree

```
<question_categories>                                  ← root
  <question_category id>                               ← one per Canvas question category
    name, contextid, contextlevel, contextinstanceid,
    info, infoformat, stamp, parent, sortorder, idnumber
    <question_bank_entries>
      <question_bank_entry id>                         ← one per logical question (4.0+ qbank)
        questioncategoryid, idnumber, ownerid
        <question_version>                             ⚠️ SINGULAR wrapper
          <question_versions id>                       ⚠️ PLURAL inner element
            version, status
            <questions>
              <question id>                            ← actual question row
                parent, name, questiontext, questiontextformat,
                generalfeedback, generalfeedbackformat, defaultmark,
                penalty, qtype, length, stamp,
                timecreated, timemodified, createdby, modifiedby
                <plugin_qtype_<qtypename>_question>    ← from qtype plugin (see qtype_*.md)
                  …
                <plugin_qbank_*>                       ← optional qbank subplugin hooks
                <question_hints>
                  <question_hint id>
                    hint, hintformat, shownumcorrect, clearwrong, options
                <tags>
                  <tag id contextid>
                    name, rawname
```

## Element → source mapping

### `<question_category>`

| XML element | Source DB column |
|---|---|
| attribute `id` | `question_categories.id` |
| `<name>` | `question_categories.name` |
| `<contextid>` | `question_categories.contextid` |
| `<contextlevel>` | `context.contextlevel` (joined; level 70 = module, 50 = course) |
| `<contextinstanceid>` | `context.instanceid` |
| `<info>` | `question_categories.info` |
| `<infoformat>` | `question_categories.infoformat` |
| `<stamp>` | `question_categories.stamp` |
| `<parent>` | `question_categories.parent` |
| `<sortorder>` | `question_categories.sortorder` |
| `<idnumber>` | `question_categories.idnumber` |

Source: a SQL join — categories are picked by the `backup_calculate_question_categories` step that runs first and seeds `backup_ids_temp` with the category ids actually used by this quiz.

### `<question_bank_entry>`

| XML element | Source DB column |
|---|---|
| attribute `id` | `question_bank_entries.id` |
| `<questioncategoryid>` | `question_bank_entries.questioncategoryid` |
| `<idnumber>` | `question_bank_entries.idnumber` |
| `<ownerid>` | `question_bank_entries.ownerid` |

### `<question_versions>` (the inner one, plural)

| XML element | Source DB column |
|---|---|
| attribute `id` | `question_versions.id` |
| `<version>` | `question_versions.version` |
| `<status>` | `question_versions.status` (`ready` / `draft` / `hidden`) |

### `<question>`

| XML element | Source DB column |
|---|---|
| attribute `id` | `question.id` |
| `<parent>` | `question.parent` |
| `<name>` | `question.name` |
| `<questiontext>` | `question.questiontext` |
| `<questiontextformat>` | `question.questiontextformat` |
| `<generalfeedback>` | `question.generalfeedback` |
| `<generalfeedbackformat>` | `question.generalfeedbackformat` |
| `<defaultmark>` | `question.defaultmark` |
| `<penalty>` | `question.penalty` |
| `<qtype>` | `question.qtype` (the qtype name, e.g. `multichoice`) |
| `<length>` | `question.length` (1 for most types, 0 for description, n for multianswer) |
| `<stamp>` | `question.stamp` |
| `<timecreated>` | `question.timecreated` |
| `<timemodified>` | `question.timemodified` |
| `<createdby>` | `question.createdby` |
| `<modifiedby>` | `question.modifiedby` |

Source SQL joins `question` → `question_versions` → `question_bank_entries`
keyed by `question_versions.id` (the parent in the tree).

### `<question_hint>`

| XML element | Source DB column |
|---|---|
| attribute `id` | `question_hints.id` |
| `<hint>` | `question_hints.hint` |
| `<hintformat>` | `question_hints.hintformat` |
| `<shownumcorrect>` | `question_hints.shownumcorrect` |
| `<clearwrong>` | `question_hints.clearwrong` |
| `<options>` | `question_hints.options` |

### `<tag>` (under `<question>`)

| XML element | Source DB column |
|---|---|
| attribute `id` | `tag.id` |
| attribute `contextid` | `tag_instance.contextid` |
| `<name>` | `tag.name` |
| `<rawname>` | `tag.rawname` |

We don't emit `<tag>` elements (no Canvas → Moodle question-tag mapping today).

## Source aliases

None at this level — every column above maps 1:1 to its element name.
Aliases happen one level deeper, inside the qtype plugin trees (notably
`question_answers.answer` → `<answertext>`, see
`qtype_multichoice.md` and others).

## File annotations

> Don't need to annotate ids nor files. ...(already done by `backup_annotate_all_question_files()`.

The `mdl_files` rows for `question`, `qtype_*`, and `qbank_*` components
(question images, qtype-specific image fields like `correctfeedback`,
`graderinfo`, etc.) are batch-annotated by the
`backup_annotate_all_question_files` step that runs at the end of the
activity task. You don't need to call `annotate_files` per element.

## Plugin hook order inside `<question>`

```php
$this->add_plugin_structure('qtype', $question, false);   // exactly one qtype subtree
$this->add_plugin_structure('qbank', $question, true);    // multiple qbank subplugins
$this->add_plugin_structure('local', $question, true);    // multiple local plugins
```

This means `<question>` always has exactly one `<plugin_qtype_*_question>`
subtree (the qtype plugin), then any qbank subplugin subtrees (currently
`qbank_customfields` ships out of the box), then optional local-plugin
hooks. Order on disk follows the order of `add_plugin_structure` calls.

## Scope

Everything in `questions.xml` is **course content** — questions, answers,
options, hints. There's no per-student data here (attempts and responses
live in `quiz.xml` under `<attempts>`, gated on the `userinfo` setting).
We emit `questions.xml` in full for every quiz activity in scope.
