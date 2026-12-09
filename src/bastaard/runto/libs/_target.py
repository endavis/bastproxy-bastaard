"""Pure target choice: which room an ``runto <area>`` or ``runto <room>`` walks to."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, Literal, Protocol

from ._rules import Clause, apply_rule, area_entry

# The level, tier and serial checks mirror the Aardwolf mapper (aardwolf.mapper.libs) so runto
# never picks a portal the mapper's requirement callback would then refuse; runto reads exits
# itself, so it must check them too.
ANYWHERE = ("*", "**")  # exits that leave from anywhere: portals and recalls
DEFAULT_LEVEL = 201  # assumed when GMCP gives no level
DEFAULT_TIER = 0  # assumed when GMCP gives no tier
TIER_LEVELS = 10  # a tier counts as this many levels

Action = Literal["walk", "here", "mud", "missing"]
Via = Literal["rule", "portal", "note", "start", "entrance", "lowest", "room", ""]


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

    def note(self, uid: str) -> str | None:
        """Return the note of a room, or None."""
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


def find_area(arg: str, areas: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Find an area by keyword, then by exact name, then by a unique part of the name."""
    text = arg.strip().casefold()
    if not text:
        return None
    for area in areas:
        if str(area.get("uid", "")).casefold() == text:
            return area
    for area in areas:
        if str(area.get("name", "")).casefold() == text:
            return area
    found = [area for area in areas if text in str(area.get("name", "")).casefold()]
    return found[0] if len(found) == 1 else None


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


def _note_room(view: MapView, rooms: list[str], keyword: str) -> str | None:
    """Return the one room of the area whose note is the keyword, or None."""
    wanted = keyword.strip().casefold()
    found = [uid for uid in rooms if (view.note(uid) or "").strip().casefold() == wanted]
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
    clauses = rules.get(keyword, [])
    apply = (current_area or "") != keyword
    owns = _Owns(view)
    if apply:
        entry = area_entry(clauses, owns)
        if entry is not None:
            return Plan("walk", entry, keyword, "rule")
    rooms = view.rooms_in(keyword)
    candidate: str | None = None
    via: Via = ""
    if not noportal:
        candidate = _best_portal(view, set(rooms), level, tier)
        via = "portal"
    if candidate is None:
        candidate, via = _note_room(view, rooms, keyword), "note"
    if candidate is None and keyword in startrooms:
        candidate, via = str(startrooms[keyword]), "start"
    if candidate is None:
        candidate, via = _entrance_room(view, keyword, current), "entrance"
    if candidate is None:
        candidate, via = lowest_room(rooms), "lowest"
    if candidate is None:
        return Plan("mud", None, keyword, "")
    if apply:
        candidate = apply_rule(clauses, candidate, owns)
    return Plan("walk", candidate, keyword, via)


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
