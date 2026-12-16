"""The pure target choice, against a made-up map behind a fake MapView."""

from typing import Any

import pytest

from bastaard.runto.libs import (
    DEFAULT_RULES,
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
    strip_nop,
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
            "1": "aylor",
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
        self.names: dict[str, str | None] = {}
        self.areas_list: list[dict[str, Any]] = AREAS

    def areas(self) -> list[dict[str, Any]]:
        return self.areas_list

    def room(self, uid: str) -> dict[str, Any] | None:
        if uid not in self.rooms:
            return None
        found: dict[str, Any] = {"uid": uid, "area": self.rooms[uid]}
        if uid in self.names:
            found["name"] = self.names[uid]
        return found

    def rooms_in(self, area: str) -> list[str]:
        return [uid for uid, a in self.rooms.items() if a == area]

    def note_rooms(self, text: str) -> list[str]:
        return [uid for uid, note in self.notes.items() if note == text]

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
    """Step 5: the lowest uid in text order, so 100 comes before 99."""
    view = FakeMap()
    view.rooms = {"99": "aylor", "100": "aylor", "5": "outside"}
    assert go(view, "aylor") == Plan("walk", "100", "aylor", "lowest")
    assert go(FakeMap(), "aylor") == Plan("walk", "1", "aylor", "lowest")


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
    """Portals, notes and start rooms still win over the entrance; a rule only moves the room."""
    view = FakeMap()
    view.entrance_rooms["aylor"] = ["10"]
    assert go(view, "aylor", startrooms={"aylor": 1}).target == "1"
    view.notes["1"] = "aylor"
    assert go(view, "aylor").via == "note"
    view.notes.clear()
    view.exits = [portal("1")]
    assert go(view, "aylor").via == "portal"
    assert go(view, "aylor", noportal=True).via == "entrance"
    rules = parse_rules({"aylor": [{"go": 1}]})
    plan = go(view, "aylor", rules=rules)
    assert (plan.target, plan.via) == ("1", "portal")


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
    """Step 3: the one room whose note is exactly the keyword."""
    view = FakeMap()
    view.notes["10"] = "aylor"
    plan = go(view, "aylor", startrooms={"aylor": 1})
    assert (plan.target, plan.via) == ("10", "note")


def test_two_notes_skip_the_step() -> None:
    """Two rooms with the keyword note are ambiguous."""
    view = FakeMap()
    view.notes["10"] = "aylor"
    view.notes["1"] = "aylor"
    assert go(view, "aylor", startrooms={"aylor": 10}).via == "start"


def test_note_in_another_area_is_used() -> None:
    """The whole map is searched, not only the area's rooms."""
    view = FakeMap()
    view.notes["150"] = "aylor"
    plan = go(view, "aylor")
    assert (plan.target, plan.via) == ("150", "note")


def test_portal_beats_note() -> None:
    """Step 2: an allowed portal into the area."""
    view = FakeMap()
    view.notes["1"] = "aylor"
    view.exits = [portal("10")]
    plan = go(view, "aylor")
    assert (plan.target, plan.via) == ("10", "portal")


def test_rule_redirects_the_portal_landing() -> None:
    """A rule moves the chosen room; the step that chose it stays the via."""
    view = FakeMap()
    view.exits = [portal("10")]
    rules = parse_rules({"aylor": [{"go": 1}]})
    plan = go(view, "aylor", rules=rules)
    assert (plan.target, plan.via) == ("1", "portal")


def test_rules_skipped_in_the_same_area() -> None:
    """The rule does not apply when the character is already in the area."""
    rules = parse_rules({"aylor": [{"go": 10}]})
    assert go(FakeMap(), "aylor", rules=rules, current="1").target == "1"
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
        portal("1", requirement={"level": 1, "tier": 0, "serial": 3}),
    ]
    assert go(view, "aylor").via == "lowest"
    view.serials.add(3)
    plan = go(view, "aylor")
    assert (plan.target, plan.via) == ("1", "portal")
    assert go(view, "aylor", level=201).target == "1"


def test_portal_ties() -> None:
    """The lower cost wins, then the lower uid."""
    view = FakeMap()
    view.exits = [portal("10", cost=1), portal("1", cost=5)]
    assert go(view, "aylor").target == "10"
    view.exits = [portal("10", cost=2), portal("1", cost=2)]
    assert go(view, "aylor").target == "1"


