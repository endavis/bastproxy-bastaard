---
title: Moblookup Plugin
description: Find the mobs you killed and go to campaign, global quest and quest mobs
audience:
  - users
tags:
  - plugins
  - moblookup
  - aardwolf
---

# Moblookup

`plugins.bastaard.moblookup` is the port of the MUSHclient `moblookup` plugin. It lists the mobs
you have killed with the rooms you killed them in, and it takes you to a mob from its name, area
and room name, or to a campaign, global quest or quest mob.

Nothing moves on its own. Every trip starts from a command you type; the original's automatic
quest walk is not ported.

## Loading

The plugin reads the map and plugins of `bastproxy-aardwolf`, and moves through
[runto](runto.md). Loading `moblookup` loads what it depends on.

```text
#bp.core.pluginm.load plugins.bastaard.moblookup
```

The campaign (`cp`), global quest (`gq`), quest and statdb plugins are optional. A command that
needs one that is not loaded says which API is missing.

## Commands

| Command | What it does |
| :--- | :--- |
| `#bp.bastaard.moblookup.find <name>` | List the mobs you killed whose name contains the text, with the kills and the rooms. |
| `#bp.bastaard.moblookup.efind <name>` | The same for the exact name (case ignored). |
| `#bp.bastaard.moblookup.goto <mob> [area] [room]` | Go to a mob from its name, an area (keyword or name) and a room name. |
| `#bp.bastaard.moblookup.cp [n]` | Go to campaign mob `n`; the last one by default. |
| `#bp.bastaard.moblookup.gq [n]` | Go to global quest mob `n`; the last one by default. |
| `#bp.bastaard.moblookup.qu` | Go to the quest target. |

Put a name with spaces in quotes: `goto 'a moss gnarl' 'The Mossy Wood' 'A Quiet Glade'`.

For `cp` and `gq`, `n` counts from 1. A number past the end is the last mob, and so is text that
is not a number. `0` or less, and a number that is not whole such as `2.5`, is an error. A dead
campaign mob is marked `(dead)`. The location of the mob goes through the same rules as `goto`
with that location as the area: a location that is no area is taken as a room name. `qu` says
`no quest` with none, and otherwise goes to the target's area and room whatever the state of the
quest (killed and completed included).

## How a room is chosen

The area text is looked up first. An exact area name (case ignored) wins; otherwise the first
area, in the mapper's area list order, whose keyword contains the text (case ignored). Text that
matches no area is the room name instead, replacing any room name given, and there is no area.
Runto never gets that text as an area.

The room name has its colour codes taken off, and is matched exactly and case-sensitively among
the map rooms of the area, or of every area when there is no area. Then the first step that gives
a room wins:

1. Exactly one map room has the name: that room.
2. Otherwise the room where you killed the mob most (from the stat database) that is one of the
   map rooms.
3. Otherwise, with an area, the lowest-numbered map room with the name. With no area nothing
   moves: the matching rooms are listed, lowest number first, each with its number, name and
   area.
4. Otherwise, an area: if you are already in it, you are told and nothing moves; if not, runto
   goes to the area.

With an area and no room name, the candidates are all the map rooms of the area. An area with
exactly one map room goes to that room. With several, only the kill step applies: the room where
you killed the mob most that is one of them wins; otherwise runto goes to the area as in step 4.

With no room named in the map and no area, you are told there is nothing to go to. The move
itself is runto's `go` API, so its rules for portals, notes, start rooms and the Vidblain hole
apply, as does its `runto <area>` fallback to the MUD.

## I want to ...

### see where I killed a mob

```text
#bp.bastaard.moblookup.find gnarl
#bp.bastaard.moblookup.efind 'a moss gnarl'
```

### go to a mob

```text
#bp.bastaard.moblookup.goto 'a moss gnarl' 'The Mossy Wood' 'A Quiet Glade'
#bp.bastaard.moblookup.goto 'a moss gnarl' mosswood
```

### go to a campaign or global quest mob

```text
#bp.bastaard.moblookup.cp
#bp.bastaard.moblookup.cp 2
#bp.bastaard.moblookup.gq 1
```

### go to the quest target

```text
#bp.bastaard.moblookup.qu
```

### keep the old aliases

The `cpm`, `gqm` and `qum` aliases are not created for you. Add them with the aliases plugin:

```text
#bp.client.aliases.add cpm #bp.bastaard.moblookup.cp %*
#bp.client.aliases.add gqm #bp.bastaard.moblookup.gq %*
#bp.client.aliases.add qum #bp.bastaard.moblookup.qu
```

## Differences from the original

- No automatic quest walk: nothing moves on its own.
- Moves go through runto, including its speedwalk fallback.
- Data comes through APIs (the mapper's area list, statdb, the cp, gq and quest plugins), not
  the original's databases.
- The `cpm`, `gqm` and `qum` aliases are not created.
- `find` and `efind` differ until statdb has an API for what the original reads.
- A message replaces the original's Lua error for a `0`, negative or empty-list index of `cp`
  or `gq`, a fractional one, and for missing quest data.

## Design notes

- **Data through APIs only.** Mobs left come from `plugins.aardwolf.cp:mobs.left.get` and
  `plugins.aardwolf.gq:mobs.left.get`, the kill rooms from
  `plugins.aardwolf.statdb:mobkills.rooms.get`, the target from
  `plugins.aardwolf.quest:target.get`, and rooms and areas from the core mapper. The plugin
  imports no other plugin and opens no database.
- **Moves through runto.** It never calls the mapper's `goto.start` or `walk.start`, so runto's
  per-area rules apply. runto gained the `plugins.bastaard.runto:go` API for this, so a room the map has no path to gets runto's speedwalk fallback too.
- **Pure logic.** The name matching, room choice and kill grouping live in
  `bastaard.moblookup.libs` and import nothing from bastproxy. No decision record is needed: it is
  a plugin port following the existing pattern.
