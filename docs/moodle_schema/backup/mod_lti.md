# `mod_lti` — `lti.xml`

**Source:** `mod/lti/backup/moodle2/backup_lti_stepslib.php` →
`backup_lti_activity_structure_step::define_structure()` (265 lines).

**Output file:** `lti.xml`.

External Tool / LTI launch activity. Backs up the activity instance, the
matched LTI tool type (if any), its config (including encrypted secrets),
optional LTI 2 tool-proxy + per-activity tool settings, course-visibility
overrides, and (when userinfo) submission grade rows.

LTI 1.1 vs 1.3 vs 2.0 affect which sub-trees are populated:

- All LTI versions: `<lti>` + (optionally) `<ltitype>`.
- LTI 1.1 / 1.3 site-tools: `<ltitype>` is **stripped to `id/course/name/toolproxyid`** because secrets in site-level tool config aren't safe to ship in a course backup — see `retrieve_lti_type()`.
- LTI 1.3 / 2.0 with config keys: `<ltitypesconfigs>` carries plaintext + encrypted entries.
- LTI 2.0 only: `<ltitoolproxy>` + `<ltitoolsettings>` populated.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <lti id>
    name, intro, introformat, timecreated, timemodified,
    typeid, toolurl, securetoolurl, preferheight, launchcontainer,
    instructorchoicesendname, instructorchoicesendemailaddr,
    instructorchoiceacceptgrades, instructorchoiceallowroster,
    instructorchoiceallowsetting,
    grade, instructorcustomparameters,
    debuglaunch, showtitlelaunch, showdescriptionlaunch,
    icon, secureicon,
    resourcekey (encrypted), password (encrypted)

    ── matched tool type (optional; sanitised for site tools) ──
    <ltitype id>
      name, baseurl, tooldomain, state, course, coursevisible,
      ltiversion, clientid, toolproxyid, enabledcapability, parameter,
      icon, secureicon, createdby, timecreated, timemodified, description

      <ltitypesconfigs>
        <ltitypesconfig id> name, value                        ← plaintext config rows
        <ltitypesconfigencrypted id> name, value (encrypted)   ← `password`, `resourcekey` rows
      <ltitoolproxy id>                                        ← LTI 2 only
        <ltitoolsettings>
          <ltitoolsetting id> settings, timecreated, timemodified

    ── per-attempt submissions (student data — gated on userinfo) ──
    <ltisubmissions>
      <ltisubmission id>
        userid, datesubmitted, dateupdated, gradepercent,
        originalgrade, launchid, state

    ── course-visibility override (LTI 1.3) ──
    <lticoursevisible id> typeid, courseid, coursevisible

  ── subplugin hooks ──
  <subplugin_ltisource_*>...                                   ← from add_subplugin_structure('ltisource', $lti, true)
  <subplugin_ltiservice_*>...                                  ← from add_subplugin_structure('ltiservice', $lti, true)
