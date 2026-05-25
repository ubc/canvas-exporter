# `mod_scorm` — `scorm.xml`

**Source:** `mod/scorm/backup/moodle2/backup_scorm_stepslib.php` →
`backup_scorm_activity_structure_step::define_structure()` (163 lines).

**Output file:** `scorm.xml`.

SCORM packages are IMS-compliant zip files (`.zip`) containing a
`imsmanifest.xml` plus content. Moodle's `mod_scorm` parses the manifest
at upload time and shreds it into a deep tree of relational tables:
`scorm_scoes` (sharable content objects — one per leaf in the manifest's
organization tree), `scorm_scoes_data` (key/value SCO settings), plus
SCORM 2004's sequencing rules (`scorm_seq_*`). The backup re-serializes
that whole tree.

The **package zip itself lives in the `package` filearea** — the
`scorm.xml` data is mostly redundant once you have the zip, but Moodle
needs it pre-populated so the package can be served before the parser
runs on restore.

## Tree

```
<activity ...>                               ← envelope (see conventions.md)
  <scorm id>
    name, scormtype, reference, intro, introformat,
    version, maxgrade, grademethod, whatgrade, maxattempt,
    forcecompleted, forcenewattempt, lastattemptlock, masteryoverride,
    displayattemptstatus, displaycoursestructure, updatefreq,
    sha1hash, md5hash, revision, launch,
    skipview, hidebrowse, hidetoc, nav, navpositionleft, navpositiontop,
    auto, popup, options, width, height,
    timeopen, timeclose, timemodified,
    completionstatusrequired, completionscorerequired,
    completionstatusallscos, autocommit

    ── SCORM Content Objects (SCOs) — one per leaf/branch in the manifest ──
    <scoes>
      <sco id>
        manifest, organization, parent, identifier, launch,
        scormtype, title, sortorder

        ── arbitrary SCO key/value data (one row per key) ──
        <sco_datas>
          <sco_data id> name, value

        ── SCORM 2004 sequencing: rule conditions ──
        <seq_ruleconds>
          <seq_rulecond id> conditioncombination, ruletype, action
            <seq_rulecond_datas>
              <seq_rulecond_data id>
                refrencedobjective, measurethreshold, operator, cond
                                                  ⚠️ `refrencedobjective` is misspelled upstream

        ── SCORM 2004 sequencing: rollup rules ──
        <seq_rolluprules>
          <seq_rolluprule id>
            childactivityset, minimumcount, minimumpercent,
            conditioncombination, action
            <seq_rollupruleconds>
              <seq_rolluprulecond id> cond, operator

        ── SCORM 2004 sequencing: objectives ──
        <seq_objectives>
          <seq_objective id>
            primaryobj, objectiveid, satisfiedbymeasure, minnormalizedmeasure
            <seq_mapinfos>
              <seq_mapinfo id>
                targetobjectiveid, readsatisfiedstatus, readnormalizedmeasure,
                writesatisfiedstatus, writenormalizedmeasure

        ── student data (gated on userinfo) ──
        <sco_tracks>
          <sco_track id> userid, attempt, element, value, timemodified
```

## `<scorm>` element → source mapping

