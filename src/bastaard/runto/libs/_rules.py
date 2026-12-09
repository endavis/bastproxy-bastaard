"""Pure rules: which room to walk to instead of the one asked for.

A rule is ``{"<area keyword>": [clause, ...]}``. A clause is
``{"go": <room> | null, "from": <int>?, "to": <int>?, "item": "<portal item>"?}``.
The first clause that matches a target room wins; ``go: null`` keeps the target.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

SETTING_RULES = "rules"
SETTING_STARTROOMS = "startrooms"

_KEYS = frozenset({"go", "from", "to", "item"})


class RuleError(ValueError):
    """The rules text or data is not valid."""


@dataclass(frozen=True)
class Clause:
    """One rule clause."""

    go: int | None
    low: int | None = None
    high: int | None = None
    item: str | None = None

    @property
    def unbounded(self) -> bool:
        """Return True when the clause has neither ``from`` nor ``to``."""
        return self.low is None and self.high is None


def _gvozd(low: int, high: int) -> dict[str, Any]:
    """Return a clause that keeps targets in a room range while the Gvozd portal is owned."""
    return {"from": low, "to": high, "item": "Icy Portal of Gvozd", "go": None}


_PLANES: list[dict[str, Any]] = [
    {"from": 10820, "to": 10834, "go": 10820},
    {"from": 10835, "to": 10869, "go": 10835},
    {"from": 10870, "to": 10889, "go": 10870},
    {"from": 10890, "to": 10909, "go": 10890},
    {"from": 10910, "to": 10929, "go": 10910},
    {"from": 236, "to": 250, "go": 236},
    {"from": 251, "to": 265, "go": 251},
    {"from": 266, "to": 280, "go": 266},
    {"from": 281, "to": 300, "go": 281},
    {"from": 301, "to": 320, "go": 301},
    {"go": 29364},
]

DEFAULT_RULES: dict[str, list[dict[str, Any]]] = {
    "tirna": [{"go": 20147}],
    "scarred": [{"go": 34036}],
    "vlad": [{"go": 15970}],
    "nottingham": [{"go": 11077}],
    "empyrean": [{"go": 14042}],
    "nenukon": [{"go": 31784}],
    "cougarian": [
        {"from": 647, "to": 653, "go": 14316},
        {"to": 14315, "go": None},
        {"go": 14316},
    ],
    "sahuagin": [
        {"from": 34614, "to": 34618, "go": None},
        {"from": 34634, "to": 34639, "go": None},
        {"from": 34601, "go": 34601},
    ],
    "darklight": [{"from": 19645, "go": 19644}],
    "horath": [{"from": 113, "go": 112}],
    "deathtrap": [
        {"from": 1768, "to": 1771, "go": 1768},
        {"from": 1773, "to": 1776, "go": 1773},
        {"from": 1777, "to": 1780, "go": 1777},
        {"from": 1781, "to": 1784, "go": 1781},
        {"from": 1785, "to": 1788, "go": 1785},
        {"from": 1789, "to": 1792, "go": 1789},
        {"go": 1767},
    ],
    "uplanes": _PLANES,
    "lplanes": _PLANES,
    "ft1": [{"from": 1225, "to": 1234, "go": 1227}],
    "ruins": [
        {"item": "A Heliodor Shard", "go": 16853},
        {"item": "A Crystal Shard", "go": 16818},
        {"go": 16805},
    ],
    "fortress": [
        {"to": 31850, "go": None},
        {"from": 31870, "to": 31878, "go": None},
        {"go": 31850},
    ],
    "helegear": [
        _gvozd(30713, 30713),
        _gvozd(30715, 30715),
        _gvozd(30721, 30724),
        _gvozd(30726, 30731),
        _gvozd(30733, 30733),
        _gvozd(30748, 30748),
        {"item": "Icy Portal of Gvozd", "go": 31721},
        {"go": 30699},
    ],
    "foolish": [{"from": 25826, "go": 25825}],
    "lagoon": [{"to": 30561, "go": 30549}],
    "gauntlet": [{"from": 31686, "go": 31685}],
    "sanctity": [{"item": "A Bloody Griffin Wing", "go": None}],
    "blackrose": [{"item": "A Black Rose", "go": None}],
    "dsr": [{"item": "Queen Angelina's Locket", "go": None}],
    "paradise": [{"item": "a golem's ear", "go": None}],
}

DEFAULT_STARTROOMS: dict[str, int] = {
    "mistridge": 4473,
    "zodiac": 15857,
    "vlad": 15970,
    "tirna": 20147,
    "nottingham": 11077,
}


def canonical(obj: object) -> str:
    """Return canonical JSON text that is safe in single quotes, after ``|`` and ``%{}``.

    ``'``, ``|`` and ``%`` are written as JSON escapes, which decode to the same text.
    """
    text = json.dumps(obj, sort_keys=True)
    return text.replace("'", "\\u0027").replace("|", "\\u007c").replace("%", "\\u0025")


def _load(value: object) -> object:
    """Return the data of JSON text, or the value itself when it is not text."""
    if isinstance(value, (str, bytes)):
        try:
            return json.loads(value)
        except ValueError as exc:
            raise RuleError(f"not JSON: {exc}") from exc
    return value


def _is_int(value: object) -> bool:
    """Return True for an int that is not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _bound(where: str, raw: dict[str, Any], key: str) -> int | None:
    """Return the room number of a ``from`` or ``to`` key, or None when it is absent."""
    if key not in raw:
        return None
    bound = raw[key]
    if not (_is_int(bound) and bound >= 0):
        raise RuleError(f"{where}: '{key}' must be a room number")
    result: int = bound
    return result


