# `grading.xml` — advanced grading methods

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_activity_grading_structure_step::define_structure()` (lines
~2725–2801 at tag `v4.5.11`).

**Output file:** `grading.xml` per activity that supports
`FEATURE_ADVANCED_GRADING`. In our scope that's **`mod_assign` only** —
quizzes use the per-question marks model, not advanced grading.

The file lives alongside the per-activity XMLs (`assign.xml`,
`grades.xml`, etc.) inside `activities/assign_<n>/` of the .mbz. It's
produced automatically by the core grading step whenever the activity
declares `FEATURE_ADVANCED_GRADING` — you don't add a step in
`backup_assign_activity_task::define_my_steps()` for it.

## Tree

```
<areas>                                  ← root (no extra envelope)
  <area id>
    areaname, activemethod
    <definitions>
      <definition id>
        method, name, description, descriptionformat, status,
        timecreated, timemodified, options
        <plugin_gradingform_<form>_definition>   ← form-specific subtree
          …                                      ← see gradingform_rubric.md / gradingform_guide.md
        <instances>                              ← per-grader filled-in rubric/guide for one student
          <instance id>
            raterid, itemid, rawgrade, status, feedback,
            feedbackformat, timemodified
            <plugin_gradingform_<form>_instance> ← form-specific filling
              …
```

## `<area>` element → source mapping

Source: `set_source_table('grading_areas', ['contextid' => VAR_CONTEXTID, 'component' => sqlparam('mod_<modname>')])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `grading_areas.id` | |
| `<areaname>` | `grading_areas.areaname` | the gradable item key — for assign, always `submissions` |
| `<activemethod>` | `grading_areas.activemethod` | the method currently in use (`rubric`, `guide`, or `null` if simple grading) |

## `<definition>` element → source mapping

Source: `set_source_table('grading_definitions', ['areaid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `grading_definitions.id` | |
| `<method>` | `grading_definitions.method` | `rubric`, `guide`, etc. — **drives which `<plugin_gradingform_<m>_definition>` element appears**; the form's plugin checks this via XPath `../../method` |
| `<name>` | `grading_definitions.name` | display name |
| `<description>` | `grading_definitions.description` | TEXT |
| `<descriptionformat>` | `grading_definitions.descriptionformat` | |
| `<status>` | `grading_definitions.status` | int — 10 draft, 20 ready |
| `<timecreated>`, `<timemodified>` | same | |
| `<options>` | `grading_definitions.options` | JSON-encoded form-level options (e.g. `lockzeropoints`, `showdescriptionteacher`) |

## `<instance>` element → source mapping

Source (only when `userinfo`): `set_source_table('grading_instances', ['definitionid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `grading_instances.id` |
| `<raterid>` | `grading_instances.raterid` |
| `<itemid>` | `grading_instances.itemid` (id of the assign_grade row this filling scored) |
| `<rawgrade>` | `grading_instances.rawgrade` |
| `<status>` | `grading_instances.status` |
| `<feedback>`, `<feedbackformat>` | same |
| `<timemodified>` | `grading_instances.timemodified` |

We don't emit `<instance>` rows (no per-student grading data in scope).

## Plugin hook order

```php
$this->add_plugin_structure('local', $area, true);             // local plugins on area
$this->add_plugin_structure('gradingform', $definition, true); // form-specific definition subtree(s)
$this->add_plugin_structure('local', $definition, true);       // local plugins on definition
$this->add_plugin_structure('gradingform', $instance, false);  // form-specific instance subtree
$this->add_plugin_structure('local', $instance, true);         // local plugins on instance
```

⚠️ **Order matters here** — the comment in source explicitly warns
"beware - the order of how gradingform plugins structures are attached
is important". Stick to this sequence in any custom emitter.

The `gradingform` hook expands at *both* `<definition>` (the rubric/guide
template) and `<instance>` (one grader's fill-in for one student). Each
gradingform plugin defines `define_definition_plugin_structure()` and
`define_instance_plugin_structure()` separately — see the per-plugin
docs.

## Source aliases

None at this level.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `grading` | `description` | `id` (definition row id) | `<definition><description>` body images |

The `grading` component (no plugin prefix) is used because the file area
belongs to core grading, not to a specific form. Form-specific plugins
declare their own areas if they need to (rubric and guide currently
declare none, per the "one day when remark field supports embedded
files" comments in their source).

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<instance>` | `user` | `raterid` |

## Scope

| Element | We emit? |
|---|---|
| `<area>` | ✅ yes — one per assign activity that uses advanced grading |
| `<definition>` | ✅ yes — the rubric/guide template |
| `<plugin_gradingform_*_definition>` | ✅ yes — form-specific template content (criteria, levels, comments) |
| `<instances>` / `<instance>` / `<plugin_gradingform_*_instance>` | ❌ no — student grading data |

## Activity task wiring

The `backup_activity_grading_structure_step` is added to every activity
task automatically by the parent `backup_activity_task`'s standard step
list — it's gated by `execute_condition()` which checks
`plugin_supports('mod', $modname, FEATURE_ADVANCED_GRADING, false)`. So
assign produces `grading.xml`; quiz, forum, label, page, url, resource
do not.