def test_noportal() -> None:
    """--noportal skips the portal landing room of an area."""
    view = FakeMap()
    view.exits = [portal("10")]
    plan = go(view, "aylor", noportal=True)
    assert (plan.target, plan.via) == ("1", "lowest")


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
    assert go(FakeMap(), "1", current="1").action == "here"
    assert go(FakeMap(), "1", noportal=True) == go(FakeMap(), "1")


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
    assert go(FakeMap(), "aylor", current="1").action == "here"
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
    assert plan.target == "1"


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


# rules judge the chosen room

ZRULE = {"aylor": [{"to": 500, "go": None}, {"from": 600, "to": 610, "go": None}, {"go": 500}]}


def zarea_map() -> FakeMap:
    """Return a map where aylor has rooms 480, 520 and 605."""
    view = FakeMap()
    view.rooms = {"480": "aylor", "520": "aylor", "605": "aylor", "5": "outside"}
    return view


@pytest.mark.parametrize(("landing", "target"), [("480", "480"), ("605", "605"), ("520", "500")])
def test_rule_judges_the_portal_landing(landing: str, target: str) -> None:
    """A landing in a keep range is kept; one outside every range is redirected."""
    view = zarea_map()
    view.exits = [portal(landing)]
    plan = go(view, "aylor", rules=parse_rules(ZRULE))
    assert (plan.target, plan.via) == (target, "portal")


def test_rule_not_applied_in_the_chosen_rooms_area() -> None:
    """The character already in the chosen room's area keeps the chosen room."""
    view = zarea_map()
    view.exits = [portal("520")]
    rules = parse_rules(ZRULE)
    assert go(view, "aylor", rules=rules, current="480").target == "520"
    assert go(view, "aylor", rules=rules, current=None).target == "500"


@pytest.mark.parametrize("step", ["start", "note", "lowest"])
def test_fixed_redirect_moves_every_step(step: str) -> None:
    """A fixed redirect moves a start-room, note or lowest choice."""
    view = FakeMap()
    rules = parse_rules({"aylor": [{"go": 700}]})
    startrooms = {"aylor": 10} if step == "start" else {}
    if step == "note":
        view.notes["10"] = "aylor"
    plan = go(view, "aylor", rules=rules, startrooms=startrooms)
    assert (plan.target, plan.via) == ("700", step)


def test_rule_is_the_chosen_rooms_area() -> None:
    """A note room in another area is judged by that area's rule, not the target's."""
    view = FakeMap()
    view.notes["150"] = "aylor"
    rules = parse_rules({"aylor": [{"go": 700}], "horath": [{"to": 200, "go": None}, {"go": 112}]})
    plan = go(view, "aylor", rules=rules)
    assert (plan.target, plan.area, plan.via) == ("150", "horath", "note")
    rules = parse_rules({"aylor": [{"go": 700}], "horath": [{"go": 112}]})
    plan = go(view, "aylor", rules=rules)
    assert (plan.target, plan.area) == ("112", "horath")


def test_default_fortress_rule_judges_the_landing() -> None:
    """The default fortress rule keeps a landing in its range and moves the others."""
    view = FakeMap()
    view.rooms = {"31840": "fortress", "31860": "fortress", "5": "outside"}
    view.areas_list = [{"uid": "fortress", "name": "Made Up Fortress"}]
    rules = parse_rules(DEFAULT_RULES)
    view.exits = [portal("31840")]
    assert go(view, "fortress", rules=rules).target == "31840"
    view.exits = [portal("31860")]
    assert go(view, "fortress", rules=rules).target == "31850"


def test_area_with_only_a_rule_and_no_rooms_is_mud() -> None:
    """A rule alone does not choose a room."""
    rules = parse_rules({"empty": [{"go": 700}]})
    assert go(FakeMap(), "empty", rules=rules) == Plan("mud", None, "empty", "", "runto empty")


# nop


@pytest.mark.parametrize(
    ("words", "kept", "flag"),
    [
        (["aylor", "nop"], ["aylor"], True),
        (["nop", "aylor"], ["aylor"], True),
        (["nop", "nop", "aylor"], ["aylor"], True),
        (["aylor", "nop", "nop"], ["aylor"], True),
        (["city", "nop", "aylor"], ["city", "nop", "aylor"], True),
        (["nop"], ["nop"], True),
        (["nop", "nop"], ["nop"], True),
        (["NOP", "aylor"], ["NOP", "aylor"], False),
        (["aylor", "Nop"], ["aylor", "Nop"], False),
        (["aylor"], ["aylor"], False),
    ],
)
def test_strip_nop(words: list[str], kept: list[str], flag: bool) -> None:
    """Only a lower-case nop counts; leading and trailing ones go, a middle one stays."""
    assert strip_nop(words) == (kept, flag)