def _parse_clause(area: str, number: int, raw: object) -> Clause:
    """Parse one clause of an area."""
    where = f"area '{area}' clause {number}"
    if not isinstance(raw, dict):
        raise RuleError(f"{where}: must be an object")
    for key in raw:
        if key not in _KEYS:
            raise RuleError(f"{where}: unknown key '{key}'")
    if "go" not in raw:
        raise RuleError(f"{where}: missing 'go'")
    go = raw["go"]
    if go is not None and not (_is_int(go) and go >= 0):
        raise RuleError(f"{where}: 'go' must be a room number or null")
    low = _bound(where, raw, "from")
    high = _bound(where, raw, "to")
    if low is not None and high is not None and low > high:
        raise RuleError(f"{where}: 'from' {low} is above 'to' {high}")
    item = raw.get("item")
    if "item" in raw and not (isinstance(item, str) and item.strip()):
        raise RuleError(f"{where}: 'item' must be a non-empty name")
    return Clause(go=go, low=low, high=high, item=item)


def parse_rules(value: object) -> dict[str, list[Clause]]:
    """Parse rules from JSON text or a dict, raising RuleError with a precise message."""
    data = _load(value)
    if not isinstance(data, dict):
        raise RuleError("the rules must be a JSON object of area keyword to clause list")
    rules: dict[str, list[Clause]] = {}
    for area, clauses in data.items():
        key = str(area).strip().lower()
        if not key:
            raise RuleError("an area keyword is empty")
        if not isinstance(clauses, list):
            raise RuleError(f"area '{key}': must be a list of clauses")
        rules[key] = [_parse_clause(key, number, raw) for number, raw in enumerate(clauses, 1)]
    return rules


def parse_startrooms(value: object) -> dict[str, int]:
    """Parse start rooms from JSON text or a dict: area keyword to a positive room number."""
    data = _load(value)
    if not isinstance(data, dict):
        raise RuleError("the start rooms must be a JSON object of area keyword to room number")
    rooms: dict[str, int] = {}
    for area, room in data.items():
        key = str(area).strip().lower()
        if not key:
            raise RuleError("an area keyword is empty")
        if not (_is_int(room) and room > 0):
            raise RuleError(f"area '{key}': the start room must be a positive room number")
        rooms[key] = room
    return rooms


def _text(value: object) -> str:
    """Return canonical text for a dict or JSON text, else the stripped text unchanged."""
    if isinstance(value, str):
        stripped = value.strip()
        try:
            return canonical(json.loads(stripped))
        except ValueError:
            return stripped
    try:
        return canonical(value)
    except (TypeError, ValueError):
        return str(value)


def rules_text(value: object) -> str:
    """Convert a rules value for the setting; the validator reports what is wrong."""
    return _text(value)


def startrooms_text(value: object) -> str:
    """Convert a start rooms value for the setting; the validator reports what is wrong."""
    return _text(value)


def rules_problem(value: object) -> str:
    """Return "" when the rules are valid, else the problem."""
    try:
        parse_rules(value)
    except RuleError as exc:
        return f"rules: {exc}"
    return ""


def startrooms_problem(value: object) -> str:
    """Return "" when the start rooms are valid, else the problem."""
    try:
        parse_startrooms(value)
    except RuleError as exc:
        return f"startrooms: {exc}"
    return ""


def _matches(clause: Clause, uid: str, owns: Callable[[str], bool]) -> bool:
    """Return True when the clause matches the target room."""
    if not clause.unbounded:
        if not uid.isdigit():
            return False
        number = int(uid)
        if clause.low is not None and number < clause.low:
            return False
        if clause.high is not None and number > clause.high:
            return False
    return clause.item is None or owns(clause.item)


def area_entry(clauses: list[Clause], owns: Callable[[str], bool]) -> str | None:
    """Return the room of the first matching unbounded clause, or None to keep the target."""
    for clause in clauses:
        if clause.unbounded and _matches(clause, "", owns):
            return None if clause.go is None else str(clause.go)
    return None


def apply_rule(clauses: list[Clause], uid: str, owns: Callable[[str], bool]) -> str:
    """Return the room to walk to for a target room: the first matching clause wins."""
    for clause in clauses:
        if _matches(clause, uid, owns):
            return uid if clause.go is None else str(clause.go)
    return uid
