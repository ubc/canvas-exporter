# `quizaccess_seb` (Safe Exam Browser)

**Source:** `mod/quiz/accessrule/seb/backup/moodle2/backup_quizaccess_seb_subplugin.class.php` (89 lines).
Class extends `backup_mod_quiz_access_subplugin` (the local quiz-side base
in `mod/quiz/backup/moodle2/backup_mod_quiz_access_subplugin.class.php`,
itself extending `backup_subplugin`).

**Plugin family / parent class:** `backup_mod_quiz_access_subplugin` →
`backup_subplugin`. Hooked at the quiz level via
`add_subplugin_structure('quizaccess', $quiz, true)` in
`mod/quiz/backup/moodle2/backup_quiz_stepslib.php` (a parallel hook on
`$attempt` exists for per-attempt state, but `quizaccess_seb` doesn't use
it).

**Output:** A subtree inside `quiz.xml`, attached under the
`<quiz>` element:

- `<plugin_quizaccess_seb_quiz>` — wrapper produced by
  `get_recommended_name()`.
  - `<quizaccess_seb_quizsettings>` — the per-quiz SEB config row.
    - `<quizaccess_seb_template>` — the linked reusable SEB config
      template (optional; resolved by `templateid` on the parent).

⚠️ **Both inner element names are flat — no underscore inserted, no
prefix dropped.** The wrapper tag is `<quizaccess_seb_quizsettings>` (DB
table name verbatim) and the template subelement is
`<quizaccess_seb_template>`. Other parts of the Moodle backup tree drop
or rewrite the plugin prefix (compare `gradingform_rubric` → `<criteria>`)
— SEB doesn't.

`quizaccess_seb` is the **only** access rule shipped with Moodle 4.5
that has any stored data to back up. All other `quizaccess_*` rules
(password, timelimit, openclosedate, ipaddress, securewindow,
numattempts, delaybetweenattempts, offlineattempts) drive themselves
purely from columns on the `quiz` row and ship no backup subplugin
class — see `quizaccess_subplugins.md` for the catalogue.

## Tree

```
<plugin_quizaccess_seb_quiz>
  <quizaccess_seb_quizsettings>            ← per-quiz SEB settings row
    quizid, cmid, templateid,
    requiresafeexambrowser, showsebtaskbar, showwificontrol,
    showreloadbutton, showtime, showkeyboardlayout,
    allowuserquitseb, quitpassword,
    linkquitseb, userconfirmquit, enableaudiocontrol,
    muteonstartup, allowcapturecamera, allowcapturemicrophone,
    allowspellchecking, allowreloadinexam,
    activateurlfiltering, filterembeddedcontent,
    expressionsallowed, regexallowed, expressionsblocked, regexblocked,
    allowedbrowserexamkeys, showsebdownloadlink
    <quizaccess_seb_template>              ← linked SEB config template (optional)
      name, description, content, enabled, sortorder
```

The exact field list is computed dynamically by instantiating
`\quizaccess_seb\seb_quiz_settings` (and `\quizaccess_seb\template` for
the template subelement), calling `to_record()`, then **dropping
`id`, `usermodified`, and `timemodified`** (for the settings row), and
**dropping `usermodified` and `timemodified`** (for the template). That
means the field list in `.mbz` tracks the SEB plugin's own model class,
not the `install.xml` schema — if SEB ships a column upgrade, both the
PHP record class and this backup must move in lockstep, or the emitted
field list will drift.

## `<quizaccess_seb_quizsettings>` element → source mapping

Source: `set_source_table(\quizaccess_seb\seb_quiz_settings::TABLE, ['quizid' => VAR_ACTIVITYID])`.
The `TABLE` constant resolves to `quizaccess_seb_quizsettings`.