Source: `set_source_table('scorm', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `scorm.id` | activity id |
| `<name>` | `scorm.name` | CHAR(255) |
| `<scormtype>` | `scorm.scormtype` | enum: `local`, `external`, `localsync`, `imsrepository`, `aiccurl` |
| `<reference>` | `scorm.reference` | URL or path to the package |
| `<intro>` | `scorm.intro` | TEXT |
| `<introformat>` | `scorm.introformat` | |
| `<version>` | `scorm.version` | enum: `SCORM_1.2`, `SCORM_1.3`, `SCORM_AICC` |
| `<maxgrade>` | `scorm.maxgrade` | max grade |
| `<grademethod>` | `scorm.grademethod` | enum: 0 SCOes, 1 highest, 2 average, 3 sum |
| `<whatgrade>` | `scorm.whatgrade` | enum: 0 highest, 1 average, 2 first, 3 last |
| `<maxattempt>` | `scorm.maxattempt` | int — 0 = unlimited |
| `<forcecompleted>` | `scorm.forcecompleted` | bool |
| `<forcenewattempt>` | `scorm.forcenewattempt` | enum: 0 no, 1 yes, 2 when previous complete |
| `<lastattemptlock>` | `scorm.lastattemptlock` | bool |
| `<masteryoverride>` | `scorm.masteryoverride` | bool — override grade from SCO mastery score |
| `<displayattemptstatus>` | `scorm.displayattemptstatus` | enum: 0 no, 1 my home + entry, 2 my home only, 3 entry only |
| `<displaycoursestructure>` | `scorm.displaycoursestructure` | bool |
| `<updatefreq>` | `scorm.updatefreq` | enum: 0 never, 1 every day, 2 every time |
| `<sha1hash>` | `scorm.sha1hash` | hash of the package |
| `<md5hash>` | `scorm.md5hash` | hash of the package |
| `<revision>` | `scorm.revision` | int — package revision number |
| `<launch>` | `scorm.launch` | id of the SCO to launch (sco-table id) |
| `<skipview>` | `scorm.skipview` | enum: 0 never, 1 first time, 2 always |
| `<hidebrowse>` | `scorm.hidebrowse` | bool |
| `<hidetoc>` | `scorm.hidetoc` | enum: 0 to side, 1 hidden with nav buttons, 2 hidden with no nav, 3 disabled |
| `<nav>`, `<navpositionleft>`, `<navpositiontop>` | same | nav button position |
| `<auto>` | `scorm.auto` | bool — auto-continue |
| `<popup>` | `scorm.popup` | enum: 0 same window, 1 new window |
| `<options>` | `scorm.options` | popup options string |
| `<width>`, `<height>` | same | popup dimensions |
| `<timeopen>`, `<timeclose>` | same | unix ts; 0 = none |
| `<timemodified>` | same | |
| `<completionstatusrequired>` | `scorm.completionstatusrequired` | required status bitfield |
| `<completionscorerequired>` | `scorm.completionscorerequired` | int — required score |
| `<completionstatusallscos>` | `scorm.completionstatusallscos` | bool |
| `<autocommit>` | `scorm.autocommit` | bool |

## `<sco>` element → source mapping

Source: `set_source_table('scorm_scoes', ['scorm' => backup::VAR_PARENTID], 'sortorder, id')`.

Ordering matters: `sortorder` defines the navigational order of SCOes
within an organization, and `id` is the tie-breaker. Restore relies on
this order for the manifest reconstruction.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `scorm_scoes.id` | |
| `<manifest>` | `scorm_scoes.manifest` | identifier of the parent `<manifest>` in the IMS package |
| `<organization>` | `scorm_scoes.organization` | identifier of the parent `<organization>` |
| `<parent>` | `scorm_scoes.parent` | parent SCO identifier (`/` = root of organization) |
| `<identifier>` | `scorm_scoes.identifier` | this SCO's IMS identifier |
| `<launch>` | `scorm_scoes.launch` | launch path (relative to package root) — empty for non-leaf nodes |
| `<scormtype>` | `scorm_scoes.scormtype` | `sco` (trackable) or `asset` (just content) |
| `<title>` | `scorm_scoes.title` | display title |
| `<sortorder>` | `scorm_scoes.sortorder` | int — order within parent |

## `<sco_data>` element → source mapping

Source: `set_source_table('scorm_scoes_data', ['scoid' => backup::VAR_PARENTID], 'id ASC')`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `scorm_scoes_data.id` |
| `<name>` | `scorm_scoes_data.name` |
| `<value>` | `scorm_scoes_data.value` |

Stores arbitrary per-SCO settings from the manifest
(`<adlnav:presentation>`, prerequisites, mastery score, max time
allowed, etc.) as flat name/value rows.

## `<seq_rulecond>` and `<seq_rulecond_data>` → source mapping (SCORM 2004 sequencing)

```php
$seqrulecond->set_source_table('scorm_seq_ruleconds', ['scoid' => backup::VAR_PARENTID], 'id ASC');
$seqrulecondsdata->set_source_table('scorm_seq_rulecond', ['ruleconditionsid' => backup::VAR_PARENTID], 'id ASC');
```

| XML element | Source DB column | Notes |
|---|---|---|
| `<seq_rulecond><conditioncombination>` | `scorm_seq_ruleconds.conditioncombination` | logical combinator: `all`, `any` |
| `<seq_rulecond><ruletype>` | `scorm_seq_ruleconds.ruletype` | enum: 1 pre-condition, 2 exit, 3 post-condition |
| `<seq_rulecond><action>` | `scorm_seq_ruleconds.action` | action when condition met (skip, disabled, etc.) |
| `<seq_rulecond_data><refrencedobjective>` ⚠️ | `scorm_seq_rulecond.refrencedobjective` | **misspelled in DB** (`refrenced` not `referenced`) — both column and XML element preserve the typo |
| `<seq_rulecond_data><measurethreshold>` | `scorm_seq_rulecond.measurethreshold` | NUMBER — threshold for `measure_*` conditions |
| `<seq_rulecond_data><operator>` | `scorm_seq_rulecond.operator` | enum: `not` or empty |
| `<seq_rulecond_data><cond>` | `scorm_seq_rulecond.cond` | enum: condition type (`satisfied`, `objectiveStatusKnown`, `attempted`, etc.) |

`refrencedobjective` is a known typo upstream — present in `install.xml`,
the migration scripts, and the backup. Don't fix it.

## `<seq_rolluprule>` and `<seq_rolluprulecond>` → source mapping

```php
$seqrolluprule->set_source_table('scorm_seq_rolluprule', ['scoid' => backup::VAR_PARENTID], 'id ASC');
$seqrolluprulecond->set_source_table('scorm_seq_rolluprulecond', ['rollupruleid' => backup::VAR_PARENTID], 'id ASC');
```

| XML element | Source DB column |
|---|---|
| `<seq_rolluprule><childactivityset>` | `scorm_seq_rolluprule.childactivityset` |
| `<seq_rolluprule><minimumcount>`, `<minimumpercent>` | same |
| `<seq_rolluprule><conditioncombination>` | same |
| `<seq_rolluprule><action>` | same |
| `<seq_rolluprulecond><cond>`, `<operator>` | `scorm_seq_rolluprulecond.{cond,operator}` |

## `<seq_objective>` and `<seq_mapinfo>` → source mapping

```php
$seqobjective->set_source_table('scorm_seq_objective', ['scoid' => backup::VAR_PARENTID], 'id ASC');
$seqmapinfo->set_source_table('scorm_seq_mapinfo', ['objectiveid' => backup::VAR_PARENTID], 'id ASC');
```

| XML element | Source DB column |
|---|---|
| `<seq_objective><primaryobj>` | `scorm_seq_objective.primaryobj` (bool — is primary objective) |
| `<seq_objective><objectiveid>` | `scorm_seq_objective.objectiveid` |
| `<seq_objective><satisfiedbymeasure>` | `scorm_seq_objective.satisfiedbymeasure` |
| `<seq_objective><minnormalizedmeasure>` | `scorm_seq_objective.minnormalizedmeasure` |
| `<seq_mapinfo><targetobjectiveid>` | `scorm_seq_mapinfo.targetobjectiveid` |
| `<seq_mapinfo><readsatisfiedstatus>`, `<readnormalizedmeasure>` | same |
| `<seq_mapinfo><writesatisfiedstatus>`, `<writenormalizedmeasure>` | same |

## `<sco_track>` element → source mapping (student data)

Source (only when `userinfo`):

```sql
SELECT v.id, a.userid, a.attempt, e.element, v.value, v.timemodified
  FROM {scorm_attempt} a
  JOIN {scorm_scoes_value} v ON v.attemptid = a.id
  JOIN {scorm_element} e ON e.id = v.elementid
 WHERE v.scoid = :scoid
