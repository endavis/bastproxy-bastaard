---
title: Runto Plugin
description: Walk to an Aardwolf area or room by keyword, with editable rules for portals, notes and start rooms
audience:
  - users
tags:
  - plugins
  - runto
  - aardwolf
---

# Runto

`plugins.bastaard.runto` is the port of the MUSHclient `bast_runto` plugin. It walks to an Aardwolf
area or room through the proxy's map, and the rules for which room to walk to are data in a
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
| `#bp.bastaard.runto.runto <area or room> [-n]` | Walk to an area (keyword, name or part of a unique name) or a room number. `-n` or `--noportal` skips portals. |
| `#bp.bastaard.runto.gr <room>` | Walk to a room number. |
| `#bp.bastaard.runto.setstart` | Make the current room the start room of its area. |

An argument that is neither an area nor a number is sent to the MUD as `runto <argument>`, and so
is an area the map has no rooms for. A room number the map does not have is reported, and nothing
is sent, because the MUD's `runto` does not take room numbers.

## How a target is chosen

For `runto <area>` the plugin takes the first step that finds a room:

1. The first unbounded clause of the area's rule that matches and has a `go` room.
2. Unless `--noportal`: a portal into the area that the character may use. Ties go to the lower
   cost, then the lower room number.
3. The one room of the area whose note is the area keyword.
4. The area's entry in `startrooms`.
5. The lowest room number of the area.

The rule applies only when the character is in another area, or in one the map does not know.
Steps 2 to 5 then pass the room they found through the whole rule, so a portal landing can still
be moved by a clause. If no step finds a room, the plugin sends `runto <area>` to the MUD.

A portal may be used when its level and tier requirement is met (`level + 10 * tier` against the
portal's level, and the tier against its tier) and, for an item portal, the character has the item.
Without a GMCP level the character counts as level 201, tier 0.

`runto <room>` and `gr <room>` look the room up, apply the rule of the room's area when the
character is in another area, and walk there.

## The rule format

The `rules` setting holds JSON text: an object from an area keyword to a list of clauses.

| Key | Meaning |
| :--- | :--- |
| `go` | The room to walk to, or `null` to keep the target. Required. |
| `from`, `to` | The clause matches target rooms from this number, up to this number. Either may be left out. |
| `item` | The clause matches only while the character has a portal item with exactly this name. |

The first clause that matches the target room wins. A clause with neither `from` nor `to` is
unbounded: it matches every room, and it is also the one used in step 1 above. When no clause
matches, the target is kept. Area keywords are lower case; a keyword in another case is folded.

A mistake is rejected with a message that says where, such as
`rules: area 'tirna' clause 1: unknown key 'gp'`.

## The ported defaults

The defaults hold every rule of the Lua plugin, so each one can be seen and changed:
`tirna`, `scarred`, `vlad`, `nottingham`, `empyrean`, `nenukon`, `cougarian`, `sahuagin`,
`darklight`, `horath`, `deathtrap`, `uplanes`, `lplanes`, `ft1`, `ruins`, `fortress`, `helegear`,
`foolish`, `lagoon`, `gauntlet`, and the item rules `sanctity`, `blackrose`, `dsr` and `paradise`.
The default `startrooms` are `mistridge`, `zodiac`, `vlad`, `tirna` and `nottingham`.

What changed from the Lua plugin:

- **Planes.** Lua's arcadia (10820-10835) and seven (10835-10869) overlapped at 10835 and the
  result depended on table order. Arcadia now ends at 10834, so 10835 goes to seven's own start.
- **`nenukon`** was defined twice and the later one won, always returning 31784.
- **`helegear`** used an undefined variable; it is ported to its intent, the target room.
- **`rebellion`** was defined and never used, so it is not a default; it is the example below.
- **Item portals.** Lua's `checkportal` created and deleted `*` portal exits as a side effect. The
  plugin never changes exits for this. The Aardwolf mapper keeps item portals you record with
  `#bp.client.mapper.portal <serial>`, and `sanctity`, `blackrose`, `dsr` and `paradise` only keep
  the target, as in Lua.
- **Notes.** Only the target area's rooms are searched for a note, and exactly one must match.
  A note on a room outside the area is not found.
- **No rule, no room.** Where Lua did nothing, the plugin sends the MUD `runto`.
- **Level check.** A portal is allowed at equal level, as the Aardwolf mapper does.

## I want to ...

### walk to an area

```text
#bp.bastaard.runto.runto aylor
```

### avoid portals

```text
#bp.bastaard.runto.runto aylor --noportal
```

### walk to a room

```text
#bp.bastaard.runto.gr 32418
#bp.bastaard.runto.runto 32418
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

A clause with `item` applies only while you have that portal item. This sends you to 16853 while
you have the heliodor shard and to 16805 otherwise:

```text
#bp.bastaard.runto.set rules '{"ruins": [{"item": "A Heliodor Shard", "go": 16853}, {"go": 16805}]}'
```

To let the walk use an item portal, record it once with `#bp.client.mapper.portal <serial>`. The
walk then uses it whenever you still have the item.

### get into Vidblain the first time

Vidblain is reached through a hole in room 11910 that has no exit on the map until you have gone
through it. The first `runto` into `vidblain`, `sendhian`, `omentor`, `imperial` or `darklight`
from outside walks to 11910 and sends `enter hole`. The plugin watches where you arrive, stores
the exit `enter hole` from 11910, and walks on to the real target. From then on the mapper paths
through the stored exit. The plugin never removes or overwrites an exit that is already known, and
fills in one that leads to `-1`.

## Design notes

- **One rule format.** The settings hold canonical JSON text, so what `set` shows can be pasted
  back. `'`, `|` and `%` are written as JSON escapes (`'`, `|`, `%`), so the text is
  safe inside single quotes, never splits on the command separator and never triggers `%{}`
  expansion. The argument limit of 8192 characters is far above the defaults.
- **Pure logic.** The rules, the target choice and the Vidblain helpers live in
  `bastaard.runto.libs` and import nothing from bastproxy; the plugin class only connects them to
  the mapper, settings and events. No decision record is needed: the design is local to this
  plugin.
