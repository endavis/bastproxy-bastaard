---
title: Runto Plugin
description: Go or walk to an Aardwolf area or room by keyword, with editable rules for portals, notes and start rooms
audience:
  - users
tags:
  - plugins
  - runto
  - aardwolf
---

# Runto

`plugins.bastaard.runto` is the port of the MUSHclient `bast_runto` plugin. It walks to an Aardwolf
area or room through the proxy's map, either sending the whole path at once (`goto`) or walking it
step by step (`walk`), and the rules for which room to walk to are data in a
setting that you can edit.

## Loading

The plugin reads the Aardwolf mapper, so `bastproxy-aardwolf` has to be installed and its mapper
loaded. Loading `runto` loads what it depends on.

```text
#bp.core.pluginm.load plugins.bastaard.runto
```

The map has to hold the areas and rooms. Import a MUSHclient map with
`#bp.aardwolf.mapper.importmush` or explore the rooms.

## Commands

| Command | What it does |
| :--- | :--- |
| `#bp.bastaard.runto.goto <area or room> [-n]` | Go to an area or a room number, sending the whole path to the MUD at once, like `#bp.client.mapper.goto`. The area is a keyword (any ASCII case), or text matching exactly one area name, where `%` and `_` act as wildcards, as in SQL LIKE; an argument matching two or more names is not an area. `-n` or `--noportal` only stops the plugin from choosing a portal landing room for an area; the trip itself still uses portals and recalls, and for a room number `-n` changes nothing. The lower-case word `nop` before or after the target does the same as `-n`. |
| `#bp.bastaard.runto.walk <area or room> [-n]` | The same target choice, walking step by step, like `#bp.client.mapper.walkto`. `-n` works as for `goto`. |
| `#bp.bastaard.runto.runto <area or room> [-n]` | Another name for `goto`. |
| `#bp.bastaard.runto.setstart` | Make the current room the start room of its area. |

`gr` is gone: use `goto <room>` or `walk <room>`.