# notes


def test_note_must_match_exactly() -> None:
    """Case and surrounding spaces make a different note."""
    view = FakeMap()
    for text in ("Aylor", " aylor", "aylor "):
        view.notes = {"10": text}
        assert go(view, "aylor").via == "lowest"


def test_note_step_runs_with_noportal() -> None:
    """-n only drops the portal landing; the note step still runs."""
    view = FakeMap()
    view.notes["150"] = "aylor"
    view.exits = [portal("10")]
    plan = go(view, "aylor", noportal=True)
    assert (plan.target, plan.via) == ("150", "note")


def test_one_note_inside_and_one_outside_skip_the_step() -> None:
    """Two rooms with the note anywhere in the map are ambiguous."""
    view = FakeMap()
    view.notes = {"10": "aylor", "150": "aylor"}
    assert go(view, "aylor").via == "lowest"


# area lookup


def areas_of(*pairs: tuple[str, str]) -> list[dict[str, Any]]:
    """Return made-up areas from uid and name pairs."""
    return [{"uid": uid, "name": name} for uid, name in pairs]


def test_find_area_keyword_folds_ascii_case() -> None:
    """The keyword matches in any ASCII case."""
    areas = areas_of(("zarea", "Made Up"))
    assert find_area("ZAREA", areas) == areas[0]


def test_find_area_keywords_differing_only_in_case_fall_to_the_name() -> None:
    """Two keywords that fold together are not a keyword match."""
    areas = areas_of(("Zed", "First Place"), ("zed", "Second Place"))
    assert find_area("zed", areas) is None
    assert find_area("second", areas) == areas[1]


def test_find_area_unique_part_of_a_name() -> None:
    """A unique substring of a name, in any ASCII case, finds the area."""
    areas = areas_of(("a", "The Made Up Place"), ("b", "Other"))
    assert find_area("MADE up", areas) == areas[0]


@pytest.mark.parametrize(
    ("arg", "pairs"),
    [
        ("the", (("a", "The A"), ("b", "The B"))),
        ("made up", (("a", "Made Up"), ("b", "Made Up Two"))),
        ("a\\_c", (("a", "abc"),)),
        ("a_c", (("a", "Ac"),)),
        ("\u00fc", (("a", "\u00dcber"),)),
        ("zzz", (("a", "Place"),)),
        ("", (("a", "Place"),)),
        ("   ", (("a", "Place"),)),
    ],
)
def test_find_area_no_match(arg: str, pairs: tuple[tuple[str, str], ...]) -> None:
    """Ambiguous, literal-backslash, non-ASCII-case and empty arguments find nothing."""
    assert find_area(arg, areas_of(*pairs)) is None


def test_find_area_wildcards() -> None:
    """``%`` matches any run and ``_`` one character, as in SQL LIKE."""
    areas = areas_of(("a", "Abbbc"), ("b", "Other"))
    assert find_area("a%c", areas) == areas[0]
    assert find_area("a_c", areas_of(("a", "Abc"))) == {"uid": "a", "name": "Abc"}


def test_ambiguous_name_goes_to_the_mud() -> None:
    """An argument matching two names is not an area."""
    view = FakeMap()
    view.areas_list = areas_of(("a", "The A"), ("b", "The B"))
    assert go(view, "the") == Plan("mud", None, None, "", "runto the")


def test_lowest_room_without_a_name_is_mud() -> None:
    """The lowest room or the area having an empty name chooses no room."""
    view = FakeMap()
    view.names["1"] = ""
    assert go(view, "aylor") == Plan("mud", None, "aylor", "", "runto aylor")
    view = FakeMap()
    view.areas_list = [{"uid": "aylor", "name": ""}]
    assert go(view, "aylor") == Plan("mud", None, "aylor", "", "runto aylor")


@pytest.mark.parametrize("name", [None, "A Made Up Room"])
def test_lowest_room_with_a_missing_name_is_used(name: str | None) -> None:
    """A missing or None name passes: only an empty string fails."""
    view = FakeMap()
    view.names["1"] = name
    plan = go(view, "aylor")
    assert (plan.target, plan.via) == ("1", "lowest")