| XML element | Source DB column |
|---|---|
| `<quizid>` | `quizaccess_seb_quizsettings.quizid` |
| `<cmid>` | `quizaccess_seb_quizsettings.cmid` |
| `<templateid>` | `quizaccess_seb_quizsettings.templateid` (FK → `quizaccess_seb_template.id`) |
| `<requiresafeexambrowser>` | enum: 0 = no, 1 = manual config, 2 = template, 3 = upload `.seb`, 4 = client config |
| `<showsebtaskbar>` | bool |
| `<showwificontrol>` | bool |
| `<showreloadbutton>` | bool |
| `<showtime>` | bool |
| `<showkeyboardlayout>` | bool |
| `<allowuserquitseb>` | bool |
| `<quitpassword>` | TEXT — quit password |
| `<linkquitseb>` | TEXT — URL to load on quit |
| `<userconfirmquit>` | bool |
| `<enableaudiocontrol>` | bool |
| `<muteonstartup>` | bool |
| `<allowcapturecamera>` | bool (added in 4.x) |
| `<allowcapturemicrophone>` | bool (added in 4.x) |
| `<allowspellchecking>` | bool |
| `<allowreloadinexam>` | bool |
| `<activateurlfiltering>` | bool |
| `<filterembeddedcontent>` | bool |
| `<expressionsallowed>` | TEXT — newline / comma separated patterns |
| `<regexallowed>` | TEXT — regex |
| `<expressionsblocked>` | TEXT |
| `<regexblocked>` | TEXT |
| `<allowedbrowserexamkeys>` | TEXT — list of valid BEKs |
| `<showsebdownloadlink>` | bool |

`id`, `usermodified`, `timemodified` are **stripped** from the field list
before emission (see source comment: "We don't need to save the data
about who last modified the settings as they will be overwritten on
restore").

## `<quizaccess_seb_template>` element → source mapping

Source: `set_source_table(\quizaccess_seb\template::TABLE, ['id' => '../templateid'])`.

⚠️ **This is one of the few cases where a nested element references a
parent column directly, not the parent's row id.** The `id => '../templateid'`
param tells the restore to pull `quizaccess_seb_template` keyed by the
parent's `<templateid>` field value. Bypassing `VAR_PARENTID` here is
necessary because the parent's PK (`quizaccess_seb_quizsettings.id`) is
unrelated to the template's PK.

| XML element | Source DB column |
|---|---|
| `<name>` | `quizaccess_seb_template.name` |
| `<description>` | `quizaccess_seb_template.description` (TEXT) |
| `<content>` | `quizaccess_seb_template.content` (TEXT — the full `.seb` XML config) |
| `<enabled>` | `quizaccess_seb_template.enabled` |
| `<sortorder>` | `quizaccess_seb_template.sortorder` |

Templates are site-level: restore will reuse an existing template by
content match or insert a new one.

## Source aliases

None — every emitted element matches its DB column name verbatim.

## File areas

| Component | Area | itemid |
|---|---|---|
| `quizaccess_seb` | `filemanager_sebconfigfile` | `null` |

Annotated on `<quizaccess_seb_quizsettings>` — carries the uploaded `.seb`
config file (a binary that the SEB client reads on quiz launch). Itemid is
`null` because there's at most one config file per quiz settings row.

## Scope

| Element | We emit? |
|---|---|
| `<plugin_quizaccess_seb_quiz>` wrapper | ✅ empty wrapper — the backup framework iterates registered access subplugins for every quiz we write |
| `<quizaccess_seb_quizsettings>` row | ❌ no — Canvas has no SEB equivalent |
| `<quizaccess_seb_template>` subelement | ❌ no |
| `filemanager_sebconfigfile` file | ❌ no |

If we ever needed to enforce SEB on specific Canvas exams, populating
`<quizaccess_seb_quizsettings>` is the way — every column on
`quizaccess_seb_quizsettings` (minus `id`/`usermodified`/`timemodified`)
must appear, and `<requiresafeexambrowser>` must be a non-zero enum value.
The template subelement and `.seb` config file are optional, depending on
which `requiresafeexambrowser` enum mode the quiz uses.
