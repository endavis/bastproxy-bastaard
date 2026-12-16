"""The pure runto rules: parsing, validation, canonical text and the ported Lua rules."""

import json
import shlex
from collections.abc import Callable

import pytest

from bastaard.runto.libs import (
    DEFAULT_RULES,
    DEFAULT_STARTROOMS,
    Clause,
    RuleError,
    apply_rule,
    canonical,
    parse_rules,
    parse_startrooms,
    rules_problem,
    rules_text,
    startrooms_problem,
    startrooms_text,
)

RULES = parse_rules(DEFAULT_RULES)
GVOZD = "Icy Portal of Gvozd"


def owning(*names: str) -> Callable[[str], bool]:
    """Return an ownership check for the named items."""
    return lambda name: name in names


NONE = owning()


def test_defaults_parse_and_validate() -> None:
    """The defaults are valid and survive the converter unchanged."""
    assert rules_problem(DEFAULT_RULES) == ""
    assert startrooms_problem(DEFAULT_STARTROOMS) == ""
    assert rules_text(canonical(DEFAULT_RULES)) == canonical(DEFAULT_RULES)
    assert rules_text(DEFAULT_RULES) == canonical(DEFAULT_RULES)
    assert startrooms_text(canonical(DEFAULT_STARTROOMS)) == canonical(DEFAULT_STARTROOMS)
    assert len(RULES) == len(DEFAULT_RULES)


@pytest.mark.parametrize(
    ("area", "uid", "owned", "expected"),
    [
        ("cougarian", "650", (), "14316"),
        ("cougarian", "100", (), "100"),
        ("cougarian", "20000", (), "14316"),
        ("sahuagin", "34615", (), "34615"),
        ("sahuagin", "34620", (), "34601"),
        ("sahuagin", "34000", (), "34000"),
        ("darklight", "19700", (), "19644"),
        ("horath", "200", (), "112"),
        ("ft1", "1230", (), "1227"),
        ("deathtrap", "1770", (), "1768"),
        ("deathtrap", "1772", (), "1767"),
        ("uplanes", "10835", (), "10835"),
        ("uplanes", "10834", (), "10820"),
        ("lplanes", "240", (), "236"),
        ("lplanes", "5", (), "29364"),
        ("fortress", "31860", (), "31850"),
        ("fortress", "31875", (), "31875"),
        ("lagoon", "30500", (), "30549"),
        ("gauntlet", "31700", (), "31685"),
        ("foolish", "26000", (), "25825"),
        ("ruins", "16000", ("A Heliodor Shard",), "16853"),
        ("ruins", "16000", ("A Crystal Shard",), "16818"),
        ("ruins", "16000", (), "16805"),
        ("helegear", "30722", (GVOZD,), "30722"),
        ("helegear", "30800", (GVOZD,), "31721"),
        ("helegear", "30722", (), "30699"),
        ("tirna", "1", (), "20147"),
        ("scarred", "1", (), "34036"),
        ("vlad", "1", (), "15970"),
        ("nottingham", "1", (), "11077"),
        ("empyrean", "1", (), "14042"),
        ("nenukon", "1", (), "31784"),
    ],
)
def test_lua_equivalence(area: str, uid: str, owned: tuple[str, ...], expected: str) -> None:
    """The data gives the room the Lua function gave."""
    assert apply_rule(RULES[area], uid, owning(*owned)) == expected


def test_no_default_rule_does_nothing() -> None:
    """Every default area has a clause that sends the walk somewhere; item-only rules are gone."""
    assert all(any(c.go is not None for c in clauses) for clauses in RULES.values())
    for area in ("sanctity", "blackrose", "dsr", "paradise"):
        assert area not in RULES


def test_legacy_item_only_rule_is_a_no_op() -> None:
    """A saved rule with an item and a null go still loads and keeps the target."""
    legacy = parse_rules({"madeup": [{"item": "A Made Up Wing", "go": None}]})
    owns = owning("A Made Up Wing")
    assert apply_rule(legacy["madeup"], "77", owns) == "77"
    assert apply_rule(legacy["madeup"], "77", NONE) == "77"


def test_non_numeric_uid_matches_only_unbounded() -> None:
    """A uid that is not a number is not inside a range."""
    clauses = [Clause(go=1, low=0, high=9), Clause(go=2)]
    assert apply_rule(clauses, "abc", NONE) == "2"


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("{nope", "rules: not JSON: "),
        ("[]", "rules: the rules must be a JSON object of area keyword to clause list"),
        ('{"a": 1}', "rules: area 'a': must be a list of clauses"),
        ('{"a": [1]}', "rules: area 'a' clause 1: must be an object"),
        ('{"tirna": [{"gp": 1}]}', "rules: area 'tirna' clause 1: unknown key 'gp'"),
        ('{"tirna": [{"from": 1}]}', "rules: area 'tirna' clause 1: missing 'go'"),
        (
            '{"tirna": [{"go": true}]}',
            "rules: area 'tirna' clause 1: 'go' must be a room number or null",
        ),
        (
            '{"tirna": [{"go": -1}]}',
            "rules: area 'tirna' clause 1: 'go' must be a room number or null",
        ),
        (
            '{"a": [{"go": 1}, {"go": 1, "from": 900, "to": 800}]}',
            "rules: area 'a' clause 2: 'from' 900 is above 'to' 800",
        ),
        ('{"a": [{"go": 1, "to": "x"}]}', "rules: area 'a' clause 1: 'to' must be a room number"),
        (
            '{"a": [{"go": 1, "item": " "}]}',
            "rules: area 'a' clause 1: 'item' must be a non-empty name",
        ),
        ('{" ": [{"go": 1}]}', "rules: an area keyword is empty"),
    ],
)
def test_rules_problem_messages(value: str, message: str) -> None:
    """Each mistake has its own message."""
    assert rules_problem(value).startswith(message)


