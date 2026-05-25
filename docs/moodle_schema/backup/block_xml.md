# `block.xml` — block instances

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_block_instance_structure_step::define_structure()` (lines ~1684–1741).

**Output file:** `course/blocks/<blockname>_<blockid>/block.xml` per block instance.

A "block" in Moodle is a sidebar widget (HTML block, calendar, recent
activity, navigation, etc.). Course-level decoration only — no learner
content. **We don't emit any blocks today**, so this file is a
reference, not a how-to.

## Tree

```
<block id contextid version>             ← outer envelope; version is a string like "2024100700"
  blockname, parentcontextid, showinsubcontexts, pagetypepattern,
  subpagepattern, defaultregion, defaultweight, configdata,
  timecreated, timemodified
  <block_positions>
    <block_position id>
      contextid, pagetype, subpage, visible, region, weight
```

## `<block>` element → source mapping

Source: `set_source_array($blockrec)` — the `block_instances` row, plus injected `contextid` and `version` (read from `config_plugins` for the block plugin's own version string).

| XML element | Source DB column / value | Notes |
|---|---|---|
| attribute `id` | `block_instances.id` | |
| attribute `contextid` | task contextid | injected |
| attribute `version` | `config_plugins` value for `block_<name>/version` | string |
| `<blockname>` | `block_instances.blockname` | e.g. `html`, `recent_activity`, `navigation` |
| `<parentcontextid>` | `block_instances.parentcontextid` | the page-context the block lives on |
| `<showinsubcontexts>` | `block_instances.showinsubcontexts` | bool |
| `<pagetypepattern>` | `block_instances.pagetypepattern` | wildcard like `course-view-*`, `mod-quiz-view` |
| `<subpagepattern>` | `block_instances.subpagepattern` | further filter; null usually |
| `<defaultregion>` | `block_instances.defaultregion` | `side-pre`, `side-post`, etc. |
| `<defaultweight>` | `block_instances.defaultweight` | int — ordering |
| `<configdata>` | `block_instances.configdata` | base64-encoded serialised PHP object — the block's own settings (HTML body for `block_html`, etc.) |
| `<timecreated>`, `<timemodified>` | same | |

⚠️ **`<configdata>` is opaque** — base64'd serialised PHP. To populate
or inspect it, use `serialize` then `base64_encode` (or read the block's
own getter/setter). The structure inside depends entirely on the block
plugin (`block_html` stores `text`, `format`, etc.; `block_navigation`
stores nothing useful). Some blocks declare `get_configdata_encoded_attributes()`
to mark sub-fields that need URL/file encoding — handled by the
backup framework's `contenttransformer`.

## `<block_position>` element → source mapping

Source: `set_source_table('block_positions', ['blockinstanceid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `block_positions.id` |
| `<contextid>` | `block_positions.contextid` |
| `<pagetype>` | `block_positions.pagetype` |
| `<subpage>` | `block_positions.subpage` |
| `<visible>` | `block_positions.visible` |
| `<region>` | `block_positions.region` |
| `<weight>` | `block_positions.weight` |

Per-page overrides of the block's default position/visibility.

## Source aliases

None.

## File annotations

Per-block, dynamic — depends on what file areas the block declares:

```php
foreach ($this->task->get_fileareas() as $filearea) {
    $block->annotate_files('block_' . $this->task->get_blockname(), $filearea, null);
}
```

For `block_html` this typically annotates `content` (image attachments
in the block body).

## Block-level companions

Each block instance has its own `inforef.xml` and `roles.xml` in the
same directory.

## Scope

We don't emit blocks. If we ever do (e.g., to translate Canvas course
sidebar widgets), the most likely candidate is `block_html` for free-form
HTML content — and `<configdata>` would need the html body
base64-serialised.