```

## `<lti>` element → source mapping

Source: `set_source_array([$DB->get_record('lti', ['id' => activityid])])` —
single row pulled directly via PHP, not `set_source_table`. Functionally
identical to `set_source_table('lti', ['id' => VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `lti.id` | activity id |
| `<name>` | `lti.name` | CHAR(255) |
| `<intro>` | `lti.intro` | TEXT |
| `<introformat>` | `lti.introformat` | |
| `<timecreated>`, `<timemodified>` | same | unix ts |
| `<typeid>` | `lti.typeid` | FK → `lti_types.id`; 0 = ad-hoc tool with `toolurl` filled inline |
| `<toolurl>` | `lti.toolurl` | CHAR(1333) — launch URL |
| `<securetoolurl>` | `lti.securetoolurl` | CHAR(1333) — HTTPS variant |
| `<preferheight>` | `lti.preferheight` | int — iframe height hint |
| `<launchcontainer>` | `lti.launchcontainer` | int — 1 default, 2 embed, 3 new window, 4 existing |
| `<instructorchoicesendname>` | `lti.instructorchoicesendname` | bool — privacy: share user name |
| `<instructorchoicesendemailaddr>` | same | bool — privacy: share email |
| `<instructorchoiceacceptgrades>` | same | bool — accept gradebook callbacks |
| `<instructorchoiceallowroster>` | same | bool — share roster |
| `<instructorchoiceallowsetting>` | same | bool — share tool settings |
| `<grade>` | `lti.grade` | int — max grade |
| `<instructorcustomparameters>` | `lti.instructorcustomparameters` | TEXT — `key=value` lines |
| `<debuglaunch>` | `lti.debuglaunch` | bool |
| `<showtitlelaunch>`, `<showdescriptionlaunch>` | same | bool |
| `<icon>`, `<secureicon>` | same | URL strings |
| `<resourcekey>` ⚠️ | `lti.resourcekey` | `encrypted_final_element` — encrypted with site-private key on backup, decrypted on restore |
| `<password>` ⚠️ | `lti.password` | `encrypted_final_element` — LTI 1.1 OAuth secret |

## `<ltitype>` element → source mapping

Source: `set_source_array([$ltitypedata])` where `$ltitypedata` comes
from `retrieve_lti_type($ltirecord)`, which:

1. Returns `null` if `lti.typeid == 0` (ad-hoc tool).
2. Loads `lti_types` row keyed by `lti.typeid`.
3. If the type belongs to `SITEID` (site-wide tool), **nulls out every column except** `id`, `course`, `name`, `toolproxyid`. Site-tool secrets are intentionally not backed up.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `lti_types.id` | |
| `<name>` | `lti_types.name` | |
| `<baseurl>` | `lti_types.baseurl` | nulled for site tools |
| `<tooldomain>` | `lti_types.tooldomain` | nulled for site tools |
| `<state>` | `lti_types.state` | int — 1 configured, 2 pending, 3 rejected |
| `<course>` | `lti_types.course` | course id where the type lives (`SITEID` for site tools) |
| `<coursevisible>` | `lti_types.coursevisible` | int — 0 hidden, 1 link selection, 2 preconfigured tool |
| `<ltiversion>` | `lti_types.ltiversion` | string — `LTI-1p0` / `LTI-1p3` / `LTI-2p0` |
| `<clientid>` | `lti_types.clientid` | LTI 1.3 client_id |
| `<toolproxyid>` | `lti_types.toolproxyid` | LTI 2 only |
| `<enabledcapability>` | `lti_types.enabledcapability` | LTI 2 capabilities |
| `<parameter>` | `lti_types.parameter` | LTI 2 query params |
| `<icon>`, `<secureicon>` | same | URL strings |
| `<createdby>` | `lti_types.createdby` | userid |
| `<timecreated>`, `<timemodified>` | same | |
| `<description>` | `lti_types.description` | TEXT |

## `<ltitypesconfig>` (plaintext) → source mapping

Source (only when `$ltitypedata->baseurl` is set, i.e. NOT a sanitised
site tool):

```sql
SELECT id, name, value
  FROM {lti_types_config}
 WHERE typeid = :typeid
   AND name <> 'password'
   AND name <> 'resourcekey'
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `lti_types_config.id` |
| `<name>` | `lti_types_config.name` |
| `<value>` | `lti_types_config.value` |

## `<ltitypesconfigencrypted>` → source mapping

Source (same gate):

```sql
SELECT id, name, value
  FROM {lti_types_config}
 WHERE typeid = :typeid
   AND (name = 'password' OR name = 'resourcekey')
```

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `lti_types_config.id` | |
| `<name>` | `lti_types_config.name` | (one of `password`, `resourcekey`) |
| `<value>` ⚠️ | `lti_types_config.value` | `encrypted_final_element` — encrypted at backup time |

## `<ltitoolproxy>` → source mapping

Source: `set_source_array([['id' => $ltitypedata->toolproxyid]])` if
the matched type has a `toolproxyid`; else `set_source_array([])` (empty,
the element disappears).

| XML element | Source |
|---|---|
| attribute `id` | `lti_types.toolproxyid` (the proxy id) |

Note: only the **id** is emitted. The full `lti_tool_proxies` row is not
backed up — restore expects to match the proxy by id (or its guid) on
the destination site, or fail.

## `<ltitoolsetting>` → source mapping

Source (only when toolproxyid is set):

```sql
SELECT *
  FROM {lti_tool_settings}
 WHERE toolproxyid = :tpid
   AND course = :courseid
   AND coursemoduleid = :modid
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `lti_tool_settings.id` |
| `<settings>` | `lti_tool_settings.settings` (LTI 2 settings JSON blob) |
| `<timecreated>`, `<timemodified>` | same |

## `<ltisubmission>` → source mapping

Source (only when `$userinfo`): `set_source_table('lti_submission', ['ltiid' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `lti_submission.id` |
| `<userid>` | `lti_submission.userid` |
| `<datesubmitted>`, `<dateupdated>` | same | unix ts |
| `<gradepercent>` | `lti_submission.gradepercent` |
| `<originalgrade>` | `lti_submission.originalgrade` |
| `<launchid>` | `lti_submission.launchid` |
| `<state>` | `lti_submission.state` |

## `<lticoursevisible>` → source mapping

Source: `set_source_array([$lticoursevisibledata])` from
`retrieve_lti_coursevisible()`, which loads
`lti_coursevisible` keyed on `(typeid, courseid)`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `lti_coursevisible.id` |
| `<typeid>` | `lti_coursevisible.typeid` |
| `<courseid>` | `lti_coursevisible.courseid` |
| `<coursevisible>` | `lti_coursevisible.coursevisible` |

## Source aliases

None — `mod_lti` doesn't use `set_source_alias`. The encrypted fields
(`resourcekey`, `password`, plus the encrypted config `value`) are
declared as `encrypted_final_element` objects in the element list, which
is a *different* mechanism — the element name matches the column, the
value gets cipher-wrapped.

## File areas

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_lti` | `intro` | `null` | `<intro>` body images |

No file areas on `<ltitype>` or sub-elements — tool icons are URL refs,
not stored files.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<ltitype>` | `user` | `createdby` |
| `<ltitype>` | `course` | `course` |
| `<ltisubmission>` | `user` | `userid` |

## Subplugin hooks

```php
$this->add_subplugin_structure('ltisource', $lti, true);
$this->add_subplugin_structure('ltiservice', $lti, true);
```

Two subplugin families hang off `<lti>`. None ship populated structure in
core; third-party subplugins (e.g. Canvas's grade-service helpers) may
contribute. We emit empty wrappers.

## Scope

| Element | We emit? |
|---|---|
| `<lti>` (activity-level row) | ✅ yes — content. **But:** `<resourcekey>` and `<password>` are encrypted with the *site* private key. A backup decrypted in a different Moodle install gets garbage; if our target install differs, restore expects the operator to re-enter secrets. |
| `<ltitype>` + `<ltitypesconfigs>` | ⚠️ depends — if Canvas's LTI tool already exists site-wide on the destination Moodle, **don't emit `<ltitype>`** (let restore match by url/clientid). Emitting a duplicate creates a course-level shadow type. |
| `<ltitoolproxy>` / `<ltitoolsettings>` | ❌ no — LTI 2 is rarely used; not part of our scope |
| `<ltisubmissions>` / `<ltisubmission>` | ❌ no — student data (gated on `$userinfo`) |
| `<lticoursevisible>` | ⚠️ optional — only meaningful for LTI 1.3 with course-scoped visibility overrides |

Canvas-side: Canvas exports External Tool placements as IMSCC
`basiclti.xml` in the cartridge. Mapping that to `<lti>` is the
emitter's job; the launch URL and custom parameters land in `<toolurl>`
and `<instructorcustomparameters>`. We default `typeid` to `0`
(ad-hoc) and leave `<ltitype>` empty unless we know a matching
site-wide tool exists on the target.

## Activity task

`backup_lti_activity_task::define_my_steps()` adds one step
(`backup_lti_activity_structure_step` → `lti.xml`).

`encode_content_links()` rewrites two URL forms:

- `/mod/lti/index.php?id=` → `$@LTIINDEX*<id>@$`
- `/mod/lti/view.php?id=` → `$@LTIVIEWBYID*<id>@$`
