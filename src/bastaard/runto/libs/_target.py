"""Pure target choice: which room an ``runto <area>`` or ``runto <room>`` walks to."""

import re
import string
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, Literal, Protocol

from ._rules import Clause, apply_rule

# The level, tier and serial checks mirror the Aardwolf mapper (aardwolf.mapper.libs) so runto
# never picks a portal the mapper's requirement callback would then refuse; runto reads exits
# itself, so it must check them too.
ANYWHERE = ("*", "**")  # exits that leave from anywhere: portals and recalls
DEFAULT_LEVEL = 201  # assumed when GMCP gives no level
DEFAULT_TIER = 0  # assumed when GMCP gives no tier
TIER_LEVELS = 10  # a tier counts as this many levels
NOPORTAL_WORD = "nop"  # as a word of the command, the same as -n

Action = Literal["walk", "here", "mud", "missing"]
Via = Literal["portal", "note", "start", "entrance", "lowest", "room", ""]


class MapView(Protocol):
    """What the target choice reads from the map and the character."""

    def areas(self) -> list[dict[str, Any]]:
        """Return the areas, each with ``uid`` (the keyword) and ``name``."""
        ...

    def room(self, uid: str) -> dict[str, Any] | None:
        """Return a room (with ``area``), or None."""
        ...

    def rooms_in(self, area: str) -> list[str]:
        """Return the uids of the rooms of an area."""
        ...

    def note_rooms(self, text: str) -> list[str]:
        """Return the uids of every mapped room whose note equals ``text``.

        The match is exact: case-sensitive, and the note is not trimmed.
        """
        ...

    def portals(self) -> list[dict[str, Any]]:
        """Return the exits that leave from ``*``."""
        ...

    def entrances(self, area: str) -> list[str]:
        """Return the uids of the area's rooms that have an exit from a room of another area.

        Exits from ``*`` and ``**`` and unexplored exits (touid ``-1``) do not count.
        """
        ...

    def path_cost(self, start: str, target: str) -> float | None:
        """Return the cost of the mapper's path (portals and recalls allowed), or None."""
        ...

    def owns_item(self, name: str) -> bool:
        """Return True when the character carries a portal item with this name."""
        ...

    def owns_serial(self, serial: object) -> bool:
        """Return True when the character carries the portal item with this serial."""
        ...


@dataclass(frozen=True)
class Plan:
    """What to do for a runto."""

    action: Action
    target: str | None = None
    area: str | None = None
    via: Via = ""
    mud: str = ""


def int_or(value: object, default: int) -> int:
    """Return a GMCP value as an int, or the default when it is not one."""
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float, str)):
        try:
            return int(value)
        except ValueError:
            return default
    return default


_ASCII_LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)


def _ascii_lower(text: str) -> str:
    """Lower-case ASCII letters only, as SQLite's LOWER does."""
    return text.translate(_ASCII_LOWER)


def _like_pattern(arg: str) -> re.Pattern[str]:
    """Return a pattern for SQL ``LIKE '%arg%'``: ``%`` and ``_`` are wildcards."""
    parts = []
    for char in arg:
        if char == "%":
            parts.append(".*")
        elif char == "_":
            parts.append(".")
        else:
            parts.append(re.escape(char))
    return re.compile(".*" + "".join(parts) + ".*", re.IGNORECASE | re.ASCII | re.DOTALL)


