# `groups.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_groups_structure_step::define_structure()` (lines ~1364–1477).

**Output file:** `groups.xml` at the .mbz root.

Course groups + groupings + group members + their custom fields. We
don't emit any of this — the courses we export have no enrolments
yet, so groups are empty.

## Tree

```
<groups>                                 ← root
  <group id>
    name, idnumber, description, descriptionformat,
    enrolmentkey, picture, visibility, participation,
    timecreated, timemodified
    <group_members>
      <group_member id>
        userid, timeadded, component, itemid
  <groupcustomfields>
    <groupcustomfield id>
      shortname, type, value, valueformat, valuetrust, groupid
  <groupings>
    <grouping id>
      name, idnumber, description, descriptionformat, configdata,
      timecreated, timemodified
      <grouping_groups>
        <grouping_group id>
          groupid, timeadded
    <groupingcustomfields>
      <groupingcustomfield id>
        shortname, type, value, valueformat, valuetrust, groupingid
```

## `<group>` element → source mapping

Source SQL — joins `backup_ids_temp` filtered to `'groupfinal'` (so only groups marked for inclusion):

```sql
SELECT g.* FROM {groups} g
  JOIN {backup_ids_temp} bi ON g.id = bi.itemid
 WHERE bi.backupid = ? AND bi.itemname = 'groupfinal'
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `groups.id` |
| `<name>` | `groups.name` |
| `<idnumber>` | `groups.idnumber` |
| `<description>` | `groups.description` |
| `<descriptionformat>` | `groups.descriptionformat` |
| `<enrolmentkey>` | `groups.enrolmentkey` |
| `<picture>` | `groups.picture` |
| `<visibility>` | `groups.visibility` |
| `<participation>` | `groups.participation` |
| `<timecreated>`, `<timemodified>` | same |

## `<group_member>` element → source mapping

Source (only when `userinfo`): `set_source_table('groups_members', ['groupid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `groups_members.id` |
| `<userid>` | `groups_members.userid` |
| `<timeadded>` | `groups_members.timeadded` |
| `<component>` | `groups_members.component` |
| `<itemid>` | `groups_members.itemid` |

## `<grouping>` and `<grouping_group>`

Same shape — sources are `groupings` and `groupings_groups` respectively, both gated on the `groups` setting being on.

## Source aliases

None.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `group` | `description` | `id` (group.id) | `<group><description>` body images |
| `group` | `icon` | `id` (group.id) | `<group><picture>` icon |
| `grouping` | `description` | `id` (grouping.id) | `<grouping><description>` body images |

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<group_member>` | `userfinal` | `userid` |

## Scope

We emit `<groups/>` (empty). Canvas group sets and groups don't round-trip today.
