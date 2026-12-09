"""Tests for the pure moblookup helpers."""

import pytest

from bastaard.moblookup.libs import (
    Choice,
    area_keyword,
    choose_room,
    exact_rooms,
    group_kills,
    kill_room,
    pick,
    same_name,
    split_location,
)

AREAS = [
    {"uid": "mosswood", "name": "The Mossy Wood"},
    {"uid": "ember", "name": "Ember Keep"},
    {"uid": "keep", "name": "Old Keep"},
]


def test_same_name_ignores_case_and_outer_spaces() -> None:
    """Names match exactly apart from case and outer spaces."""
    assert same_name("  A Gnarl ", "a gnarl")
    assert not same_name("a gnarl", "a gnarled")
    assert same_name(None, "")


def test_area_keyword_prefers_the_exact_name() -> None:
    """An exact area name wins over a keyword that is another area's uid."""
    areas = [{"uid": "a", "name": "keep"}, {"uid": "keep", "name": "Old Keep"}]
    assert area_keyword("Keep", areas) == "a"
    assert area_keyword("ember keep", AREAS) == "ember"
    assert area_keyword("MOSSWOOD", AREAS) == "mosswood"
    assert area_keyword("nowhere", AREAS) is None
    assert area_keyword("  ", AREAS) is None


def test_split_location_area_or_room_name() -> None:
    """A location that names an area is an area; other text is a room name."""
    assert split_location("The Mossy Wood", AREAS) == ("mosswood", "")
    assert split_location(" A Quiet Glade ", AREAS) == ("", "A Quiet Glade")


def test_exact_rooms_filters_substrings_and_orders_numbers() -> None:
    """Only exact names count, lowest number first, with a text uid last."""
    rooms = [
        {"uid": "100", "name": "Glade"},
        {"uid": "20", "name": "glade "},
        {"uid": "30", "name": "Glade Edge"},
        {"uid": "x", "name": "GLADE"},
        {"uid": "20", "name": "Glade"},
    ]
    assert exact_rooms(rooms, "Glade") == ["20", "100", "x"]


def test_choose_room_only_one() -> None:
    """One candidate is the room, whatever the kills say."""
    assert choose_room(["7"], ["9"]) == Choice("7", "only")


def test_choose_room_by_kills() -> None:
    """With several candidates the first kill room that is a candidate wins."""
    assert choose_room(["7", "8"], ["5", "8", "7"]) == Choice("8", "kills")


def test_choose_room_first() -> None:
    """With no kill match the lowest number wins, numerically."""
    assert choose_room(["100", "20"], ["5"]) == Choice("20", "first")


def test_choose_room_empty() -> None:
    """No candidates gives no room."""
    assert choose_room([], ["5"]) == Choice(None)


def test_pick_default_clamp_and_errors() -> None:
    """None and a high number give the last; below 1 and an empty list are errors."""
    assert pick(["a", "b", "c"], None) == (3, "c")
    assert pick(["a", "b", "c"], 2) == (2, "b")
    assert pick(["a", "b", "c"], 9) == (3, "c")
    with pytest.raises(ValueError, match="1 or more"):
        pick(["a"], 0)
    with pytest.raises(ValueError, match="nothing"):
        pick([], None)


def test_group_kills_groups_sorts_and_totals() -> None:
    """Rows group by mob name, rooms most kills first, mobs by name."""
    rows = [
        {"name": "a moss gnarl", "room_id": 5, "kills": 2},
        {"name": "A Brook Newt", "room_id": 9, "kills": 1},
        {"name": "A Moss Gnarl", "room_id": 6, "kills": 7},
    ]
    mobs = group_kills(rows)
    assert [mob.name for mob in mobs] == ["A Brook Newt", "a moss gnarl"]
    assert mobs[1].total == 9
    assert mobs[1].rooms == [("6", 7), ("5", 2)]
    assert group_kills([]) == []


def test_kill_room_most_killed_candidate() -> None:
    """The first kill room that is a candidate wins, even with one candidate."""
    assert kill_room(["7", "8"], ["5", "8", "7"]) == Choice("8", "kills")
    assert kill_room(["7"], ["7"]) == Choice("7", "kills")


def test_kill_room_none() -> None:
    """No kill room among the candidates, or no candidate, is no choice."""
    assert kill_room(["7", "8"], ["5"]) == Choice(None)
    assert kill_room([], ["5"]) == Choice(None)
