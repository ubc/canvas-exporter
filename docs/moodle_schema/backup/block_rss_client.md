# `block_rss_client` (RSS feeds block)

**Source:**

- Task: `blocks/rss_client/backup/moodle2/backup_rss_client_block_task.class.php` (38 lines).
- Stepslib: `blocks/rss_client/backup/moodle2/backup_rss_client_stepslib.php` (62 lines).
- DB table: `blocks/rss_client/db/install.xml` declares the
  `block_rss_client` table (id, userid, title, preferredtitle,
  description, shared, url, skiptime, skipuntil).

The RSS client block is the **template** for a "block with its own DB
table" — it stores feed subscriptions in a dedicated `block_rss_client`
table keyed by row id; the block instance's `configdata` carries an
array of those row ids (the `rssid` config key) referencing which feeds
the block displays.

## Plugin family / parent class

- `backup_rss_client_block_task` extends **`backup_block_task`** — same
  per-instance envelope as any other block (see `block_xml.md`).
- `backup_rss_client_block_structure_step` extends
  **`backup_block_structure_step`**, which provides the
  `prepare_block_structure()` helper that wraps the plugin's own tree
  inside the standard `<block>` envelope.

## Task overrides

| Override | `block_rss_client` returns |
|---|---|
| `define_my_settings()` | empty |
| `define_my_steps()` | adds **one** structure step, `backup_rss_client_block_structure_step`, writing to `rss_client.xml` |
| `get_fileareas()` | `[]` — **no associated file areas** |
| `get_configdata_encoded_attributes()` | `[]` — no encoding needed inside configdata |
| `encode_content_links($content)` | identity |

The `define_my_steps()` adds:

```php
$this->add_step(
    new backup_rss_client_block_structure_step('rss_client_structure', 'rss_client.xml')
);
```

So in addition to the standard `block.xml`, the RSS client block also
produces a **`rss_client.xml`** alongside it in the per-instance
directory (`course/blocks/rss_client_<blockid>/rss_client.xml`).

## Output

Per-instance:

- `course/blocks/rss_client_<blockid>/block.xml` — the standard block
  envelope (see `block_xml.md`), with `<blockname>` = `rss_client`.
  `<configdata>` holds the base64-serialised array including `rssid`
  (the list of feed row ids), `display_description`,
  `shownumentries`, `block_rss_client_show_channel_link`, etc.
- `course/blocks/rss_client_<blockid>/rss_client.xml` — the **custom**
  per-instance file produced by the stepslib (see tree below).

## Tree (custom `rss_client.xml`)

```
<block ...>                                ← standard block envelope from prepare_block_structure()
  <rss_client id>                          ← single virtual row, id = blockid
    <feeds>
      <feed id>
        title, preferredtitle, description, shared, url
```

`prepare_block_structure()` wraps the plugin's root element (`rss_client`)
inside the same `<block>` envelope used by `block.xml`. The result is a
**fully self-contained** file — `rss_client.xml` is *not* a subtree of
`block.xml`; they're sibling files in the per-instance directory.

## `<rss_client>` element → source

Source: `set_source_array([(object)['id' => $this->task->get_blockid()]])`.
A single synthetic row whose only column is `<id>` = the block instance id.
This row exists purely as a parent anchor for `<feeds>`.

| XML element | Value |
|---|---|
| attribute `id` | `block_instances.id` (the blockid) |

## `<feed>` element → source

Source SQL — **conditional on `configdata.rssid` being non-empty**:

```sql
SELECT *
  FROM {block_rss_client}
 WHERE id ${IN_OR_EQUAL}
```

where the IN parameter list is built from `$config->rssid` (the array of
feed ids stored in the block's configdata). If the block was never
configured with feeds (`empty($config->rssid)`), **no source SQL is set**
and the `<feeds>` wrapper emits empty.

The configdata is decoded at backup-step build time with:

```php
$config = unserialize_object(base64_decode($block->configdata));
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `block_rss_client.id` | |
| `<title>` | `block_rss_client.title` | TEXT — original feed title |
| `<preferredtitle>` | `block_rss_client.preferredtitle` | CHAR(64) — user-overridden title |
| `<description>` | `block_rss_client.description` | TEXT |
| `<shared>` | `block_rss_client.shared` | int(2) — bool: shared site-wide |
| `<url>` | `block_rss_client.url` | CHAR(255) — feed URL |

⚠️ **`skiptime` and `skipuntil` are *not* emitted** — those are
runtime fields tracking feed-poll failures, regenerated at restore.
This is a deliberate restriction in the explicit column list
(`['title', 'preferredtitle', 'description', 'shared', 'url']`) passed
to `new backup_nested_element('feed', ...)`.

## Source aliases

None.

## File areas

None — `get_fileareas()` returns `[]`. Feed contents are fetched live;
no blobs travel in the backup.

## ID annotations

None — source explicitly notes "Annotations (none)".

## Scope

| Element | We emit? |
|---|---|
| The block instance itself | ❌ no — we don't currently emit any blocks |

This is documented chiefly as the reference example for a block with its
own DB table and custom XML file. If we ever needed to round-trip a
Canvas RSS-style widget, the pattern is:

1. Add the standard `block.xml` (configdata carrying `rssid` array +
   display toggles).
2. Add a parallel `<custom>.xml` listing the actual feed rows.
3. Both files live in the same `course/blocks/<blockname>_<blockid>/`
   directory.