# mutation-killing tests (#107)


@pytest.mark.parametrize(
    ("requirement", "level", "tier"),
    [
        ({"tier": 0}, 0, 0),  # no level: counts as 0, not None or 1
        ({"level": 50}, 100, 0),  # no tier: counts as 0, not None
        ({"level": 0}, 100, 0),  # no tier: counts as 0, not 1
        ({}, 0, 0),
    ],
)
def test_portal_requirement_without_a_key_counts_as_zero(
    requirement: dict[str, int], level: int, tier: int
) -> None:
    """A requirement with no level or no tier asks for 0 of it."""
    assert portal_allowed(requirement, level, tier, lambda _serial: False)


def _cost_portal(touid: str, **extra: object) -> dict[str, Any]:
    """Return a portal exit from ``*`` whose cost, if any, is in ``extra``."""
    return {"fromuid": "*", "touid": touid, "dir": "x", **extra}


@pytest.mark.parametrize("cost", [{}, {"cost": "cheap"}])
def test_portal_without_a_usable_cost_counts_as_one(cost: dict[str, object]) -> None:
    """A missing or non-numeric cost is 1, so it beats a portal costing 1.5."""
    view = FakeMap()
    view.exits = [_cost_portal("1", cost=1.5), _cost_portal("10", **cost)]
    assert go(view, "aylor").target == "10"


def test_entrance_costs_are_not_used_for_a_room_the_map_does_not_know() -> None:
    """With a current room missing from the map, the lowest entrance wins over a cheaper one."""
    view = FakeMap()
    view.entrance_rooms["cougarian"] = ["647", "700"]
    view.costs = {("99999", "647"): 9.0, ("99999", "700"): 1.0}
    assert go(view, "cougarian", current="99999").target == "647"


@pytest.mark.parametrize("text", ["none", "xxxx"])
def test_find_area_without_a_uid_matches_no_keyword(text: str) -> None:
    """An area with no uid is not matched by a keyword such as ``none``."""
    assert find_area(text, [{"name": "Nameless"}]) is None


def _resolve_area(view: FakeMap, area: dict[str, Any]) -> Plan:
    """Resolve an area dict directly, from outside every area."""
    return resolve_area(
        area,
        noportal=False,
        view=view,
        current_area=None,
        rules={},
        startrooms={},
        level=100,
        tier=0,
    )


@pytest.mark.parametrize("keyword", ["none", "xxxx"])
def test_resolve_area_without_a_uid_has_no_rooms(keyword: str) -> None:
    """An area with no uid has the empty keyword, not ``none``, so no room belongs to it."""
    view = FakeMap()
    view.rooms = {"7": keyword}
    assert _resolve_area(view, {"name": "Nameless"}) == Plan("mud", None, "", "")


@pytest.mark.parametrize("note", ["None", "XXXX"])
def test_resolve_area_without_a_uid_matches_no_note(note: str) -> None:
    """An area with no uid looks up the empty note, not ``None``."""
    view = FakeMap()
    view.notes = {"7": note}
    assert _resolve_area(view, {"name": "Nameless"}).action == "mud"


def test_resolve_room_without_an_area_has_no_plan_area() -> None:
    """A room with no area gives Plan.area None, whatever the rules."""
    view = FakeMap()
    view.rooms["8"] = ""
    plan = resolve_room("8", view=view, current_area=None, rules={})
    assert plan == Plan("walk", "8", None, "room")


def test_resolve_room_into_an_area_with_an_item_clause() -> None:
    """The item clause of the room's area asks the view for the portal item."""
    view = FakeMap()
    rules = parse_rules({"cougarian": [{"item": "Icy Portal", "go": 14316}]})
    plan = resolve_room("700", view=view, current_area=None, rules=rules)
    assert plan == Plan("walk", "700", "cougarian", "room")
    view.items = {"Icy Portal"}
    plan = resolve_room("700", view=view, current_area=None, rules=rules)
    assert plan == Plan("walk", "14316", "cougarian", "room")


def test_resolve_room_plan_names_the_area_and_the_room_step() -> None:
    """The plan carries the lower-case area keyword and ``via`` of ``room``."""
    view = FakeMap()
    view.rooms["700"] = "Cougarian"
    plan = resolve_room("700", view=view, current_area="cougarian", rules={})
    assert plan == Plan("walk", "700", "cougarian", "room")
