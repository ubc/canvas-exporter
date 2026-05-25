# `roles.xml` — two flavours

There are **two** different XML structures both named "roles":

1. **Per-context `roles.xml`** — emitted by `backup_roles_structure_step` at every backuppable scope (activity, section, course, block). Contains role *overrides* and *assignments* at that context.
2. **Final `roles.xml`** — emitted once at backup-root by `backup_final_roles_structure_step`. Contains the *definitions* of every role referenced anywhere in the backup.

Both files are named `roles.xml` but live at different paths inside the .mbz.

---

## 1. Per-context `roles.xml`

**Source:** `backup_roles_structure_step` (lines ~687–737).

**Output:** `<scope>/roles.xml` (e.g. `course/roles.xml`, `activities/<modname>_<cmid>/roles.xml`, `sections/section_<id>/roles.xml`).

### Tree

```
<roles>
  <role_overrides>
    <override id>
      roleid, capability, permission, timemodified, modifierid
  <role_assignments>
    <assignment id>
      roleid, userid, timemodified, modifierid, component, itemid, sortorder
```

### `<override>` element → source mapping

Source: `set_source_table('role_capabilities', ['contextid' => VAR_CONTEXTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `role_capabilities.id` |
| `<roleid>` | `role_capabilities.roleid` |
| `<capability>` | `role_capabilities.capability` |
| `<permission>` | `role_capabilities.permission` (-1 prevent, 0 not set, 1 allow) |
| `<timemodified>` | `role_capabilities.timemodified` |
| `<modifierid>` | `role_capabilities.modifierid` |

### `<assignment>` element → source mapping

Source (only when `role_assignments` setting is on): `set_source_table('role_assignments', ['contextid' => VAR_CONTEXTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `role_assignments.id` |
| `<roleid>` | `role_assignments.roleid` |
| `<userid>` | `role_assignments.userid` |
| `<timemodified>`, `<modifierid>`, `<sortorder>` | same |
| `<component>` | `role_assignments.component` |
| `<itemid>` | `role_assignments.itemid` |

### ID annotations

| Element | itemtype | field |
|---|---|---|
| `<override>` | `role` | `roleid` |
| `<assignment>` | `role` | `roleid` |
| `<assignment>` | `user` | `userid` |

### Scope

We emit empty `<roles><role_overrides/><role_assignments/></roles>` blocks at each scope. Canvas → Moodle role mapping is intentionally not preserved (target Moodle assigns its own roles based on enrolments, which we don't export).

---

## 2. Final `roles.xml`

**Source:** `backup_final_roles_structure_step` (lines ~744–771).

**Output:** Single `roles.xml` at the .mbz root (or at a fixed location read by restore).

### Tree

```
<roles_definition>
  <role id>
    name, shortname, nameincourse, description, sortorder, archetype
```

### `<role>` element → source mapping

Source SQL — pulls every role marked `'rolefinal'` in `backup_ids_temp`, joining `role_names` for the per-context display name:

```sql
SELECT r.*, rn.name AS nameincourse
  FROM {role} r
  JOIN {backup_ids_temp} bi ON r.id = bi.itemid
  LEFT JOIN {role_names} rn ON r.id = rn.roleid AND rn.contextid = ?
 WHERE bi.backupid = ? AND bi.itemname = 'rolefinal'
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `role.id` |
| `<name>` | `role.name` |
| `<shortname>` | `role.shortname` |
| `<nameincourse>` | `role_names.name` (joined; null if no override) |
| `<description>` | `role.description` |
| `<sortorder>` | `role.sortorder` |
| `<archetype>` | `role.archetype` (`student`, `teacher`, `editingteacher`, `manager`, etc.) |

### Source aliases

None.

### Scope

We emit empty `<roles_definition/>`. Without role assignments or overrides referring to specific roles, this list stays empty.