def find_area(arg: str, areas: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Find an area by keyword, then by a part of its name; each must match exactly one area."""
    text = arg.strip()
    if not text:
        return None
    wanted = _ascii_lower(text)
    by_keyword = [area for area in areas if _ascii_lower(str(area.get("uid", ""))) == wanted]
    if len(by_keyword) == 1:
        return by_keyword[0]
    pattern = _like_pattern(text)
    by_name = [
        area
        for area in areas
        if isinstance(area.get("name"), str) and pattern.fullmatch(area["name"])
    ]
    return by_name[0] if len(by_name) == 1 else None


def strip_nop(words: list[str]) -> tuple[list[str], bool]:
    """Return the words without leading or trailing ``nop`` words, and whether any is ``nop``.

    The word is lower case only. A ``nop`` in the middle sets the flag and stays; a lone
    ``nop`` stays as the target.
    """
    flag = NOPORTAL_WORD in words
    kept = list(words)
    while len(kept) > 1 and kept[0] == NOPORTAL_WORD:
        kept.pop(0)
    while len(kept) > 1 and kept[-1] == NOPORTAL_WORD:
        kept.pop()
    return kept, flag


def _sort_key(uid: str) -> tuple[int, int, str]:
    """Sort numeric uids by value, then the rest by text."""
    return (0, int(uid), "") if uid.isdigit() else (1, 0, uid)


def lowest_room(rooms: list[str]) -> str | None:
    """Return the numerically lowest uid; uids that are not numbers sort after, by text."""
    return min(rooms, key=_sort_key) if rooms else None


def portal_allowed(
    requirement: object,
    level: int,
    tier: int,
    owns_serial: Callable[[object], bool],
) -> bool:
    """Return True when a portal's requirement is met by the character."""
    if requirement is None:
        return True
    if not isinstance(requirement, dict):
        return False
    need_level = requirement.get("level", 0)
    need_tier = requirement.get("tier", 0)
    for number in (need_level, need_tier):
        if isinstance(number, bool) or not isinstance(number, int):
            return False
    if level + TIER_LEVELS * tier < need_level or tier < need_tier:
        return False
    serial = requirement.get("serial")
    return serial is None or owns_serial(serial)


class _Owns:
    """Item ownership for one resolve call, asked once per item."""

    def __init__(self, view: MapView) -> None:
        self._view = view
        self._cache: dict[str, bool] = {}

    def __call__(self, name: str) -> bool:
        if name not in self._cache:
            self._cache[name] = self._view.owns_item(name)
        return self._cache[name]


def _area_of(view: MapView, uid: str | None) -> str | None:
    """Return the area keyword of a room, lower case, or None."""
    if uid is None:
        return None
    room = view.room(uid)
    if room is None or not room.get("area"):
        return None
    return str(room["area"]).lower()


def _lowest_area_room(view: MapView, rooms: list[str], area: dict[str, Any]) -> str | None:
    """Return the lowest room of the area in text order, or None when it or the area has no name."""
    if not rooms:
        return None
    uid = min(rooms)
    if area.get("name") == "":
        return None
    room = view.room(uid)
    if isinstance(room, dict) and room.get("name") == "":
        return None
    return uid


def _best_portal(view: MapView, rooms: set[str], level: int, tier: int) -> str | None:
    """Return the landing room of the best allowed portal into the rooms, or None."""
    best: tuple[float, tuple[int, int, str]] | None = None
    landing: str | None = None
    for exit_ in view.portals():
        touid = str(exit_.get("touid", ""))
        if touid not in rooms:
            continue
        if not portal_allowed(exit_.get("requirement"), level, tier, view.owns_serial):
            continue
        cost = exit_.get("cost", 1)
        key = (float(cost) if isinstance(cost, (int, float)) else 1.0, _sort_key(touid))
        if best is None or key < best:
            best, landing = key, touid
    return landing


def _note_room(view: MapView, keyword: str) -> str | None:
    """Return the one mapped room whose note is exactly the keyword, or None."""
    found = view.note_rooms(keyword)
    return found[0] if len(found) == 1 else None


def _entrance_room(view: MapView, keyword: str, current: str | None) -> str | None:
    """Return the entrance of the area the character can reach most cheaply, or None.

    With no path to any entrance, or no known current room, the lowest entrance wins.
    """
    found = view.entrances(keyword)
    if not found:
        return None
    if current is not None and view.room(current) is not None:
        costed: list[tuple[float, tuple[int, int, str], str]] = []
        for uid in found:
            cost = view.path_cost(current, uid)
            if cost is not None:
                costed.append((float(cost), _sort_key(uid), uid))
        if costed:
            return min(costed)[2]
    return lowest_room(found)


def resolve_area(
    area: dict[str, Any],
    *,
    noportal: bool,
    view: MapView,
    current_area: str | None,
    rules: dict[str, list[Clause]],
    startrooms: dict[str, int],
    level: int,
    tier: int,
    current: str | None = None,
) -> Plan:
    """Choose the room to walk to for an area; ``noportal`` only drops the portal landing."""
    keyword = str(area.get("uid", "")).lower()
    owns = _Owns(view)
    rooms = view.rooms_in(keyword)
    candidate: str | None = None
    via: Via = ""
    if not noportal:
        candidate = _best_portal(view, set(rooms), level, tier)
        via = "portal"
    if candidate is None:
        candidate, via = _note_room(view, str(area.get("uid", ""))), "note"
    if candidate is None and keyword in startrooms:
        candidate, via = str(startrooms[keyword]), "start"
    if candidate is None:
        candidate, via = _entrance_room(view, keyword, current), "entrance"
    if candidate is None:
        candidate, via = _lowest_area_room(view, rooms, area), "lowest"
    if candidate is None:
        return Plan("mud", None, keyword, "")
    room_area = _area_of(view, candidate) or keyword
    if room_area != (current_area or ""):
        candidate = apply_rule(rules.get(room_area, []), candidate, owns)
    return Plan("walk", candidate, room_area, via)


def resolve_room(
    uid: str,
    *,
    view: MapView,
    current_area: str | None,
    rules: dict[str, list[Clause]],
) -> Plan:
    """Choose the room to walk to for a room number."""
    room = view.room(uid)
    if room is None:
        return Plan("missing", uid)
    area = str(room.get("area") or "").lower()
    target = uid
    if area and area != (current_area or ""):
        target = apply_rule(rules.get(area, []), uid, _Owns(view))
    return Plan("walk", target, area or None, "room")


def resolve(
    arg: str,
    *,
    noportal: bool,
    view: MapView,
    current: str | None,
    rules: dict[str, list[Clause]],
    startrooms: dict[str, int],
    level: int,
    tier: int,
) -> Plan:
    """Choose what a ``runto`` of an area, a room number or anything else does."""
    text = arg.strip()
    current_area = _area_of(view, current)
    mud = f"runto {text}"
    area = find_area(text, view.areas())
    if area is not None:
        plan = resolve_area(
            area,
            noportal=noportal,
            view=view,
            current_area=current_area,
            rules=rules,
            startrooms=startrooms,
            level=level,
            tier=tier,
            current=current,
        )
        if plan.action == "mud":
            return replace(plan, mud=mud)
    elif text.isdigit():
        plan = resolve_room(text, view=view, current_area=current_area, rules=rules)
    else:
        return Plan("mud", None, None, "", mud)
    if plan.action == "walk" and plan.target == current:
        return replace(plan, action="here")
    return plan