def test_converter_leaves_non_json_alone() -> None:
    """Text that is not JSON comes back stripped so the validator's message shows."""
    assert rules_text("  nope ") == "nope"
    assert rules_problem(rules_text("nope")).startswith("rules: not JSON")


def test_area_keys_are_lower_cased() -> None:
    """Area keywords are case-folded."""
    assert list(parse_rules('{"TirNa": [{"go": 5}]}')) == ["tirna"]


def test_canonical_is_safe_in_quotes_and_pipes() -> None:
    """No quote, pipe or percent survives, and the item name round-trips."""
    name = "A 'quoted' | piped % item"
    text = canonical({"x": [{"item": name, "go": 1}]})
    assert not set(text) & {"'", "|", "%"}
    assert parse_rules(text)["x"][0].item == name
    assert rules_text(text) == text


def test_default_setting_fits_the_argument_limit() -> None:
    """The set command with the defaults stays under the 8192 character limit."""
    assert len("rules '" + canonical(DEFAULT_RULES) + "'") < 8192


DOCUMENTED = [
    ("rules", """{"tirna": [{"go": 20147}]}"""),
    (
        "rules",
        """{"rebellion": [{"from": 10330, "to": 10344, "go": 10329}], "tirna": [{"go": 20147}]}""",
    ),
    ("rules", """{"ruins": [{"item": "A Heliodor Shard", "go": 16853}, {"go": 16805}]}"""),
    ("startrooms", """{"mistridge": 4473, "zodiac": 15857}"""),
    ("rules", "{}"),
]


@pytest.mark.parametrize(("name", "value"), DOCUMENTED)
def test_documented_set_lines(name: str, value: str) -> None:
    """The documented set lines split into a name and one value that passes the checks."""
    line = f"#bp.bastaard.runto.set {name} '{value}'"
    arguments = line.removeprefix("#bp.bastaard.runto.set ")
    assert "|" not in arguments
    assert shlex.split(arguments) == [name, value]
    if name == "rules":
        assert rules_problem(rules_text(value)) == ""
    else:
        assert startrooms_problem(startrooms_text(value)) == ""
    json.loads(value)


@pytest.mark.parametrize("value", ['{"a": "x"}', '{"a": 0}', '{"a": true}', '{"a": -3}', "[]"])
def test_startrooms_rejects_bad_values(value: str) -> None:
    """A start room is a positive room number."""
    with pytest.raises(RuleError):
        parse_startrooms(value)
    assert startrooms_problem(value).startswith("startrooms: ")


def test_startrooms_parse() -> None:
    """Valid start rooms parse with lower case keys."""
    assert parse_startrooms('{"Zodiac": 15857}') == {"zodiac": 15857}


def test_canonical_sorts_keys() -> None:
    """The canonical text of a dict lists its keys in sorted order, whatever the input order."""
    assert canonical({"b": 1, "a": 2}) == '{"a": 2, "b": 1}'
    assert canonical({"a": 2, "b": 1}) == canonical({"b": 1, "a": 2})


def test_canonical_escapes_with_lower_case_hex() -> None:
    """A pipe is written as the lower case JSON escape, next to the quote and percent."""
    assert canonical("a|b'c%d") == '"a\\u007cb\\u0027c\\u0025d"'


@pytest.mark.parametrize("key", ["from", "to"])
def test_room_zero_is_accepted_as_a_bound(key: str) -> None:
    """Room 0 is a valid ``from`` or ``to``."""
    clause = parse_rules({"a": [{key: 0, "go": 5}]})["a"][0]
    assert (clause.low if key == "from" else clause.high) == 0


def test_room_zero_is_accepted_as_go() -> None:
    """Room 0 is a valid ``go``."""
    assert parse_rules({"a": [{"go": 0}]})["a"][0].go == 0


def test_bad_from_error_names_the_area_and_clause() -> None:
    """A bad ``from`` is reported with the area and clause it belongs to."""
    assert rules_problem('{"a": [{"go": 1, "from": "x"}]}').startswith(
        "rules: area 'a' clause 1: 'from' must be a room number"
    )


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("[]", "startrooms: the start rooms must be a JSON object of area keyword to room number"),
        ('{" ": 5}', "startrooms: an area keyword is empty"),
        (
            '{"Zodiac": 0}',
            "startrooms: area 'zodiac': the start room must be a positive room number",
        ),
    ],
)
def test_startrooms_problem_messages(value: str, message: str) -> None:
    """Each start rooms mistake has its own message."""
    assert startrooms_problem(value) == message


def test_start_room_one_is_accepted() -> None:
    """The smallest positive room, 1, is a valid start room."""
    assert parse_startrooms({"a": 1}) == {"a": 1}


def test_text_of_an_unencodable_value_is_its_str() -> None:
    """A value JSON cannot encode converts to its plain text, for the validator to reject."""
    assert rules_text({1, 2}) == "{1, 2}"
    assert startrooms_text({1}) == "{1}"
