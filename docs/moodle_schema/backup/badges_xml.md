# `badges.xml`

**Source:** `backup/moodle2/backup_stepslib.php` →
`class backup_badges_structure_step::define_structure()` (lines ~918–1037 at tag `v4.5.11`).

Scheduled by `backup/moodle2/backup_final_task.class.php` lines 99–101:

```php
if ($this->get_setting_value('badges')) {
    $this->add_step(new backup_badges_structure_step('course_badges', 'badges.xml'));
}
```

**Output file:** `badges.xml` at the **.mbz root** (alongside `moodle_backup.xml`, `groups.xml`, `scales.xml`, `outcomes.xml`, `completion.xml`).

Conditional: only written when the root `badges` setting is on. Captures **course-level badges only** — the SQL filters on `badge.courseid = :courseid` and excludes archived badges (`status != BADGE_STATUS_ARCHIVED` = `!= 4`). Site-level badges (`badge.type = 1`, `courseid = NULL`) are never in a course backup.

DB tables involved: `badge`, `badge_criteria`, `badge_criteria_param`, `badge_endorsement`, `badge_alignment`, `badge_related`, `badge_manual_award` (defined in upstream `lib/db/install.xml` — Moodle ships badges in core, not as a plugin, so there's no `badges/db/install.xml`).

## Tree

```
<badges>                                  ← root
  <badge id>
    name, description,
    timecreated, timemodified,
    usercreated, usermodified,
    issuername, issuerurl, issuercontact,
    expiredate, expireperiod, type, courseid,
    message, messagesubject,
    attachment, notification, status, nextcron,
    version, language,
    imageauthorname, imageauthoremail, imageauthorurl, imagecaption

    <criteria>                            ← conditional: only if activities included
      <criterion id>
        badgeid, criteriatype, method, description, descriptionformat
        <parameters>
          <parameter id>
            critid, name, value, criteriatype

    <endorsement id>
      badgeid, issuername, issuerurl, issueremail,
      claimid, claimcomment, dateissued

    <alignments>
      <alignment id>
        badgeid, targetname, targeturl,
        targetdescription, targetframework, targetcode

    <relatedbadges>
      <relatedbadge id>
        badgeid, relatedbadgeid

    <manual_awards>                       ← student data
      <manual_award id>
        badgeid, recipientid, issuerid, issuerrole, datemet

    <tags>
      <tag id> name, rawname
```

**Conditional criteria:** the `<criteria>` subtree (and the nested `<criterion>` / `<parameters>` / `<parameter>`) is added to the tree **only when activities are included** in the backup (`!$this->task->is_excluding_activities()`). If you backup "course settings only" without activities, `<criteria>` is dropped entirely, because criteria like `BADGE_CRITERIA_TYPE_ACTIVITY` reference cmids that wouldn't exist after restore.

## `<badge>` element → source mapping

Source SQL:

```sql
SELECT *
  FROM {badge}
 WHERE courseid = :courseid
   AND status != 4              -- BADGE_STATUS_ARCHIVED
```

| XML element | Source DB column (`badge` table) | Notes |
|---|---|---|
| attribute `id` | `badge.id` | |
| `<name>` | `badge.name` | CHAR(255) |
| `<description>` | `badge.description` | TEXT |
| `<timecreated>`, `<timemodified>` | same | unix ts |
| `<usercreated>`, `<usermodified>` | same | user ids |
| `<issuername>` | `badge.issuername` | CHAR(255) |
| `<issuerurl>` | `badge.issuerurl` | CHAR(255) |
| `<issuercontact>` | `badge.issuercontact` | CHAR(255) — email of the issuer contact |
| `<expiredate>` | `badge.expiredate` | unix ts (absolute) — null if no expiry |
| `<expireperiod>` | `badge.expireperiod` | seconds after issue (relative) — null if no expiry |
| `<type>` | `badge.type` | `1` = site, `2` = course. For this file it's always `2` |
| `<courseid>` | `badge.courseid` | the parent course id |
| `<message>` | `badge.message` | TEXT — message body sent when awarded |
| `<messagesubject>` | `badge.messagesubject` | TEXT |
| `<attachment>` | `badge.attachment` | bool — attach baked badge image |
| `<notification>` | `badge.notification` | bool — send award message |
| `<status>` | `badge.status` | `0` inactive, `1` active, `2` active+locked, `3` inactive+locked, `4` archived (filtered out) |
| `<nextcron>` | `badge.nextcron` | unix ts — when cron next evaluates this badge |
| `<version>` | `badge.version` | CHAR(255) |
| `<language>` | `badge.language` | CHAR(255) — lang code |
| `<imageauthorname>`, `<imageauthoremail>`, `<imageauthorurl>` | same | CHAR(255) — Open Badges 2.0 image attribution |
| `<imagecaption>` | `badge.imagecaption` | TEXT |

## `<criterion>` element → source mapping

Only present when activities are included.

Source: `set_source_table('badge_criteria', ['badgeid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `badge_criteria.id` |
| `<badgeid>` | `badge_criteria.badgeid` |
| `<criteriatype>` | `badge_criteria.criteriatype` — int enum: `BADGE_CRITERIA_TYPE_OVERALL` (0), `_ACTIVITY` (1), `_MANUAL` (2), `_SOCIAL` (3), `_COURSE` (4), `_COURSESET` (5), `_PROFILE` (6), `_BADGE` (7), `_COHORT` (8), `_COMPETENCY` (9) |
| `<method>` | `badge_criteria.method` — `1` = all conditions, `2` = any condition |
| `<description>` | `badge_criteria.description` |
| `<descriptionformat>` | `badge_criteria.descriptionformat` |

## `<parameter>` element → source mapping

Source SQL (joins `badge_criteria_param` with its parent `badge_criteria` to expose `criteriatype`, which is the key the restore needs to know what each param is for):

```sql
SELECT cp.*, c.criteriatype
  FROM {badge_criteria_param} cp
  JOIN {badge_criteria} c ON cp.critid = c.id
 WHERE critid = :critid
```

| XML element | Source DB column / SQL | Notes |
|---|---|---|
| attribute `id` | `badge_criteria_param.id` | |
| `<critid>` | `badge_criteria_param.critid` | parent criterion id |
| `<name>` | `badge_criteria_param.name` | param key, e.g. `module_42`, `grade_42`, `field_email` |
| `<value>` | `badge_criteria_param.value` | param value |
| `<criteriatype>` | joined `badge_criteria.criteriatype` | duplicated from parent — restore needs it without re-joining |

## `<endorsement>` element → source mapping

Source: `set_source_table('badge_endorsement', ['badgeid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `badge_endorsement.id` |
| `<badgeid>` | `badge_endorsement.badgeid` |
| `<issuername>` | `badge_endorsement.issuername` |
| `<issuerurl>` | `badge_endorsement.issuerurl` |
| `<issueremail>` | `badge_endorsement.issueremail` |
| `<claimid>` | `badge_endorsement.claimid` |
| `<claimcomment>` | `badge_endorsement.claimcomment` |
| `<dateissued>` | `badge_endorsement.dateissued` |

## `<alignment>` element → source mapping

Source: `set_source_table('badge_alignment', ['badgeid' => VAR_PARENTID])`. Open Badges 2.0 alignment metadata — links the badge to an external competency/standard.

| XML element | Source DB column |
|---|---|
| attribute `id` | `badge_alignment.id` |
| `<badgeid>` | `badge_alignment.badgeid` |
| `<targetname>` | `badge_alignment.targetname` |
| `<targeturl>` | `badge_alignment.targeturl` |
| `<targetdescription>` | `badge_alignment.targetdescription` |
| `<targetframework>` | `badge_alignment.targetframework` |
| `<targetcode>` | `badge_alignment.targetcode` |

## `<relatedbadge>` element → source mapping

Source: `set_source_table('badge_related', ['badgeid' => VAR_PARENTID])`.

| XML element | Source DB column |
|---|---|
| attribute `id` | `badge_related.id` |
| `<badgeid>` | `badge_related.badgeid` |
| `<relatedbadgeid>` | `badge_related.relatedbadgeid` |

## `<manual_award>` element → source mapping (student data)

Source: `set_source_table('badge_manual_award', ['badgeid' => VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `badge_manual_award.id` | |
| `<badgeid>` | `badge_manual_award.badgeid` | |
| `<recipientid>` | `badge_manual_award.recipientid` | userid awarded the badge |
| `<issuerid>` | `badge_manual_award.issuerid` | userid who granted the award |
| `<issuerrole>` | `badge_manual_award.issuerrole` | role id under which the issuer acted |
| `<datemet>` | `badge_manual_award.datemet` | unix ts |

⚠️ **This is student data**. The element is **always present in the tree** (it's added unconditionally in `define_structure()`) — but it should only contain rows when `userinfo = 1`. Restore drops the contents on import if "include users" is off, but **the source step itself doesn't gate on `userinfo`**. If you're constructing this XML yourself for our exports, emit an empty `<manual_awards/>`.

## `<tag>` element → source mapping

Source SQL — joins through the polymorphic core tag instance system:

```sql
SELECT t.id, t.name, t.rawname
  FROM {tag} t
  JOIN {tag_instance} ti ON ti.tagid = t.id
 WHERE ti.itemtype = 'badge'
   AND ti.itemid = :badgeid
```

| XML element | Source DB column |
|---|---|
| attribute `id` | `tag.id` |
| `<name>` | `tag.name` |
| `<rawname>` | `tag.rawname` |

The `itemtype = 'badge'` literal is passed via `backup_helper::is_sqlparam('badge')`.

## Source aliases

None.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `badges` | `badgeimage` | `id` (badge.id) | the badge image PNG/SVG (and the "baked" derivative containing the assertion JSON) |

A single `annotate_files('badges', 'badgeimage', 'id')` call on `<badge>`. The file area holds the visible badge artwork plus any baked image derivatives the badge subsystem generates on award.

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<badge>` | `user` | `usercreated` |
| `<badge>` | `user` | `usermodified` |
| `<criterion>` | `badge` | `badgeid` |
| `<parameter>` | `criterion` | `critid` |
| `<endorsement>` | `badge` | `badgeid` |
| `<alignment>` | `badge` | `badgeid` |
| `<relatedbadge>` | `badge` | `badgeid` |
| `<relatedbadge>` | `badge` | `relatedbadgeid` |
| `<manual_award>` | `badge` | `badgeid` |
| `<manual_award>` | `user` | `recipientid` |
| `<manual_award>` | `user` | `issuerid` |
| `<manual_award>` | `role` | `issuerrole` |

The `criterion` itemtype is unusual — annotates back to the in-backup criterion id, used by `<parameter><critid>` remapping at restore time.

## Scope

We don't emit `badges.xml`. Canvas doesn't have a direct equivalent of Moodle badges (Canvas Badges is a separate product layered via LTI / Credly integration), and we have no mapping for badge artwork or criteria.

If/when emitted in future:

- **Course content (we'd emit):** `<badge>`, `<criteria>`/`<criterion>`/`<parameters>`/`<parameter>` (only if activities are included), `<endorsement>`, `<alignments>`/`<alignment>`, `<relatedbadges>`/`<relatedbadge>`, `<tags>`/`<tag>`, and the `badges/badgeimage` blob.
- **Student data (suppress — emit empty `<manual_awards/>`):** `<manual_award>` rows. Each row is "this user was hand-awarded this badge on this date" — pure per-user state.
- **Already implicitly out of scope:** `badge_issued` (record of every awarded badge) and `badge_criteria_met` (per-criterion completion per user). These are *not* in the backup tree at all; they're handled separately at restore-side regeneration.
