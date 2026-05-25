# `mod_chat` — `chat.xml`

**Source:** `mod/chat/backup/moodle2/backup_chat_stepslib.php` →
`backup_chat_activity_structure_step::define_structure()` (67 lines).

**Output file:** `chat.xml`.

A real-time chat room. Settings (`<chat>`) are content; the
`<messages>` log is student data and suppressed. **Two source aliases**
here — both around the word "system" / "message" being reserved.

## Tree

```
<activity ...>                          ← envelope (see conventions.md)
  <chat id>
    name, intro, introformat, keepdays, studentlogs,
    chattime, schedule, timemodified

    ── student-only subtree (gated on userinfo) ──
    <messages>
      <message id>
        userid, groupid, system, message_text, timestamp
                          ↑ alias of `issystem`   ↑ alias of `message`
```

## `<chat>` element → source mapping

Source: `set_source_table('chat', ['id' => backup::VAR_ACTIVITYID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `chat.id` | activity id |
| `<name>` | `chat.name` | CHAR(255) |
| `<intro>` | `chat.intro` | TEXT — room description |
| `<introformat>` | `chat.introformat` | |
| `<keepdays>` | `chat.keepdays` | int — days to retain transcripts (0 = forever) |
| `<studentlogs>` | `chat.studentlogs` | bool — students can view past sessions |
| `<chattime>` | `chat.chattime` | unix ts of next scheduled session |
| `<schedule>` | `chat.schedule` | enum 0–4: no schedule / one-off / daily / weekly / ? |
| `<timemodified>` | `chat.timemodified` | |

## `<message>` element → source mapping

Source (only when `userinfo`):
`set_source_table('chat_messages', ['chatid' => backup::VAR_PARENTID])`.

| XML element | Source DB column | Notes |
|---|---|---|
| attribute `id` | `chat_messages.id` | |
| `<userid>` | `chat_messages.userid` | |
| `<groupid>` | `chat_messages.groupid` | |
| **`<system>`** ⚠️ | **`chat_messages.issystem`** | **alias** — DB column is `issystem`; XML is `<system>` |
| **`<message_text>`** ⚠️ | **`chat_messages.message`** | **alias** — DB column is `message`; XML is `<message_text>` (avoids a `<message>` inside a `<message>`) |
| `<timestamp>` | `chat_messages.timestamp` | |

## Source aliases

| Where | DB column | XML element | Reason |
|---|---|---|---|
| `<message>` | `chat_messages.message` | `<message_text>` | "It is not cool to have two tags with same name" — parent already named `<message>` |
| `<message>` | `chat_messages.issystem` | `<system>` | Historical compatibility; `system` is a reserved word in MySQL 8.0.3+, but the alias predates that and is kept for legacy reasons |

Note the direction: the XML element name `<system>` is the one
introduced by the alias even though it collides with the SQL reserved
word — restore reads `<system>` and writes to `chat_messages.issystem`.

## File annotations

| Component | Area | itemid | Used by |
|---|---|---|---|
| `mod_chat` | `intro` | `null` | `<intro>` body images |

No file areas on messages (chat messages are plain text).

## ID annotations

| Element | itemtype | field |
|---|---|---|
| `<message>` | `user` | `userid` |
| `<message>` | `group` | `groupid` |

## Scope

| Element | We emit? |
|---|---|
| `<chat>` (activity-level row) | ✅ yes — content |
| `<messages>` / `<message>` | ❌ no — student data, gated on `userinfo` upstream too |

Canvas has no real-time chat equivalent. If Canvas chat is ever
exported, settings would be defaulted (`schedule=0`, `keepdays=0`); we
have no plans to emit this today.

## Activity task

`backup_chat_activity_task` adds one step writing `chat.xml`. No
subplugins, no extra settings.

`encode_content_links()` rewrites two URL forms:

| Sentinel | Source URL |
|---|---|
| `$@CHATINDEX*<cmid>@$` | `/mod/chat/index.php?id=<cmid>` |
| `$@CHATVIEWBYID*<cmid>@$` | `/mod/chat/view.php?id=<cmid>` |

We don't run the encoder on the export side.
