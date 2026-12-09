"""Pure moblookup logic: names, areas, the room choice and the kill rows."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

Via = Literal["only", "kills", "first", ""]


def _norm(text: object) -> str:
    """Return a name with the outer spaces off and the case folded."""
    return str(text if text is not None else "").strip().casefold()


def same_name(first: object, second: object) -> bool:
    """Return True when two names are the same, ignoring case and outer spaces."""
    return _norm(first) == _norm(second)


def area_keyword(text: str, areas: Iterable[dict[str, Any]]) -> str | None:
    """Return the keyword (uid) of the area that ``text`` names, or None.

    An exact area name wins over a keyword, as in the original.
    """
    wanted = _norm(text)
    if not wanted:
        return None
    listed = list(areas)
    for area in listed:
        if _norm(area.get("name")) == wanted:
            return str(area["uid"])
    for area in listed:
        if _norm(area.get("uid")) == wanted:
            return str(area["uid"])
    return None


def split_location(location: str, areas: Iterable[dict[str, Any]]) -> tuple[str, str]:
    """Return ``(area keyword, room name)`` for a campaign or global quest location.

    A location that names an area is an area and has no room name; any other text is a room
    name with no area.
    """
    text = location.strip()
    keyword = area_keyword(text, areas)
    if keyword is not None:
        return keyword, ""
    return "", text


def _uid_order(uid: str) -> tuple[int, int, str]:
    """Sort numeric uids by number, then any other uid by text."""
    return (0, int(uid), uid) if uid.isdigit() else (1, 0, uid)


def exact_rooms(rooms: Iterable[dict[str, Any]], name: str) -> list[str]:
    """Return the uids, lowest first, of the rooms named exactly ``name``.

    The mapper's name match is a substring, so every hit is checked here.
    """
    found = {str(room["uid"]) for room in rooms if same_name(room.get("name"), name)}
    return sorted(found, key=_uid_order)


@dataclass(frozen=True)
class Choice:
    """The room chosen for a mob: its uid, or None, and how it was chosen."""

    room: str | None
    via: Via = ""


def choose_room(candidates: Sequence[str], kill_rooms: Sequence[str]) -> Choice:
    """Choose a room among the map rooms with the wanted name.

    1. exactly one candidate; 2. else the first kill room (most kills first) that is a
    candidate; 3. else the lowest-numbered candidate; with no candidate, no room.
    """
    unique = sorted(set(candidates), key=_uid_order)
    if not unique:
        return Choice(None)
    if len(unique) == 1:
        return Choice(unique[0], "only")
    for room in kill_rooms:
        if str(room) in unique:
            return Choice(str(room), "kills")
    return Choice(unique[0], "first")


def kill_room(candidates: Sequence[str], kill_rooms: Sequence[str]) -> Choice:
    """Choose, among the rooms of an area, the room where the mob was killed most.

    Only the kill step: the first kill room (most kills first) that is a candidate. With no
    such room there is no choice, and the caller goes to the area.
    """
    wanted = {str(room) for room in candidates}
    for room in kill_rooms:
        if str(room) in wanted:
            return Choice(str(room), "kills")
    return Choice(None)


def pick[T](items: Sequence[T], number: int | None) -> tuple[int, T]:
    """Return the 1-based index and the item for ``number``.

    None, or a number past the end, gives the last item. ``number`` below 1, or an empty
    list, raises ValueError.
    """
    if not items:
        raise ValueError("there is nothing to pick from")
    if number is None:
        return len(items), items[-1]
    if number < 1:
        raise ValueError(f"the number must be 1 or more, not {number}")
    index = min(number, len(items))
    return index, items[index - 1]


@dataclass
class MobKills:
    """A mob name, its total kills, and its ``(room id, kills)`` pairs, most kills first."""

    name: str
    total: int = 0
    rooms: list[tuple[str, int]] = field(default_factory=list)


def group_kills(rows: Iterable[dict[str, Any]]) -> list[MobKills]:
    """Group ``name``, ``room_id`` and ``kills`` rows by mob name, sorted by name."""
    grouped: dict[str, MobKills] = {}
    for row in rows:
        name = str(row.get("name", ""))
        mob = grouped.setdefault(_norm(name), MobKills(name))
        kills = int(row.get("kills", 0))
        mob.total += kills
        mob.rooms.append((str(row.get("room_id")), kills))
    for mob in grouped.values():
        mob.rooms.sort(key=lambda pair: -pair[1])
    return sorted(grouped.values(), key=lambda mob: _norm(mob.name))
