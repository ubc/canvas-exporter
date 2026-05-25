# `filters.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_filters_structure_step::define_structure()` (lines ~851–885 at tag `v4.5.11`).

**Output file(s):** Two scopes write the *same* tree shape into `filters.xml`, each scoped to its task's context:

| Step name | Scheduled in | Output path inside .mbz | Context |
|---|---|---|---|
| `course_filters` | `backup_course_task.class.php` line 109 | `course/filters.xml` | course context (`task->get_contextid()`) |
| `activity_filters` | `backup_activity_task.class.php` line 169 | `activities/<mod>_<cmid>/filters.xml` | module context |

Both are gated on the root `filters` setting being on (default `true`). The step is identical at both scopes — only the **context id** differs, and that context decides which filter overrides come through.

Filter "active states" answer: *is filter X enabled / disabled / inherited at this context?* (e.g., enable MathJax on this one quiz; turn off multilang in the whole course). Filter "configs" hold per-filter key/value config (e.g., `filter_mathjaxloader.workerurl`). Both are read via `filter_get_all_local_settings($contextid)` — **only locally-overridden values** are returned. Site defaults are not duplicated into the backup.

## Tree

Identical at both scopes:

```
<filters>                                ← root
  <filter_actives>
    <filter_active>                       ← no id attribute
      filter, active
  <filter_configs>
    <filter_config>                       ← no id attribute
      filter, name, value
```

## `<filter_active>` element → source mapping

Source: `set_source_array($activearr)`, where `$activearr` is the first return of `filter_get_all_local_settings($this->task->get_contextid())`. That function reads `filter_active` rows for the given context (only rows where this context has an override — inherited values aren't returned).

| XML element | Source | Notes |
|---|---|---|
| `<filter>` | `filter_active.filter` | filter name, e.g. `mathjaxloader`, `multilang`, `urltolink`, `emoticon` |
| `<active>` | `filter_active.active` | `1` = on, `0` = off, `-1` = disabled (block any inheritance) |

The `<filter_active>` element has **no `id` attribute** — `backup_nested_element('filter_active', null, [...])` passes `null` for the keys.

## `<filter_config>` element → source mapping

Source: `set_source_array($configarr)`, the second return of `filter_get_all_local_settings($contextid)`. Reads `filter_config` for this context.

| XML element | Source | Notes |
|---|---|---|
| `<filter>` | `filter_config.filter` | the filter name this config row applies to |
| `<name>` | `filter_config.name` | config key |
| `<value>` | `filter_config.value` | config value (string) |

No `id` attribute — same pattern as `<filter_active>`.

## Why "local settings" matters

`filter_get_all_local_settings()` returns *only* rows physically stored against the supplied context — not the effective merged state. If a filter is enabled site-wide and untouched on this course, the course's `filters.xml` will have *no* `<filter_active>` for it. Restore re-applies whatever site defaults exist on the target Moodle.

This means: a missing filter is not the same as a disabled one. Don't try to populate "all known filters" — emit only deliberate overrides.

## Source aliases

None.

## File annotations

None.

## ID annotations

None — no `annotate_ids` calls. The `filter` field is a plain string (filter name), not an id, so it doesn't need remapping.

## Scope

### Course-scope `course/filters.xml`

We emit:

```xml
<filters>
  <filter_actives/>
  <filter_configs/>
</filters>
```

(both children empty). Canvas has no equivalent of Moodle's filter override system, and we don't override any filter at restore time — the target site's defaults apply.

### Activity-scope `activities/<mod>_<cmid>/filters.xml`

Same empty shape per activity. Activities never inherit filter overrides in our exports.

### When this *would* matter

If a course needs (for example) MathJax explicitly enabled even when the target site has it disabled by default, emit:

```xml
<filter_actives>
  <filter_active>
    <filter>mathjaxloader</filter>
    <active>1</active>
  </filter_active>
</filter_actives>
```

at the course scope. Pure metadata — no per-user state involved.
