# `mod_quiz` access-rule subplugins (`quizaccess_*`)

> **See per-subplugin detail:** `quizaccess_seb.md` (the only access
> rule with stored data — the other eight have no backup file). This
> file is the family overview / catalogue of which rules ship a backup
> class.

Subplugins of `mod_quiz` extend the `<quiz>` element (and per-attempt
`<attempt>` element) with their own settings subtrees. Each access rule
*may* ship a `backup_quizaccess_<rule>_subplugin.class.php`, but most
core rules **don't** — their behaviour is driven purely from existing
columns on `mod_quiz` (password, timelimit, etc.) and there's nothing
extra to store.

**Hook points (from `mod/quiz/backup/moodle2/backup_quiz_stepslib.php`):**

```php
$this->add_subplugin_structure('quizaccess', $quiz, true);     // hooks under <quiz>
$this->add_subplugin_structure('quizaccess', $attempt, true);  // hooks under <attempt>
```

**Wrapper naming:** `<plugin_quizaccess_<name>_quiz>` and `<plugin_quizaccess_<name>_attempt>`.

## Coverage at v4.5.11

| Subplugin | Has backup file? | What it stores |
|---|---|---|
| `quizaccess_delaybetweenattempts` | ❌ | none — driven by `quiz.delay1` / `quiz.delay2` |
| `quizaccess_ipaddress` | ❌ | none — driven by `quiz.subnet` |
| `quizaccess_numattempts` | ❌ | none — driven by `quiz.attempts` (the column) |
| `quizaccess_offlineattempts` | ❌ | none — driven by `quiz.allowofflineattempts` |
| `quizaccess_openclosedate` | ❌ | none — driven by `quiz.timeopen` / `quiz.timeclose` |
| `quizaccess_password` | ❌ | none — driven by `quiz.password` |
| `quizaccess_securewindow` | ❌ | none — driven by `quiz.browsersecurity = 'securewindow'` |
| `quizaccess_timelimit` | ❌ | none — driven by `quiz.timelimit` |
| `quizaccess_seb` | ✅ | Safe Exam Browser config (own tables + a SEB `.seb` config file) |

For the eight rules with no backup file, restore re-derives the rule's
behaviour from the `<quiz>` columns on read. There's nothing for our
emitter to do — we just need the relevant column populated correctly on
`<quiz>` and the rule activates itself.

---

## `quizaccess_seb` — the only one with stored data

**Source:** `mod/quiz/accessrule/seb/backup/moodle2/backup_quizaccess_seb_subplugin.class.php` (89 lines).

Class extends `backup_mod_quiz_access_subplugin` (the local base class
in `mod/quiz/backup/moodle2/backup_mod_quiz_access_subplugin.class.php`).

### Tree

```
<plugin_quizaccess_seb_quiz>
  <quizaccess_seb_quizsettings>          ← per-quiz SEB settings row
    quizid, cmid, templateid,
    requiresafeexambrowser, showsebtaskbar, showwificontrols,
    showreloadbutton, showtime, showkeyboardlayout,
    allowuserquitseb, quitpassword,
    linkquitseb, userconfirmquit, enableaudiocontrol,
    muteonstartup, allowspellchecking, allowreloadinexam,
    activateurlfiltering, filterembeddedcontent,
    expressionsallowed, regexallowed, expressionsblocked, regexblocked,
    showsebdownloadlink, browserexamkeys, sebconfigfile, allowedbrowserexamkeys,
    suppressserveroverridelink
    <quizaccess_seb_template>             ← linked SEB config template (optional)
      id, name, description, content, enabled, sortorder
```

### Element → source mapping

Source: `set_source_table(quizaccess_seb\seb_quiz_settings::TABLE, ['quizid' => VAR_ACTIVITYID])`. The columns come from `quizaccess_seb_quizsettings` (table name from the `TABLE` constant). `usermodified` and `timemodified` are stripped out of the field list before emitting.

The template subelement uses the SEB-specific `id => '../templateid'` source param — restore reads the parent's `<templateid>` field to know which template row to pull (one of the few cases where a backup nested element references a parent field directly, not the parent's id).

### File areas

| Component | Area | itemid |
|---|---|---|
| `quizaccess_seb` | `filemanager_sebconfigfile` | `null` |

Carries the uploaded `.seb` config file (a binary that SEB clients read on quiz launch).

### Scope

We don't use SEB. We don't emit this subtree.

---

## What we emit

For every quiz we write, we emit empty wrappers for the access rules
that *would* hook in if they were configured:

```xml
<plugin_quizaccess_..._quiz>
  <!-- empty -->
</plugin_quizaccess_..._quiz>
```

Most of these are inert anyway (no stored data). For `seb`, we
deliberately leave it empty because Canvas doesn't have SEB equivalents.

If you ever need to *populate* SEB settings (e.g., to enforce SEB on
specific Canvas exams), follow the `<quizaccess_seb_quizsettings>`
structure above — every field on `quizaccess_seb_quizsettings` needs to
appear with the appropriate value.