```

| XML element | Source | Notes |
|---|---|---|
| attribute `id` | `scorm_scoes_value.id` | |
| `<userid>` | `scorm_attempt.userid` | |
| `<attempt>` | `scorm_attempt.attempt` | int — attempt number |
| `<element>` | `scorm_element.element` | CMI element name (e.g. `cmi.completion_status`, `cmi.score.scaled`) |
| `<value>` | `scorm_scoes_value.value` | per-element value |
| `<timemodified>` | `scorm_scoes_value.timemodified` | |

The CMI element names are normalised into the `scorm_element` table (so
each unique CMI key is stored once, with a row in `scorm_scoes_value`
per occurrence). The backup denormalises them back to flat `<element>`
strings.

**Note:** the old SCORM tracking table `scorm_scoes_track` (pre-4.x) is
**not** the source any more — Moodle 4.x normalised the tracking schema
into `scorm_attempt` + `scorm_scoes_value` + `scorm_element`. The
backup XML element is still `<sco_track>` for restore compatibility, but
the underlying SQL is the new shape.

## Source aliases

None. Despite the SQL using a JOIN that renames columns, no
`set_source_alias()` calls are made — the SELECT column names already
match the XML element names.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_scorm` | `intro` | `null` | `<intro>` body images |
| `mod_scorm` | `content` | `null` | extracted SCORM package files (the unzipped manifest + assets, served by `mod/scorm/loadSCO.php`) |
| `mod_scorm` | `package` | `null` | the original SCORM `.zip` blob (what was uploaded) |

The `content` and `package` fileareas are **both** needed: `package` is
the source-of-truth zip; `content` is the unzipped, browsable contents
served at runtime. Restore re-extracts `package` into `content` if
needed.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<sco_track>` | `user` | `userid` |

## Subplugin hooks

None. `mod_scorm` does not declare any subplugin trees.

## Scope

| Element | We emit? |
|---|---|
| `<scorm>` (activity-level row) | n/a — not in our emitter today |
| `<scoes>` / `<sco>` / `<sco_data>` | content (the parsed manifest) |
| `<seq_ruleconds>`, `<seq_rolluprules>`, `<seq_objectives>` (+ children) | content (SCORM 2004 sequencing) |
| `<sco_tracks>` / `<sco_track>` | student data — suppress |

For SCORM, the **`package` filearea is the load-bearing artefact** — if
we ever emit `mod_scorm`, the package zip from Canvas must be embedded
there. Without it, the activity restores with manifest metadata but no
playable content.

## Activity task

`backup_scorm_activity_task::define_my_steps()` adds one step:

1. `backup_scorm_activity_structure_step` → `scorm.xml`.

`encode_content_links()` rewrites two URL forms:

| Sentinel | Source URL pattern |
|---|---|
| `$@SCORMINDEX*<courseid>@$` | `/mod/scorm/index.php?id=<courseid>` |
| `$@SCORMVIEWBYID*<cmid>@$` | `/mod/scorm/view.php?id=<cmid>` |
