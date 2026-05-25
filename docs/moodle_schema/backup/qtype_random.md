# `qtype_random`

**Source:** *no backup plugin file exists*. The
`question/type/random/backup/moodle2/` directory holds **only** the
restore counterpart, `restore_qtype_random_plugin.class.php`. There is
no `backup_qtype_random_plugin` class.

**Output:** No `<plugin_qtype_random_question>` subtree is ever
emitted. Modern Moodle 4.x captures "this slot is a random pull from a
category" via the `<question_set_reference>` element inside each
`<question_instance>` in `mod_quiz` (`mod_quiz.md`, lines 134–139),
**not** by persisting a stored question of `qtype='random'`. The
random qtype still exists in the schema for legacy backups but new
backups do not produce it.

## Why no qtype-specific backup structure

In Moodle 3.x, every quiz slot pointed at a real question row, and
"random" slots stored a placeholder `question` row with `qtype='random'`
whose `questiontext` encoded the category id (0 = this category only,
1 = include subcategories). Quiz slot tables referenced that
placeholder.

Moodle 4.0 split this into a proper relational model:

- Fixed-question slots ⇒ `question_references` row ⇒ rendered as
  `<question_reference>` under `<question_instance>` in `mod_quiz`.
- Random-pull slots ⇒ `question_set_references` row carrying the
  filter (category, tags, include-subcats) ⇒ rendered as
  `<question_set_reference>` under `<question_instance>` in `mod_quiz`.

A slot has **either** `<question_reference>` **or**
`<question_set_reference>`, not both (`mod_quiz.md`). The random
placeholder `question` row is no longer the carrier of intent — the
set-reference row is.

`restore_qtype_random_plugin` still exists to:

1. Handle restores from **pre-4.0 backups** where the random
   placeholder `question` row is the only signal (`recode_legacy_state_answer()`
   on legacy `question_states` records).
2. Repair `question.questiontext` after restore so it's `'0'` or `'1'`
   rather than the empty-string junk that old buggy code sometimes
   wrote (`after_execute_question()`).

Neither of those concerns affects what a 4.x backup writes — there is
nothing for a backup plugin to declare, so the file doesn't exist. The
framework's `backup_structure_step::add_plugin_structure` gates per-qtype
emission on `file_exists($backupfile)`
(`backup/util/plan/backup_structure_step.class.php` line 163 in
4.5.11), so the random qtype is skipped entirely.

## Tree

No `<plugin_qtype_random_question>` wrapper. If a `<question qtype="random">`
row appears in a backup at all, the parent skeleton from
`questions_xml.md` is the entire contribution:

```
<question qtype="random" id>             ← from shared questions_xml.md structure
  parent, name, questiontext, questiontextformat,
  generalfeedback, generalfeedbackformat,
  defaultmark, penalty,
  qtype="random",
  length, stamp, timecreated, timemodified, createdby, modifiedby
  <question_hints>
  <tags>
```

The `<questiontext>` in pre-4.0 backups carries `'0'` or `'1'` (legacy
subcats flag); in 4.x-authored backups it's empty.

## Where the "random" intent actually lives in a 4.5 backup

Inside `mod_quiz`'s `activities/quiz_<id>/quiz.xml`, under
`<question_instances><question_instance>`:

```xml
<question_set_reference id="...">
  <usingcontextid>{{ quiz_ctxid }}</usingcontextid>
  <component>mod_quiz</component>
  <questionarea>slot</questionarea>
  <questionscontextid>{{ category_ctxid }}</questionscontextid>
  <filtercondition>{{ json }}</filtercondition>
</question_set_reference>
```

`questionscontextid` = the context the category lives in (e.g. a
course-level context for a course-scoped bank). See `mod_quiz.md`.

## `filtercondition` JSON shape

Authoritative reconstruction comes from
`mod_quiz/local/structure/slot_random::set_filter_condition` (string
storage of `json_encode($filtercondition)`), with the canonical filter
built by `question_filter_test_helper::create_filters` in
`question/engine/tests/helpers.php`:

```json
{
  "filters": {
    "category": {
      "jointype": 1,
      "values": [<category_id>],
      "filteroptions": {"includesubcategories": false}
    },
    "qtagids": {
      "jointype": 1,
      "values": []
    }
  }
}
```

`jointype` enum (from `core/datafilter`):
- `0` = JOINTYPE_NONE
- `1` = JOINTYPE_ANY (default)
- `2` = JOINTYPE_ALL

`category.filteroptions.includesubcategories` toggles the legacy
"include subcategories" behaviour and matches the `category_condition`
that the qbank UI emits.

## Slot table fields (no questionid column)

In Moodle 4.5 the `quiz_slots` table no longer has a `questionid`
column. The slot is fully decoupled from any specific question — the
question is reached at attempt time through `question_references`
(fixed slot) or `question_set_references` (random slot). For a random
slot, **only the set reference is emitted**; no matching
`<question_reference>` is needed.

## Source aliases

None — no plugin element.

## File areas

None — no plugin element.

## Scope

**We do emit `<question qtype="random">` rows for Canvas NQ BankEntry
random pulls.** Each Canvas `BankEntry` quiz item that lacks an inline
inner entry (i.e. a real random pull rather than an inline-resolved
bank item) produces:

1. **Question record** in the NQ's category — `qtype=random`, empty
   questiontext, name `"Random (<bank title>)"`, parent 0. No
   `<plugin_qtype_*_question>` subtree (matches Moodle's own output —
   see "Why no qtype-specific backup structure" above).
2. **Slot `<question_instance>`** carries a `<question_set_reference>`
   targeting the bank's question_category (`nq_bank:<bank_id>`),
   `questionscontextid = course context`, and a serialised
   `filtercondition` JSON matching the shape above. No
   `<question_reference>` is emitted for this slot.

When the BankEntry has no `bank_id` (orphaned reference), we fall
back to a description placeholder so the slot is still valid; the
`quiz_downgrade_nq_bank_entry_random_no_bank` diagnostic records the
degradation.
