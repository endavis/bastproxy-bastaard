"""Tests for the pure moblookup helpers."""

import pytest

from bastaard.moblookup.libs import (
    Choice,
    MobSummary,
    area_keyword,
    ave_xp,
    choose_room,
    exact_rooms,
    kill_room,
    label_line,
    merge_summaries,
    pick,
    same_name,
    stat_line,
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
    assert area_keyword("old keep", areas) == "keep"
    assert area_keyword("ember keep", AREAS) == "ember"
    assert area_keyword("MOSSWOOD", AREAS) == "mosswood"
    assert area_keyword("nowhere", AREAS) is None
    assert area_keyword("  ", AREAS) is None


def test_area_keyword_substring_of_the_keyword() -> None:
    """Text inside a keyword matches it; the first area in list order wins."""
    assert area_keyword("moss", AREAS) == "mosswood"
    assert area_keyword(" WOOD ", AREAS) == "mosswood"
    # both keywords contain the text: the list order decides
    areas = [{"uid": "ember_keep", "name": "A"}, {"uid": "keep", "name": "B"}]
    assert area_keyword("keep", areas) == "ember_keep"


def test_area_keyword_name_beats_keyword_substring() -> None:
    """An exact area name wins even when another area's keyword contains the text."""
    areas = [{"uid": "mosswood", "name": "A"}, {"uid": "x", "name": "moss"}]
    assert area_keyword("moss", areas) == "x"


def test_exact_rooms_is_case_sensitive_exact_and_ordered() -> None:
    """Only the identical name counts, lowest number first, with a text uid last."""
    rooms = [
        {"uid": "100", "name": "Glade"},
        {"uid": "20", "name": "glade "},
        {"uid": "25", "name": "Glade "},
        {"uid": "30", "name": "Glade Edge"},
        {"uid": "35", "name": "glade"},
        {"uid": "x", "name": "Glade"},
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


def test_merge_summaries_merges_sorts_and_totals() -> None:
    """Entries merge by ASCII-lower name; numbers add, levels union, rooms by id."""
    entries = [
        {
            "name": "A Moss Gnarl",
            "kills": 2,
            "levels": [9],
            "xp_kills": 1,
            "total_xp": 4,
            "rooms": [{"room_id": 6, "kills": 1}, {"room_id": 5, "kills": 1}],
        },
        {
            "name": "a brook newt",
            "kills": 1,
            "levels": [],
            "xp_kills": 0,
            "total_xp": 0,
            "rooms": [],
        },
        {
            "name": "a moss gnarl",
            "kills": 3,
            "levels": [2, 9],
            "xp_kills": 2,
            "total_xp": 6,
            "rooms": [{"room_id": 6, "kills": 4}],
        },
    ]
    mobs = merge_summaries(entries)
    assert [mob.name for mob in mobs] == ["a brook newt", "a moss gnarl"]
    assert mobs[1] == MobSummary("a moss gnarl", 5, [2, 9], 3, 10, [(5, 1), (6, 5)])
    assert merge_summaries([]) == []


def test_merge_summaries_folds_only_ascii() -> None:
    """A non-ASCII capital is kept, so two such names do not merge."""
    mobs = merge_summaries([{"name": "\u00c9a", "kills": 1}, {"name": "\u00e9a", "kills": 1}])
    assert [mob.name for mob in mobs] == ["\u00c9a", "\u00e9a"]


def test_ave_xp() -> None:
    """The average is 14 significant digits; no XP kills is n/a."""
    assert ave_xp(101, 2) == "50.5"
    assert ave_xp(10, 3) == "3.3333333333333"
    assert ave_xp(9, 3) == "3"
    assert ave_xp(0, 0) == "n/a"


def test_stat_and_label_lines() -> None:
    """The label pads to 20, the value to 16 plus a tail of spaces."""
    assert stat_line("Total Killed", 7) == "Total Killed         : 7" + " " * 15 + " " * 3 + " " * 5
    assert label_line("Killed in rooms") == "Killed in rooms      : "


def test_kill_room_most_killed_candidate() -> None:
    """The first kill room that is a candidate wins, even with one candidate."""
    assert kill_room(["7", "8"], ["5", "8", "7"]) == Choice("8", "kills")
    assert kill_room(["7"], ["7"]) == Choice("7", "kills")


def test_kill_room_none() -> None:
    """No kill room among the candidates, or no candidate, is no choice."""
    assert kill_room(["7", "8"], ["5"]) == Choice(None)
    assert kill_room([], ["5"]) == Choice(None)


def test_pick_empty_list_message() -> None:
    """Picking from nothing says so."""
    with pytest.raises(ValueError, match=r"^there is nothing to pick from$"):
        pick([], None)


def test_merge_summaries_none_name_is_the_empty_name() -> None:
    """A None name becomes the empty name, not the text ``none``."""
    assert [mob.name for mob in merge_summaries([{"name": None}])] == [""]


def test_merge_summaries_missing_name_is_the_empty_name() -> None:
    """An entry with no name merges under the empty name."""
    merged = merge_summaries([{"kills": 2}, {"name": "", "kills": 3}])
    assert [(mob.name, mob.kills) for mob in merged] == [("", 5)]


def test_merge_summaries_missing_counts_default_to_zero() -> None:
    """An entry with only a name adds nothing to the counts."""
    assert merge_summaries([{"name": "a gnarl"}]) == [MobSummary("a gnarl")]


def test_merge_summaries_missing_counts_add_nothing_to_a_merge() -> None:
    """A later entry without counts leaves the earlier counts as they are."""
    merged = merge_summaries(
        [
            {"name": "a gnarl", "kills": 2, "xp_kills": 1, "total_xp": 30},
            {"name": "A GNARL"},
        ]
    )
    assert (merged[0].kills, merged[0].xp_kills, merged[0].total_xp) == (2, 1, 30)


def test_merge_summaries_room_without_kills_counts_zero() -> None:
    """A room entry with no kills adds no kills to that room."""
    merged = merge_summaries(
        [
            {"name": "a gnarl", "rooms": [{"room_id": 7}]},
            {"name": "a gnarl", "rooms": [{"room_id": 7, "kills": 4}, {"room_id": 9}]},
        ]
    )
    assert merged[0].rooms == [(7, 4), (9, 0)]
