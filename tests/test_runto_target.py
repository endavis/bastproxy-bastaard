"""The pure target choice, against a made-up map behind a fake MapView."""

from typing import Any

import pytest

from bastaard.runto.libs import (
    VIDBLAIN_AREAS,
    Clause,
    MapView,
    Plan,
    find_area,
    int_or,
    lowest_room,
    needs_hole,
    parse_rules,
    portal_allowed,
    resolve,
    resolve_area,
    resolve_room,
)

AREAS = [
    {"uid": "aylor", "name": "City of Aylor"},
    {"uid": "horath", "name": "Horath Hills"},
    {"uid": "cougarian", "name": "Cougarian Reach"},
    {"uid": "hills2", "name": "Hills of Ruin"},
    {"uid": "empty", "name": "Nothing Here"},
    {"uid": "vidblain", "name": "Vidblain"},
    {"uid": "sendhian", "name": "Sendhian"},
]


class FakeMap(MapView):
    """A made-up map: rooms by area, notes, portal exits and what the character owns."""

    def __init__(self) -> None:
        self.rooms: dict[str, str] = {
            "9": "aylor",
            "10": "aylor",
            "150": "horath",
            "647": "cougarian",
            "700": "cougarian",
            "30": "vidblain",
            "40": "sendhian",
            "5": "outside",
        }
        self.notes: dict[str, str] = {}
        self.exits: list[dict[str, Any]] = []
        self.items: set[str] = set()
        self.serials: set[int] = set()
        self.entrance_rooms: dict[str, list[str]] = {}
        self.costs: dict[tuple[str, str], float] = {}

    def areas(self) -> list[dict[str, Any]]:
        return AREAS

    def room(self, uid: str) -> dict[str, Any] | None:
        return {"uid": uid, "area": self.rooms[uid]} if uid in self.rooms else None

    def rooms_in(self, area: str) -> list[str]:
        return [uid for uid, a in self.rooms.items() if a == area]

    def note(self, uid: str) -> str | None:
        return self.notes.get(uid)

    def portals(self) -> list[dict[str, Any]]:
        return self.exits

    def entrances(self, area: str) -> list[str]:
        return self.entrance_rooms.get(area, [])

    def path_cost(self, start: str, target: str) -> float | None:
        return self.costs.get((start, target))

    def owns_item(self, name: str) -> bool:
        return name in self.items

    def owns_serial(self, serial: object) -> bool:
        return serial in self.serials


def portal(touid: str, cost: int = 1, requirement: object = None) -> dict[str, Any]:
    """Return a portal exit from ``*``."""
    return {"fromuid": "*", "touid": touid, "dir": "x", "cost": cost, "requirement": requirement}


def go(
    view: FakeMap,
    arg: str,
    *,
    current: str | None = "5",
    noportal: bool = False,
    rules: dict[str, list[Clause]] | None = None,
    startrooms: dict[str, int] | None = None,
    level: int = 100,
    tier: int = 0,
) -> Plan:
    """Resolve an argument with defaults."""
    return resolve(
        arg,
        noportal=noportal,
        view=view,
        current=current,
        rules=rules or {},
        startrooms=startrooms or {},
        level=level,
        tier=tier,
    )


def test_find_area() -> None:
    """Keyword in any case, exact name, then a unique part of a name."""
    assert find_area("AYLOR", AREAS) == AREAS[0]
    assert find_area("horath hills", AREAS) == AREAS[1]
    assert find_area("reach", AREAS) == AREAS[2]
    assert find_area("hills", AREAS) is None
    assert find_area("zzz", AREAS) is None
    assert find_area(" ", AREAS) is None


def test_lowest_room_is_numeric() -> None:
    """The lowest uid is the numeric minimum."""
    assert lowest_room(["10", "9"]) == "9"
    assert lowest_room(["b", "a", "100"]) == "100"
    assert lowest_room(["b", "a"]) == "a"
    assert lowest_room([]) is None


