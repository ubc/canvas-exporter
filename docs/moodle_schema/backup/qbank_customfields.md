# `qbank_customfields`

**Source:** `question/bank/customfields/backup/moodle2/backup_qbank_customfields_plugin.class.php` (65 lines).
Class extends `backup_qbank_plugin` (the empty abstract base in
`backup/moodle2/backup_qbank_plugin.class.php`).

**Plugin family / parent class:** `backup_qbank_plugin` → `backup_plugin`.
Hooked at the question level via `add_plugin_structure('qbank', $question, true)`
in the shared `backup_questions_structure_step` (see `questions_xml.md`).

**Output:** A single subtree inside `questions.xml`:

- `<plugin_qbank_customfields_question>` — attached under each `<question>`.
  Carries per-question custom-field values (the admin defines fields like
  "difficulty" or "Bloom's level" site-wide; instructors fill them in per
  question — values land in `customfield_data` filtered to
  `component = 'qbank_customfields'`, `area = 'question'`).

## Tree

```
<plugin_qbank_customfields_question>
  <customfields>
    <customfield id>
      shortname, type, value, valueformat, valuetrust
```

## `<customfield>` element → source mapping

Source SQL — joins `customfield_data` ↔ `customfield_field` ↔ `customfield_category`,
filtered to the `qbank_customfields` / `question` area:

```sql
SELECT cfd.id, cff.shortname, cff.type, cfd.value, cfd.valueformat, cfd.valuetrust
  FROM {customfield_data} cfd
  JOIN {customfield_field} cff ON cff.id = cfd.fieldid
  JOIN {customfield_category} cfc ON cfc.id = cff.categoryid
 WHERE cfc.component = 'qbank_customfields'
   AND cfc.area = 'question'
   AND cfd.instanceid = ?
```

The single positional parameter is `backup::VAR_PARENTID` (the question
id).

| XML element | Source DB column |
|---|---|
| attribute `id` | `customfield_data.id` |
| `<shortname>` | `customfield_field.shortname` (joined) |
| `<type>` | `customfield_field.type` (joined) |
| `<value>` | `customfield_data.value` |
| `<valueformat>` | `customfield_data.valueformat` |
| `<valuetrust>` | `customfield_data.valuetrust` |

Note the **`shortname` and `type` are joined-in from `customfield_field`**,
not from `customfield_data` itself — restore uses the `shortname` to
re-locate (or recreate) the site-wide field definition, so the field
identity travels with the data.

## Source aliases

None.

## File areas

None declared. Source explicitly notes: "Don't need to annotate ids nor
files."

## ID annotations

None.

## Scope

| Element | We emit? |
|---|---|
| `<plugin_qbank_customfields_question>` wrapper | ✅ empty wrapper — the backup framework iterates registered qbank plugins for every question we write |
| `<customfields>` / `<customfield>` rows | ❌ no — Canvas-side custom question metadata is not currently surfaced |

If we ever want to round-trip Canvas-side per-question metadata (Bloom's,
difficulty, etc.) into Moodle's question bank, **this is the hook**. We'd
also need to ensure the matching `customfield_category` exists on the
target site (admin-managed) — restore matches on `shortname` within the
`qbank_customfields/question` area.