An argument that is neither an area nor a number, and an area the map has no rooms for, go to the
MUD as `runto <argument>` from Aylor recall (room 32418): see
[when the map has no room for the area](#when-the-map-has-no-room-for-the-area). A room number the map does not have is reported, and nothing
is sent, because the MUD's `runto` does not take room numbers.

## How a target is chosen

For `goto <area>` and `walk <area>` the plugin takes the first step that finds a room:

1. Unless `-n` / `--noportal`: a portal into the area that the character may use. Ties go to the lower
   cost, then the lower room number.
2. The one room in the whole map whose note is exactly the area keyword (case-sensitive, nothing
   trimmed). It is used only when exactly one room has that note, and `-n` does not skip it.
3. The area's entry in `startrooms`.
4. The area's entrance: a room of the area that has an exit from a room of a different area.
   Exits from `*` and `**` (portals and recalls) and unexplored exits (to room `-1`) do not count.
   With several entrances the plugin picks the one with the cheapest mapper path from the current
   room (portals and recalls allowed, as the walk would use them); with no path to any of them, or
   with an unknown current room, it picks the lowest-numbered entrance.
5. The lowest room of the area, when the map has no entrance for it. The lowest is the lowest uid in
   text order, so 100 comes before 99. No room is chosen when that room or the area has an empty
   name.

The room found goes through the rule of its own area when the character is in another area, or in
one the map does not know. A clause with `go: null`, or no matching clause, keeps the room, and an
unbounded `go` clause always moves it. If no step finds a room, the plugin goes to Aylor recall and
sends `runto <area>` to the MUD there.

A portal may be used when its level and tier requirement is met (`level + 10 * tier` against the
portal's level, and the tier against its tier) and, for an item portal, the character carries the item (the carried portal list).
Without a GMCP level the character counts as level 201, tier 0.

`goto <room>` and `walk <room>` look the room up, apply the rule of the room's area when the
character is in another area, and go or walk there. Doors on the way need
bastproxy-aardwolf#316; until it is in, a closed door stops either command.

## The rule format

The `rules` setting holds JSON text: an object from an area keyword to a list of clauses.

| Key | Meaning |
| :--- | :--- |
| `go` | The room to walk to, or `null` to keep the target. Required. |
| `from`, `to` | The clause matches target rooms from this number, up to this number. Either may be left out. |
| `item` | The clause matches only while the character carries a portal item with exactly this name. |

The first clause that matches the target room wins. A clause with neither `from` nor `to` is
unbounded: it matches every room. When no clause
matches, the target is kept. Area keywords are lower case; a keyword in another case is folded.

A mistake is rejected with a message that says where, such as
`rules: area 'tirna' clause 1: unknown key 'gp'`.

## The ported defaults

The defaults hold every rule of the Lua plugin, so each one can be seen and changed:
`tirna`, `scarred`, `vlad`, `nottingham`, `empyrean`, `nenukon`, `cougarian`, `sahuagin`,
`darklight`, `horath`, `deathtrap`, `uplanes`, `lplanes`, `ft1`, `ruins`, `fortress`, `helegear`,
`foolish`, `lagoon` and `gauntlet`. The four Lua `checkportal` item rules (`sanctity`, `blackrose`,
`dsr`, `paradise`) only kept the target, so they are not defaults.
The default `startrooms` are `mistridge`, `zodiac`, `vlad`, `tirna` and `nottingham`.

Notes on the ported defaults:

- **Planes.** Lua's arcadia (10820-10835) and seven (10835-10869) overlapped at 10835 and the
  result depended on table order. Arcadia now ends at 10834, so 10835 goes to seven's own start.
- **`nenukon`** was defined twice and the later one won, always returning 31784.
- **`helegear`** used an undefined variable; it is ported to its intent, the target room.
- **`rebellion`** was defined and never used, so it is not a default; it is the example below.

## Differences from the original

| Behaviour | Original | Port | Status |
| :--- | :--- | :--- | :--- |
| Vidblain | A target in `vidblain` always goes to 11910 and enters the hole, even from inside it; another Vidblain-set area goes by a hole-or-walk test on the current zone, with a Vidblain area list kept in a setting. | Through room 11910 and `enter hole`, then the rest is planned from the landing room. (#16) | Approved |
| Portals | The word `nop` drops the portal step. | `-n` or `nop` drops only the portal-landing candidate. (#16) | Approved |
| Portals | The plugin made and removed `*` portal exits to test items. | Ownership comes from the eq plugin's carried portals, which leave out the vault and keyring. A saved rule with an `item` and a null `go` still loads and keeps the target. (#16) | Approved |
| Portals | A portal needs a level strictly above the character's level plus tier times ten, and a portal with no level is skipped. | A portal at equal level is allowed, and the tier check stays. (#16) | Approved |
| Commands | `runto` (the default command), `addkey` (an empty stub), `setstart` and `gr` (go to a room number). | `goto`, `walk` and `runto`; `gr` is removed. (#16) | Approved |
| Rules | Four item rules (`sanctity`, `blackrose`, `dsr`, `paradise`). | They are removed: they only kept the target. (#16) | Approved |
| Steps | Portal, note, start room, lowest room. | The entrance step stays, and the step order stays as approved; rules now judge the chosen room. (#16) | Approved |
| Error messages | It printed debug lines, and a failed area lookup printed a not-found line before sending `runto`. | The speedwalk fallback, "room ... is not in the map", and "the current room is not known". (#16) | Approved |
| Area with no mapped room | Sent `runto <area>` from the current room. | Walks the aardwolf mapper's speedwalk for the area if one exists, else goes to Aylor recall (32418) and sends `runto <area>` on arrival; with no path to recall it reports that and sends nothing. Approved 2026-12-10, #94. | Approved |
| Surface: execution | Ran the mapper's `goto` through the client. | Uses the mapper's `goto.start` and `walk.start`, with portals and recalls enabled. (owner, 2026-12-10, #16) | Approved |
| Surface: options | Only the `nop` word, which stripped every leading and trailing `nop` (as many as the command had entries) and kept a lone one. | Adds `-n` and `--noportal`, and `strip_nop` strips every leading and trailing `nop` word but keeps a lone one. (owner, 2026-12-10, #16) | Approved |
| Surface: rules as a setting | Rules were code. | Rules are a validated, user-editable JSON setting with first-match clauses; non-digit uids behave as that model implies. (owner, 2026-12-10, #16) | Approved |
| Surface: `go` API | None. | Adds a `go` API entry point. (owner, 2026-12-10, #16) | Approved |
| Surface: errors | A room not in the map, an unmapped start room and an unfinished GMCP status were a silent no-op or a script error; a failed area lookup printed a line and ran `runto`. | A room not in the map and an unknown current room give an error; an unmapped start room fails the walk; with no GMCP level the port assumes level 201, tier 0; a failed lookup takes the #94 fallback; `setstart` takes the zone from the map area, stores a number of 1 or more and validates it. (owner, 2026-12-10, #16) | Approved |
| Surface: exits | Created a portal exit for an owned item and deleted the exit of an unowned one. | Never creates or removes an exit. (owner, 2026-12-10, #16) | Approved |
| Surface: wording | Debug `print` lines. | Messages start with `runto:`, and the plan is logged at debug level. (owner, 2026-12-10, #16) | Approved |
| Original bug: `helegear` | Tested a stale global instead of the room, so with the Gvozd portal it always returned 31721. | Keeps the rule's evident intent: the ranges around 30713 to 30748. (owner, 2026-12-10, #16) | Approved |
| Original bug: `arcadia` | `arcadia` and `seven` overlapped at 10835, resolved by table order. | `arcadia` ends at 10834, so 10835 is always `seven`. (owner, 2026-12-10, #16) | Approved |
| Arguments: numbers | A number was read with Lua `tonumber`, which also takes hex, exponent, decimal and negative forms. | Only a string of digits is a number. (owner, 2026-12-10, #16) | Approved |
| Arguments: parsing | The raw trimmed argument string. | argparse words joined by one space, so internal spaces collapse and a word starting with `-` is an option. (owner, 2026-12-10, #16) | Approved |
| Arguments: empty | An empty argument was tried as an area, then sent as `runto `. | An empty argument is rejected. (owner, 2026-12-10, #16) | Approved |
| Arguments: `goto <number>` | `gr` went straight to the room number. | `goto <number>` tries the area lookup first, then the room. (owner, 2026-12-10, #16) | Approved |
| Selection: areas | Areas came from the aarddb area table, including areas with no mapped room. | Areas come from the mapper's area list. (owner, 2026-12-10, #16) | Approved |
| Selection: case | Start-room keys, rule keys and the `r.area` match were case-sensitive. | They are case-insensitive. (owner, 2026-12-10, #16) | Approved |
| Selection: portal pick | The first matching `*` exit, with no ordering. | The lowest-cost portal into the area, then the room sort key. (owner, 2026-12-10, #16) | Approved |
| Selection: rule trigger | Compared the GMCP `room.zone` with the target room's area. | Compares the map area of the current room, and applies the rule when the current room is unknown. (owner, 2026-12-10, #16) | Approved |
| Selection: already here | Tested the room before any rule. | Tests after the rule has moved the target. (owner, 2026-12-10, #16) | Approved |
| Selection: start rooms | A saved start-room table, then a hard-coded one. | One merged `startrooms` setting that defaults to the hard-coded five. (owner, 2026-12-10, #16) | Approved |
| Selection: duplicates | `nenukon` and `helegear` were each listed twice, the function winning. | Each is listed once. (owner, 2026-12-10, #16) | Approved |

## I want to ...

### go to an area

```text
#bp.bastaard.runto.goto aylor
```

### walk to an area step by step

```text
#bp.bastaard.runto.walk aylor
```

### not pick a portal landing room

`-n` skips step 1 above for an area. The trip to the room it picks still uses portals and recalls,
like the MUSHclient plugin, whose `nop` did the same. The lower-case word `nop` before or after
the target works too:

```text
#bp.bastaard.runto.goto aylor nop
#bp.bastaard.runto.goto aylor --noportal
#bp.bastaard.runto.walk aylor -n
```

### go or walk to a room

```text
#bp.bastaard.runto.goto 32418
#bp.bastaard.runto.walk 32418
```

### set an area's start room

Stand in the room, then:

```text
#bp.bastaard.runto.setstart
```

You can also set them all at once. This replaces the whole list:

```text
#bp.bastaard.runto.set startrooms '{"mistridge": 4473, "zodiac": 15857}'
```

### see the current rules

```text
#bp.bastaard.runto.set
```

The value shown is the text you can paste back after `set rules`.

### add or change a rule

Copy the shown value and add an area to it. A setting holds one text, so the whole object is set
again. This adds `rebellion` next to `tirna`:

```text
#bp.bastaard.runto.set rules '{"rebellion": [{"from": 10330, "to": 10344, "go": 10329}], "tirna": [{"go": 20147}]}'
```

### remove a rule

Leave the area out of the object you set. This keeps one rule and drops every other:

```text
#bp.bastaard.runto.set rules '{"tirna": [{"go": 20147}]}'
```

To keep no rules at all:

```text
#bp.bastaard.runto.set rules '{}'
```

### reset the rules

```text
#bp.bastaard.runto.set rules --default
```

### use a portal item for an area

A clause with `item` applies only while you carry that portal item. This sends you to 16853 while
you have the heliodor shard and to 16805 otherwise:

```text
#bp.bastaard.runto.set rules '{"ruins": [{"item": "A Heliodor Shard", "go": 16853}, {"go": 16805}]}'
```

The Aardwolf mapper learns and tracks the portal items you carry, so there is nothing to record.
The walk uses an item portal whenever you carry the item; one in the vault or keyring does not count.

### when the map has no path

When the map has no path from the current room to the target room, and the Aardwolf mapper offers
`plugins.aardwolf.mapper:speedwalk.goto`, `goto`, `walk` and the `go` API ask it to walk the area's
speedwalk route instead, and report
`runto: no mapped path to room <room>; walking the area's speedwalk route`. This applies outside
Vidblain's hole route, which keeps its own rules. When that API is missing, the map has a path, the
current room is not known, or the API returns false, nothing changes: the normal start runs.

### when the map has no room for the area

The MUD's own `runto` only works from Aylor recall (room 32418). When the plan has no room for the
argument, the plugin tries three steps in order:

1. When the Aardwolf mapper offers `plugins.aardwolf.mapper:speedwalk.run` and it takes the area
   (the area's uid, else the text as typed), the area's speedwalk route is walked, for example
   `run 2s8e5ne7n12e` for the labyrinth, and nothing is sent to the MUD. You are told
   `runto: no mapped room for '<arg>'; walking the area's speedwalk route`.
2. In room 32418 already, `runto <arg>` is sent at once.
   Otherwise, when the map has a path to 32418, the trip goes there (`goto.start` for `goto`,
   `runto` and the `go` API's default, `walk.start` for `walk`) and `runto <arg>` is sent on the
   arrival in 32418, once. You are told
   `runto: no mapped room for '<arg>'; going to Aylor recall (32418), then sending 'runto <arg>'`.
3. With no path to 32418, no current room, or a start that fails, nothing is sent and you are told
   `runto: no mapped room for '<arg>'; no path to Aylor recall`.

Arrivals in other rooms on the way do nothing. The waiting `runto` is forgotten on a disconnect,
when a mapper walk fails, or when you start another trip.

### get into Vidblain

Vidblain is entered through a hole in room 11910. A `goto` or `walk` into `vidblain`, `sendhian`,
`omentor`, `imperial` or `darklight` from outside asks the map for its shortest path first. When
that path reaches the target another way, such as a portal, the normal `goto` or `walk` runs at
once. When the path goes through the hole (the `enter hole` exit of 11910), or the map has no path
at all, the trip goes by the hole:

1. In room 11910 already, the plugin sends `enter hole` at once.
2. Elsewhere, it sends the whole path to 11910 with `goto.start`, for `goto`, `walk` and `runto`
   alike, because the mapper picks the fastest way. If that cannot start (the current room is not
   known), you are told `runto: the current room is not known` and no trip waits.
3. On the arrival in 11910 it sends `enter hole`.
4. On the first room you arrive in that belongs to a Vidblain area it goes on from that room the
   way you asked: `goto` sends the whole path, `walk` walks it.

The path after the hole is planned from the room you land in because where the hole lands varies.
Other arrivals on the way are ignored. `-n` changes none of the legs: every path search and start uses portals and recalls. If
`goto` or `walk` cannot start from the landing room, you are told
`runto: could not start the trip to <room>` (`walk` for a walk). A trip that does not enter
Vidblain, and one that starts inside it, are not changed.

A waiting trip is forgotten on a disconnect, when a mapper walk fails, or when you start another
trip. The plugin never writes the hole exit to the map: like the MUSHclient plugin it only enters
the hole, and the route does not need the exit stored.

## APIs

| API | What it does |
| :--- | :--- |
| `plugins.bastaard.runto:go(target, whole=True, noportal=False)` | Do what `goto` (or `walk` with `whole=False`) does for an area keyword or name, or a room number: the same rules, Vidblain hole and the recall `runto <area>` fallback, and the speedwalk fallback when the map has no path. It returns `(success, lines)`, the lines being what the command would show. Other plugins, such as moblookup, move through it. |

## Design notes

- **One rule format.** The settings hold canonical JSON text, so what `set` shows can be pasted
  back. `'`, `|` and `%` are written as JSON escapes (`'`, `|`, `%`), so the text is
  safe inside single quotes, never splits on the command separator and never triggers `%{}`
  expansion. The argument limit of 8192 characters is far above the defaults.
- **Pure logic.** The rules, the target choice and the Vidblain helpers live in
  `bastaard.runto.libs` and import nothing from bastproxy; the plugin class only connects them to
  the mapper, settings and events. No decision record is needed: the design is local to this
  plugin.