def test_int_or() -> None:
    """GMCP values that are not numbers fall back."""
    assert int_or("120", 1) == 120
    assert int_or(7.0, 1) == 7
    assert int_or(None, 1) == 1
    assert int_or("x", 1) == 1
    assert int_or(True, 1) == 1


def test_lowest_room_when_nothing_else_applies() -> None:
    """Step 5: the lowest numeric uid."""
    plan = go(FakeMap(), "aylor")
    assert plan == Plan("walk", "9", "aylor", "lowest")


def test_entrance_beats_lowest() -> None:
    """An area with an entrance goes there instead of to the lowest room."""
    view = FakeMap()
    view.entrance_rooms["aylor"] = ["10"]
    plan = go(view, "aylor")
    assert plan.target == "10"
    assert plan.via == "entrance"


def test_cheapest_entrance_wins() -> None:
    """With several entrances the cheapest path from the current room wins."""
    view = FakeMap()
    view.entrance_rooms["cougarian"] = ["647", "700"]
    view.costs = {("5", "647"): 9.0, ("5", "700"): 3.0}
    assert go(view, "cougarian").target == "700"
    view.costs[("5", "647")] = 3.0
    assert go(view, "cougarian").target == "647"


def test_entrance_without_a_path_is_lowest_entrance() -> None:
    """With no path to any entrance, the lowest-numbered entrance is chosen."""
    view = FakeMap()
    view.entrance_rooms["cougarian"] = ["700", "647"]
    assert go(view, "cougarian").target == "647"


def test_entrance_with_unknown_current_is_lowest_entrance() -> None:
    """With an unknown current room the costs are not used."""
    view = FakeMap()
    view.entrance_rooms["cougarian"] = ["700", "647"]
    view.costs = {("5", "700"): 1.0}
    assert go(view, "cougarian", current=None).target == "647"
    assert go(view, "cougarian", current="99999").target == "647"


def test_entrance_uses_only_reachable_entrances() -> None:
    """An entrance with a path beats a lower one with none."""
    view = FakeMap()
    view.entrance_rooms["cougarian"] = ["647", "700"]
    view.costs = {("5", "700"): 4.0}
    assert go(view, "cougarian").target == "700"


def test_no_entrance_falls_back_to_lowest() -> None:
    """An area with no mapped entrance still goes to the lowest room."""
    plan = go(FakeMap(), "cougarian")
    assert (plan.target, plan.via) == ("647", "lowest")


def test_rule_portal_note_start_beat_entrance() -> None:
    """Rules, portals, notes and start rooms still win over the entrance."""
    view = FakeMap()
    view.entrance_rooms["aylor"] = ["10"]
    assert go(view, "aylor", startrooms={"aylor": 9}).target == "9"
    view.notes["9"] = "aylor"
    assert go(view, "aylor").via == "note"
    view.notes.clear()
    view.exits = [portal("9")]
    assert go(view, "aylor").via == "portal"
    assert go(view, "aylor", noportal=True).via == "entrance"
    rules = parse_rules({"aylor": [{"go": 9}]})
    assert go(view, "aylor", rules=rules).via == "rule"


def test_rule_applies_to_the_entrance_outside_the_area() -> None:
    """A clause with no 'from' moves an entrance when the character is in another area."""
    view = FakeMap()
    view.entrance_rooms["cougarian"] = ["700"]
    rules = parse_rules({"cougarian": [{"from": 700, "go": 14316}]})
    plan = go(view, "cougarian", rules=rules)
    assert (plan.target, plan.via) == ("14316", "entrance")
    assert go(view, "cougarian", rules=rules, current="647").target == "700"


def test_start_room_beats_lowest() -> None:
    """Step 4: the start room."""
    plan = go(FakeMap(), "aylor", startrooms={"aylor": 10})
    assert (plan.target, plan.via) == ("10", "start")


