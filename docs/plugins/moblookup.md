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

For `cp` and `gq`, `n` counts from 1. A number past the end is the last mob; `0` or less is an
error. A dead campaign mob is marked `(dead)`. A location that names an area is an area; any
other location is taken as a room name, searched in every area, and is never sent to runto as
text. `qu` says `no quest` with none, reports a killed or completed quest and does not move, and
goes only for an active one.

## How a room is chosen

The mob's room name is matched exactly (case and outer spaces ignored) among the map rooms of the
area, or of every area when there is no area. Then the first step that gives a room wins:

1. Exactly one map room has the name: that room.
2. Otherwise the room where you killed the mob most (from the stat database) that is one of the
   map rooms.
3. Otherwise, when a room name was given, the lowest-numbered map room with the name.
4. Otherwise, an area: if you are already in it, you are told and nothing moves; if not, runto
   goes to the area. An area the map does not know is passed to runto as typed.

With an area and no room name, the candidates are all the map rooms of the area, and only the
kill step applies: the room where you killed the mob most that is one of them wins. Otherwise
runto goes to the area as in step 4 (steps 1 and 3 do not apply).

With no area and no room, or a room name the map lacks and no area, you are told there is nothing
to go to. The move itself is runto's `go` API, so its rules for portals, notes, start rooms and
the Vidblain hole apply, as does its `runto <area>` fallback to the MUD.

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
