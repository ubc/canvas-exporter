# `block_html` (HTML block)

**Source:** `blocks/html/backup/moodle2/backup_html_block_task.class.php` (37 lines).
Class extends `backup_block_task` (the framework class that produces the
standard per-instance `block.xml` envelope — see `block_xml.md`).

**No stepslib.** Unlike `block_rss_client`, the HTML block ships
**only** a backup task class — it overrides `define_my_steps()` as an
empty method. Everything the HTML block needs to round-trip already
lives inside `block_instances.configdata` (the block body, format, title)
and `block.content` (embedded image files), which the generic
`block.xml` writer + file annotator picks up automatically.

**No `db/install.xml`.** `block_html` defines no extra tables of its own
(only `access.php` and `upgrade.php` exist under `blocks/html/db/`) — all
state is in core `block_instances.configdata` rows.

## Plugin family / parent class

`backup_block_task` (the per-block task class in
`backup/moodle2/backup_block_task.class.php`). The base produces a
`<block>` envelope for every block instance and walks the block's
declared file areas; subclasses customise via four overrides:

| Override | `block_html` returns |
|---|---|
| `define_my_settings()` | empty (no extra settings) |
| `define_my_steps()` | empty — **no custom structure step** |
| `get_fileareas()` | `['content']` — files embedded in the HTML body |
| `get_configdata_encoded_attributes()` | `['text']` — the body field inside `configdata` needs URL encoding |
| `encode_content_links($content)` | identity (no special encoding) |

## Output

Per-instance `course/blocks/html_<blockid>/block.xml` produced by the
**core** block writer (see `block_xml.md`). No `<plugin_block_html_*>`
wrapper is emitted — the HTML block adds no plugin-namespaced subtree.
Its data is folded entirely into the core `<block>` element's
`<configdata>` and the `content` file area.

## Tree

The core block envelope (verbatim from `block_xml.md`):

```
<block id contextid version>
  blockname (= "html"), parentcontextid, showinsubcontexts,
  pagetypepattern, subpagepattern, defaultregion, defaultweight,
  configdata,                              ← base64-encoded serialised PHP object
  timecreated, timemodified
  <block_positions>
    <block_position id>
      contextid, pagetype, subpage, visible, region, weight
```

## `<configdata>` (HTML block specifics)

`configdata` is **base64-encoded PHP-serialised** data — opaque to the
generic block writer but with a known shape for `block_html`:

| `configdata` key | Type | Notes |
|---|---|---|
| `title` | string | The block's display title. Empty / unset → falls back to `pluginname` lang string. |
| `text` | string (HTML) | **The block body.** May contain `@@PLUGINFILE@@` references into the `content` file area. Marked as a content-encoded attribute, so the framework rewrites Canvas/Moodle URLs (`<wwwroot>/...`) into restore sentinels. |
| `format` | int | Moodle text format constant (`FORMAT_HTML`, `FORMAT_MOODLE`, …). Defaults to `FORMAT_HTML` on read. |

The base block task's `get_configdata_encoded_attributes()` returns
`['text']` — that's what tells the framework to apply
content-link encoding (and matching decoding on restore) to the body.
**`title` is not encoded** even though it's user-facing — Moodle's
convention treats it as plain text.

To populate `configdata` programmatically:

```php
base64_encode(serialize((object)[
    'title' => '...',
    'text' => '<p>...</p>',
    'format' => FORMAT_HTML,
]))
```

## `<block_position>` element

Same as the core block writer (see `block_xml.md`) — per-page overrides
of the block's default position/visibility. The HTML block adds no
custom fields.

## Source aliases

None.

## File areas

| Component | Area | itemid |
|---|---|---|
| `block_html` | `content` | `null` |

Annotated by the **base** block task via
`foreach ($this->task->get_fileareas() as $filearea) { … }` (see
`block_xml.md`). `block_html::get_fileareas()` returns `['content']`,
so any image / file embedded in the block body (`@@PLUGINFILE@@`
references in the `text` configdata field) is rolled into `files.xml`
keyed by the block instance's context, with `null` itemid (one body
per instance).

## ID annotations

None beyond what the base block task does.

## Scope

| Element | We emit? |
|---|---|
| The block instance itself | ❌ no — we don't currently emit any blocks |

If we ever do emit `block_html` (e.g. to translate a Canvas course
sidebar widget), the work is:

1. Insert a `block_instances` row with `blockname='html'` and a
   `configdata` packed as above.
2. Insert one `<block>` element under the course's block list in
   `moodle_backup.xml`'s `<settings>` and a matching
   `course/blocks/html_<blockid>/block.xml`.
3. Roll any inline images embedded in the body into the `block_html` /
   `content` file area, with `@@PLUGINFILE@@` rewriting in the
   `configdata.text` body.