def test_note_beats_start_room() -> None:
    """Step 3: the one room whose note is the keyword, ignoring case and spaces."""
    view = FakeMap()
    view.notes["10"] = "  AYLOR "
    plan = go(view, "aylor", startrooms={"aylor": 9})
    assert (plan.target, plan.via) == ("10", "note")


def test_two_notes_skip_the_step() -> None:
    """Two rooms with the keyword note are ambiguous."""
    view = FakeMap()
    view.notes["10"] = "aylor"
    view.notes["9"] = "aylor"
    assert go(view, "aylor", startrooms={"aylor": 10}).via == "start"


def test_note_in_another_area_is_not_used() -> None:
    """Only the area's own rooms are searched."""
    view = FakeMap()
    view.notes["150"] = "aylor"
    assert go(view, "aylor").via == "lowest"


def test_portal_beats_note() -> None:
    """Step 2: an allowed portal into the area."""
    view = FakeMap()
    view.notes["9"] = "aylor"
    view.exits = [portal("10")]
    plan = go(view, "aylor")
    assert (plan.target, plan.via) == ("10", "portal")


def test_rule_entry_beats_portal() -> None:
    """Step 1: the rule's unbounded clause."""
    view = FakeMap()
    view.exits = [portal("10")]
    rules = parse_rules({"aylor": [{"go": 9}]})
    plan = go(view, "aylor", rules=rules)
    assert (plan.target, plan.via) == ("9", "rule")


def test_rules_skipped_in_the_same_area() -> None:
    """The rule does not apply when the character is already in the area."""
    rules = parse_rules({"aylor": [{"go": 10}]})
    assert go(FakeMap(), "aylor", rules=rules, current="9").target == "9"
    assert go(FakeMap(), "aylor", rules=rules, current="5").target == "10"
    assert go(FakeMap(), "aylor", rules=rules, current=None).target == "10"


def test_transform_after_other_steps() -> None:
    """A portal landing or the lowest room goes through the rule."""
    view = FakeMap()
    view.exits = [portal("150")]
    rules = parse_rules({"horath": [{"from": 113, "go": 112}]})
    assert go(view, "horath", rules=rules).target == "112"
    rules = parse_rules({"cougarian": [{"from": 647, "to": 653, "go": 14316}]})
    assert go(FakeMap(), "cougarian", rules=rules).target == "14316"


@pytest.mark.parametrize(
    ("requirement", "level", "tier", "allowed"),
    [
        ({"level": 100, "tier": 0}, 100, 0, True),
        ({"level": 101, "tier": 0}, 100, 0, False),
        ({"level": 101, "tier": 0}, 100, 1, True),
        ({"level": 0, "tier": 2}, 200, 1, False),
        ({"level": 0, "tier": 1}, 200, 1, True),
        (None, 1, 0, True),
        ("text", 100, 0, False),
        ({"level": "9", "tier": 0}, 100, 0, False),
        ({"level": True, "tier": 0}, 100, 0, False),
        ({"level": 1, "tier": 0, "serial": 5}, 100, 0, False),
    ],
)
def test_portal_allowed(requirement: object, level: int, tier: int, allowed: bool) -> None:
    """The level, tier and serial checks mirror the Aardwolf mapper."""
    assert portal_allowed(requirement, level, tier, lambda serial: False) is allowed


def test_serial_portal_allowed_when_owned() -> None:
    """An owned serial passes."""
    assert portal_allowed({"level": 1, "tier": 0, "serial": 5}, 100, 0, lambda s: s == 5)


def test_portal_filters_in_resolve() -> None:
    """Blocked portals and portals outside the area are ignored."""
    view = FakeMap()
    view.exits = [
        portal("10", requirement={"level": 200, "tier": 0}),
        portal("150"),
        portal("9", requirement={"level": 1, "tier": 0, "serial": 3}),
    ]
    assert go(view, "aylor").via == "lowest"
    view.serials.add(3)
    plan = go(view, "aylor")
    assert (plan.target, plan.via) == ("9", "portal")
    assert go(view, "aylor", level=201).target == "9"


