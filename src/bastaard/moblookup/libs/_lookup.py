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

    As in the original: an exact area name first (case ignored), then the first area, in list
    order, whose keyword contains the text.
    """
    wanted = _norm(text)
    if not wanted:
        return None
    listed = list(areas)
    for area in listed:
        if _norm(area.get("name")) == wanted:
            return str(area["uid"])
    for area in listed:
        if wanted in _norm(area.get("uid")):
            return str(area["uid"])
    return None


def _uid_order(uid: str) -> tuple[int, int, str]:
    """Sort numeric uids by number, then any other uid by text."""
    return (0, int(uid), uid) if uid.isdigit() else (1, 0, uid)


def exact_rooms(rooms: Iterable[dict[str, Any]], name: str) -> list[str]:
    """Return the uids, lowest first, of the rooms named exactly ``name``.

    The mapper's name match is a substring, so every hit is checked here. The match is
    case-sensitive and does not trim the map room's name, as in the original.
    """
    found = {str(room["uid"]) for room in rooms if str(room.get("name")) == name}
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


_ASCII_UPPER = {code: code + 32 for code in range(ord("A"), ord("Z") + 1)}


def _ascii_lower(text: object) -> str:
    """Return the text with only the letters A-Z lower-cased."""
    return str(text if text is not None else "").translate(_ASCII_UPPER)


@dataclass
class MobSummary:
    """One mob name (lower-cased) with its kills, levels, XP and ``(room id, kills)`` pairs."""

    name: str
    kills: int = 0
    levels: list[int] = field(default_factory=list)
    xp_kills: int = 0
    total_xp: int = 0
    rooms: list[tuple[int, int]] = field(default_factory=list)


def merge_summaries(entries: Iterable[dict[str, Any]]) -> list[MobSummary]:
    """Merge the summary entries of the kill API by lower-cased name, sorted by name.

    Kills, XP kills, total XP and the kills of a room add up; levels are the sorted union;
    rooms are in ascending room id order.
    """
    merged: dict[str, MobSummary] = {}
    room_kills: dict[str, dict[int, int]] = {}
    for entry in entries:
        name = _ascii_lower(entry.get("name", ""))
        mob = merged.setdefault(name, MobSummary(name))
        per_room = room_kills.setdefault(name, {})
        mob.kills += int(entry.get("kills", 0))
        mob.xp_kills += int(entry.get("xp_kills", 0))
        mob.total_xp += int(entry.get("total_xp", 0))
        for level in entry.get("levels") or []:
            if int(level) not in mob.levels:
                mob.levels.append(int(level))
        for room in entry.get("rooms") or []:
            room_id = int(room["room_id"])
            per_room[room_id] = per_room.get(room_id, 0) + int(room.get("kills", 0))
    for name, mob in merged.items():
        mob.levels.sort()
        mob.rooms = sorted(room_kills[name].items())
    return sorted(merged.values(), key=lambda mob: mob.name)


def ave_xp(total: int, count: int) -> str:
    """Return the average XP of the kills that gave XP, or ``n/a`` when none did."""
    if count == 0:
        return "n/a"
    return f"{total / count:.14g}"


def stat_line(label: str, value: object) -> str:
    """Return a ``label : value`` line with the label and the value padded."""
    return f"{label:<20} : {value!s:<16}   {'':<5}"


def label_line(label: str) -> str:
    """Return the start of a ``label : `` line that a list follows."""
    return f"{label:<20} : "