def test_portal_ties() -> None:
    """The lower cost wins, then the lower uid."""
    view = FakeMap()
    view.exits = [portal("10", cost=1), portal("9", cost=5)]
    assert go(view, "aylor").target == "10"
    view.exits = [portal("10", cost=2), portal("9", cost=2)]
    assert go(view, "aylor").target == "9"


def test_noportal() -> None:
    """--noportal skips the portal landing room of an area."""
    view = FakeMap()
    view.exits = [portal("10")]
    plan = go(view, "aylor", noportal=True)
    assert (plan.target, plan.via) == ("9", "lowest")


def test_area_without_rooms_goes_to_the_mud() -> None:
    """An area the map has no rooms for is left to the mud's runto."""
    assert go(FakeMap(), "empty") == Plan("mud", None, "empty", "", "runto empty")


def test_room_targets() -> None:
    """A room in the map is walked to with its area's rule; one outside is missing."""
    rules = parse_rules({"horath": [{"from": 113, "go": 112}], "cougarian": [{"go": 14316}]})
    assert go(FakeMap(), "150", rules=rules).target == "112"
    assert go(FakeMap(), "150", rules=rules, current="150").action == "here"
    assert go(FakeMap(), "700", rules=rules).target == "14316"
    assert go(FakeMap(), "700", rules=rules, current="647").target == "700"
    assert go(FakeMap(), "99999") == Plan("missing", "99999")
    assert go(FakeMap(), "9", current="9").action == "here"
    assert go(FakeMap(), "9", noportal=True) == go(FakeMap(), "9")


def test_resolve_room_directly() -> None:
    """resolve_room applies the rule only when the area differs."""
    rules = parse_rules({"cougarian": [{"go": 14316}]})
    assert resolve_room("700", view=FakeMap(), current_area=None, rules=rules).target == "14316"
    same = resolve_room("700", view=FakeMap(), current_area="cougarian", rules=rules)
    assert same.target == "700"


def test_other_text_goes_to_the_mud() -> None:
    """Text that is neither an area nor a number is sent to the mud."""
    plan = go(FakeMap(), "xyz")
    assert plan.action == "mud"
    assert plan.mud == "runto xyz"


def test_resolve_area_here() -> None:
    """The current room as the chosen room means already there."""
    assert go(FakeMap(), "aylor", current="9").action == "here"
    assert go(FakeMap(), "aylor", current="10").action == "walk"
    assert go(FakeMap(), "aylor", current="5", startrooms={"aylor": 5}).action == "here"


def test_resolve_area_direct() -> None:
    """resolve_area returns walk plans for the area dict."""
    plan = resolve_area(
        AREAS[0],
        noportal=False,
        view=FakeMap(),
        current_area=None,
        rules={},
        startrooms={},
        level=1,
        tier=0,
    )
    assert plan.target == "9"


def test_owns_is_asked_once_per_item() -> None:
    """Item ownership is cached for one call."""

    class Counting(FakeMap):
        calls = 0

        def owns_item(self, name: str) -> bool:
            Counting.calls += 1
            return False

    rules = parse_rules(
        {"aylor": [{"item": "X", "from": 1, "to": 5, "go": 1}, {"item": "X", "go": 2}]}
    )
    go(Counting(), "aylor", rules=rules)
    assert Counting.calls == 1


# vidblain


def test_needs_hole() -> None:
    """The hole is needed only for a target in Vidblain's areas, from outside them."""
    assert "sendhian" in VIDBLAIN_AREAS
    assert needs_hole("sendhian", "aylor")
    assert needs_hole("sendhian", None)
    assert not needs_hole("sendhian", "vidblain")
    assert not needs_hole("aylor", "horath")
    assert not needs_hole(None, "horath")
