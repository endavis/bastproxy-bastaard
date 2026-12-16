"""Tests for the moblookup plugin, with a stubbed API."""

import ast
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest

import bastaard

if TYPE_CHECKING:
    from bastproxy.libs.outputlink import LinkAnchor
    from bastproxy.plugins.core.commands import CommandResult

    from bastaard.moblookup.plugin._moblookup import MoblookupPlugin

PLUGIN_ID = "plugins.bastaard.moblookup"
MAPPER = "plugins.client.mapper"
CP = "plugins.aardwolf.cp:mobs.left.get"
GQ = "plugins.aardwolf.gq:mobs.left.get"
KILLS = "plugins.aardwolf.statdb:mobkills.rooms.get"
SUMMARY = "plugins.aardwolf.statdb:mobkills.summary.get"
HEADER = "plugins.core.commands:output.header.format"
QUEST = "plugins.aardwolf.quest:target.get"
RUNTO = "plugins.bastaard.runto:go"
ROOT = Path(bastaard.__file__).resolve().parent / "moblookup"


class FakeApi:
    """A stand-in for the bastproxy API, the mapper, runto and the aardwolf plugins."""

    def __init__(self) -> None:
        self.areas: list[dict[str, Any]] = [
            {"uid": "mosswood", "name": "The Mossy Wood"},
            {"uid": "ember", "name": "Ember Keep"},
        ]
        self.rooms: dict[str, dict[str, str]] = {
            "10": {"name": "A Quiet Glade", "area": "mosswood"},
            "11": {"name": "A Quiet Glade", "area": "mosswood"},
            "12": {"name": "A Quiet Glade Edge", "area": "mosswood"},
            "20": {"name": "The Hall", "area": "ember"},
            "21": {"name": "A Quiet Glade", "area": "ember"},
            "90": {"name": "Elsewhere", "area": "ember"},
        }
        self.current: str | None = "90"
        self.kills: list[dict[str, Any]] = []
        self.cp: list[dict[str, Any]] = []
        self.gq: list[dict[str, Any]] = []
        self.quest: dict[str, Any] = {}
        self.missing: set[str] = set()
        self.go_calls: list[str] = []
        self.go_result: tuple[bool, list[str]] = (True, ["runto: going"])
        self.kill_calls: list[tuple[str, bool]] = []
        self.summaries: list[dict[str, Any]] = []
        self.summary_calls: list[tuple[str, bool]] = []
        self.strip: Callable[[str], str] = lambda text: text
        self.args: dict[str, Any] | None = {}
        self.all_calls: list[str] = []

    def __call__(self, name: str) -> Callable[..., Any]:
        """Return the fake for an API name."""
        self.all_calls.append(name)
        table: dict[str, Callable[..., Any]] = {
            "plugins.core.commands:command.current.args.get": lambda: self.args,
            "libs.api:api.exists": lambda n: n not in self.missing,
            "plugins.core.colors:colorcode.strip": lambda text: self.strip(text),
            HEADER: lambda text: [f"== {text} =="],
            SUMMARY: self._summary,
            f"{MAPPER}:area.list": lambda: self.areas,
            f"{MAPPER}:room.get": self._room_get,
            f"{MAPPER}:room.list": self._room_list,
            f"{MAPPER}:room.current.get": lambda: self.current,
            RUNTO: self._go,
            CP: lambda: self.cp,
            GQ: lambda: self.gq,
            KILLS: self._kills,
            QUEST: lambda: self.quest,
        }
        return table[name]

    def _room_get(self, uid: str) -> dict[str, Any] | None:
        room = self.rooms.get(uid)
        return {"uid": uid, **room} if room else None

    def _room_list(self, name: str | None = None, area: str | None = None) -> list[dict[str, Any]]:
        return [
            {"uid": uid, **room}
            for uid, room in self.rooms.items()
            if (name is None or name.lower() in room["name"].lower())
            and (area is None or room["area"] == area)
        ]

    def _go(self, target: str) -> tuple[bool, list[str]]:
        self.go_calls.append(target)
        return self.go_result

    def _kills(self, name: str, exact: bool = False) -> list[dict[str, Any]]:
        self.kill_calls.append((name, exact))
        if exact:
            return [row for row in self.kills if row["name"].lower() == name.lower()]
        return [row for row in self.kills if name.lower() in row["name"].lower()]

    def _summary(self, name: str, exact: bool = False) -> list[dict[str, Any]]:
        self.summary_calls.append((name, exact))
        body = "".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in name)
        pattern = re.compile(body if exact else f".*{body}.*", re.IGNORECASE | re.DOTALL)
        return [row for row in self.summaries if pattern.fullmatch(row["name"])]


class Env:
    """The plugin with its fake API."""

    def __init__(self, plugin: "MoblookupPlugin", fake: FakeApi) -> None:
        self.plugin = plugin
        self.fake = fake

    def run(self, command: Callable[[], "CommandResult"], **args: object) -> "CommandResult":
        """Run a command with these arguments."""
        self.fake.args = args
        return command()


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Env]:
    """A plugin with a fake API; the character is in room 90 of Ember Keep."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastaard.moblookup.plugin import _moblookup

    fake = FakeApi()
    plugin = _moblookup.MoblookupPlugin.__new__(_moblookup.MoblookupPlugin)
    plugin.plugin_id = PLUGIN_ID
    plugin.api = MagicMock(side_effect=fake)
    yield Env(plugin, fake)


def text(result: "CommandResult") -> str:
    """Return the lines of a result as one text."""
    message = result.message
    return message if isinstance(message, str) else "\n".join(message)


# loading


def test_plugin_is_discovered(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The loader finds moblookup without errors."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastproxy.libs.plugins.imputils import find_packages_and_plugins

    result = find_packages_and_plugins(ROOT.parent, "bastaard.")
    assert not result.errors
    assert "bastaard.moblookup" in {p["plugin_id"] for p in result.plugins}


def test_plugin_metadata_parses(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The core reads the PLUGIN_* metadata from the package ``__init__``."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastproxy.libs.plugins.plugininfo import PluginInfo

    info = PluginInfo(PLUGIN_ID)
    info.package_path = ROOT
    info.package_init_file_path = ROOT / "__init__.py"
    info.package_import_location = "bastaard.moblookup"
    info.update_from_init()

    assert info.import_errors == []
    assert info.is_plugin
    assert info.name == "Bastaard Moblookup"
    assert not info.is_required
    assert "plugins.bastaard.runto" in info.dependencies
    assert "plugins.client.mapper" in info.dependencies


def test_plugin_class_imports_through_the_loader(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The plugin module imports and exposes a ``BasePlugin`` subclass as ``Plugin``."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastproxy.libs.plugins.imputils import importmodule
    from bastproxy.plugins._baseplugin import BasePlugin

    loaded = importmodule("bastaard.moblookup.plugin")
    assert loaded["success"], loaded["exception"]
    assert issubclass(loaded["module"].Plugin, BasePlugin)


def test_plugin_imports_no_other_plugin() -> None:
    """A plugin reaches another through its API: no import from another plugin's package."""
    for path in ROOT.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                assert not node.module.startswith(("aardwolf", "bastaard.runto")), path
                if node.module.startswith("bastproxy.plugins"):
                    assert node.module.split(".")[2] == "_baseplugin" or node.module == (
                        "bastproxy.plugins.core.commands"
                    ), path


def test_no_direct_mapper_movement() -> None:
    """Movement goes through runto: the mapper's goto and walk starts are never named."""
    for path in ROOT.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert "goto.start" not in source, path
        assert "walk.start" not in source, path


# goto


def test_goto_one_room(env: Env) -> None:
    """One room with the name in the area is the room."""
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="ember", room="The Hall")
    assert result.success
    assert env.fake.go_calls == ["20"]
    assert "room 20 (The Hall, Ember Keep)" in text(result)


def test_goto_exact_name_only(env: Env) -> None:
    """A room whose name only contains the text is not a candidate."""
    env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="A Quiet Glade")
    assert env.fake.go_calls != ["12"]


def test_goto_two_rooms_chooses_the_kill_room(env: Env) -> None:
    """With two rooms the room with kills, most first, wins."""
    env.fake.kills = [
        {"name": "A Gnarl", "room_id": 5, "kills": 9},
        {"name": "A Gnarl", "room_id": 11, "kills": 4},
        {"name": "A Gnarl", "room_id": 10, "kills": 1},
    ]
    env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="A Quiet Glade")
    assert env.fake.go_calls == ["11"]
    assert env.fake.kill_calls == [("a gnarl", True)]


def test_goto_two_rooms_without_kills_takes_the_lowest(env: Env) -> None:
    """With no kill in a candidate the lowest-numbered room is chosen."""
    env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="A Quiet Glade")
    assert env.fake.go_calls == ["10"]


def test_goto_room_name_without_area_searches_every_area(env: Env) -> None:
    """A room name alone is looked up across areas."""
    env.fake.kills = [{"name": "a gnarl", "room_id": 21, "kills": 3}]
    env.run(env.plugin._command_goto, mob="a gnarl", area="", room="A Quiet Glade")
    assert env.fake.go_calls == ["21"]


def test_goto_area_only_goes_to_the_area(env: Env) -> None:
    """With no room name the area keyword goes to runto."""
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="The Mossy Wood", room="")
    assert result.success
    assert env.fake.go_calls == ["mosswood"]


def test_goto_area_only_goes_to_the_kill_room_in_the_area(env: Env) -> None:
    """With an area and no room name, a kill room in the area wins over the area."""
    env.fake.kills = [{"name": "a gnarl", "room_id": 12, "kills": 3}]
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="")
    assert result.success
    assert env.fake.go_calls == ["12"]


def test_goto_area_only_ignores_kill_rooms_outside_the_area(env: Env) -> None:
    """Kill rooms of another area leave the area as the target."""
    env.fake.kills = [{"name": "a gnarl", "room_id": 21, "kills": 8}]
    env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="")
    assert env.fake.go_calls == ["mosswood"]


def test_goto_area_only_takes_the_most_killed_room_in_the_area(env: Env) -> None:
    """Of several kill rooms in the area the most-killed one wins."""
    env.fake.kills = [
        {"name": "a gnarl", "room_id": 21, "kills": 9},
        {"name": "a gnarl", "room_id": 11, "kills": 5},
        {"name": "a gnarl", "room_id": 12, "kills": 2},
    ]
    env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="")
    assert env.fake.go_calls == ["11"]


def test_goto_room_name_is_not_overridden_by_another_kill_room(env: Env) -> None:
    """With a room name, a kill room of the area that is not named does not win."""
    env.fake.kills = [
        {"name": "a gnarl", "room_id": 12, "kills": 9},
        {"name": "a gnarl", "room_id": 11, "kills": 1},
    ]
    env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="A Quiet Glade")
    assert env.fake.go_calls == ["11"]


def test_goto_area_when_the_room_is_not_mapped(env: Env) -> None:
    """A room name the map lacks falls back to the area."""
    env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="Nowhere")
    assert env.fake.go_calls == ["mosswood"]


def test_goto_already_in_the_area_does_not_move(env: Env) -> None:
    """In the wanted area the command reports it and sends nothing."""
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="ember", room="")
    assert result.success
    assert env.fake.go_calls == []
    assert "already in the area" in text(result)


def test_goto_area_exact_name(env: Env) -> None:
    """An area given by its exact name, case ignored, is that area."""
    env.run(env.plugin._command_goto, mob="a gnarl", area="the mossy wood", room="")
    assert env.fake.go_calls == ["mosswood"]


def test_goto_area_keyword_substring(env: Env) -> None:
    """Text inside an area keyword names that area."""
    env.run(env.plugin._command_goto, mob="a gnarl", area="moss", room="")
    assert env.fake.go_calls == ["mosswood"]


def test_goto_area_keyword_substring_takes_the_first_area(env: Env) -> None:
    """Two keywords contain the text: the first in the area list wins."""
    env.fake.areas = [{"uid": "ember", "name": "Ember Keep"}, {"uid": "member", "name": "M"}]
    env.fake.current = None
    env.run(env.plugin._command_goto, mob="a gnarl", area="mber", room="")
    assert env.fake.go_calls == ["ember"]


def test_goto_unknown_area_becomes_the_room_name(env: Env) -> None:
    """An area text that names no area is the room name; runto never gets the text."""
    env.fake.kills = [{"name": "a gnarl", "room_id": 21, "kills": 3}]
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="The Hall", room="")
    assert result.success
    assert env.fake.go_calls == ["20"]
    assert "The Hall" not in env.fake.go_calls


def test_goto_unknown_area_not_a_room_goes_nowhere(env: Env) -> None:
    """An unknown area that is no room either has nothing to go to, and runto is not asked."""
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="Far Hills", room="")
    assert not result.success
    assert "Far Hills" in text(result)
    assert env.fake.go_calls == []


def test_goto_unknown_area_replaces_a_given_room_name(env: Env) -> None:
    """The unknown area text replaces the room name that came with it."""
    env.run(env.plugin._command_goto, mob="a gnarl", area="The Hall", room="Elsewhere")
    assert env.fake.go_calls == ["20"]


def test_goto_several_rooms_without_kills_or_area_lists_them(env: Env) -> None:
    """Several rooms, no kill match and no area: nothing moves and the rooms are listed."""
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="", room="A Quiet Glade")
    assert result.success
    assert env.fake.go_calls == []
    out = text(result)
    assert "room 10 (A Quiet Glade, The Mossy Wood)" in out
    assert "room 11 (A Quiet Glade, The Mossy Wood)" in out
    assert "room 21 (A Quiet Glade, Ember Keep)" in out
    assert out.index("room 10") < out.index("room 11") < out.index("room 21")


def test_goto_several_rooms_with_an_area_still_takes_the_lowest(env: Env) -> None:
    """With an area the lowest uid is kept, as before."""
    env.run(env.plugin._command_goto, mob="a gnarl", area="ember", room="A Quiet Glade")
    env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="A Quiet Glade")
    assert env.fake.go_calls == ["21", "10"]


def test_goto_area_with_one_room_goes_to_that_room(env: Env) -> None:
    """An area with exactly one map room goes straight to the room."""
    env.fake.areas.append({"uid": "lone", "name": "Lonely Isle"})
    env.fake.rooms["300"] = {"name": "The Only Room", "area": "lone"}
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="Lonely Isle", room="")
    assert env.fake.go_calls == ["300"]
    assert "room 300 (The Only Room, Lonely Isle)" in text(result)


def test_goto_room_name_is_case_sensitive(env: Env) -> None:
    """A room name typed in another case does not match."""
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="", room="the hall")
    assert not result.success
    assert env.fake.go_calls == []


def test_goto_room_colour_codes_are_stripped(env: Env) -> None:
    """Colour codes are taken off the typed room, also one from an unknown area."""

    def strip(text_: object) -> str:
        return str(text_).replace("{c}", "").strip()

    env.plugin._plain = strip  # type: ignore[method-assign, assignment]
    env.run(env.plugin._command_goto, mob="a gnarl", area="ember", room="{c}The Hall")
    env.run(env.plugin._command_goto, mob="a gnarl", area="{c}The Hall", room="")
    assert env.fake.go_calls == ["20", "20"]


def test_goto_nothing_given(env: Env) -> None:
    """No area and no room is reported and nothing moves."""
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="", room="")
    assert not result.success
    assert "nothing to go to" in text(result)
    assert env.fake.go_calls == []


def test_goto_room_name_not_mapped_and_no_area(env: Env) -> None:
    """A room name the map lacks, with no area, has nothing to go to."""
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="", room="Nowhere")
    assert not result.success
    assert "Nowhere" in text(result)
    assert env.fake.go_calls == []


def test_goto_reports_a_failed_move(env: Env) -> None:
    """A runto failure is the result of the command."""
    env.fake.go_result = (False, ["runto: the current room is not known"])
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="ember", room="The Hall")
    assert not result.success
    assert "current room is not known" in text(result)


def test_goto_works_without_statdb(env: Env) -> None:
    """A missing statdb only drops the kill rooms."""
    env.fake.missing.add(KILLS)
    env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="A Quiet Glade")
    assert env.fake.go_calls == ["10"]
    assert env.fake.kill_calls == []


# cp and gq


def _mobs() -> list[dict[str, Any]]:
    return [
        {"name": "a moss gnarl", "location": "A Quiet Glade", "mobdead": False},
        {"name": "a brook newt", "location": "The Mossy Wood", "mobdead": True},
        {"name": "an ember imp", "location": "The Hall", "mobdead": False},
    ]


def test_cp_default_is_the_last(env: Env) -> None:
    """With no number the last mob is used, by its room name."""
    env.fake.cp = _mobs()
    result = env.run(env.plugin._command_cp, number="")
    assert env.fake.go_calls == ["20"]
    assert "campaign mob 3 of 3: an ember imp" in text(result)


def test_cp_index_and_dead_mark(env: Env) -> None:
    """A number picks that mob; an area location goes to the area; dead is marked."""
    env.fake.cp = _mobs()
    result = env.run(env.plugin._command_cp, number="2")
    assert env.fake.go_calls == ["mosswood"]
    assert "(dead)" in text(result)


def test_cp_room_name_location_is_never_sent_as_text(env: Env) -> None:
    """A location that is no area is a room name searched in the map."""
    env.fake.cp = [{"name": "a moss gnarl", "location": "Nowhere Land", "mobdead": False}]
    env.run(env.plugin._command_cp, number="")
    assert env.fake.go_calls == []


def test_cp_clamps_a_high_number(env: Env) -> None:
    """A number past the end is the last mob."""
    env.fake.cp = _mobs()
    result = env.run(env.plugin._command_cp, number="9")
    assert "mob 3 of 3" in text(result)


def test_cp_zero_is_an_error(env: Env) -> None:
    """Zero is an error and nothing moves."""
    env.fake.cp = _mobs()
    zero = env.run(env.plugin._command_cp, number="0")
    assert not zero.success
    assert env.fake.go_calls == []


def test_cp_non_numeric_goes_to_the_last(env: Env) -> None:
    """A number that is no number is the last mob, like an empty one."""
    env.fake.cp = _mobs()
    result = env.run(env.plugin._command_cp, number="x")
    assert result.success
    assert "mob 3 of 3" in text(result)
    assert env.fake.go_calls == ["20"]


def test_cp_fractional_number_is_an_error(env: Env) -> None:
    """A numeric but not whole number is an error (the original crashes) and nothing moves."""
    env.fake.cp = _mobs()
    result = env.run(env.plugin._command_cp, number="2.5")
    assert not result.success
    assert "2.5" in text(result)
    assert env.fake.go_calls == []


def test_cp_unknown_area_location_is_the_room_name(env: Env) -> None:
    """A campaign location that names no area is a room name."""
    env.fake.cp = [{"name": "a moss gnarl", "location": "The Hall", "mobdead": False}]
    env.run(env.plugin._command_cp, number="")
    assert env.fake.go_calls == ["20"]
    assert "The Hall" not in env.fake.go_calls


def test_cp_not_on_one(env: Env) -> None:
    """With no mobs left the command says so."""
    result = env.run(env.plugin._command_cp, number="")
    assert "not on a campaign" in text(result)
    assert env.fake.go_calls == []


def test_cp_api_missing(env: Env) -> None:
    """A missing cp plugin gives a clear line."""
    env.fake.missing.add(CP)
    result = env.run(env.plugin._command_cp, number="")
    assert not result.success
    assert CP in text(result)


def test_gq_picks_a_mob(env: Env) -> None:
    """gq works like cp on its own list."""
    env.fake.gq = [{"name": "a moss gnarl", "location": "A Quiet Glade", "num": 2}]
    env.fake.kills = [{"name": "a moss gnarl", "room_id": 10, "kills": 3}]
    result = env.run(env.plugin._command_gq, number="1")
    assert env.fake.go_calls == ["10"]
    assert "global quest mob 1 of 1" in text(result)


def test_gq_unknown_area_location_is_the_room_name(env: Env) -> None:
    """A global quest location that names no area is a room name."""
    env.fake.gq = [{"name": "an ember imp", "location": "The Hall", "num": 1}]
    env.run(env.plugin._command_gq, number="")
    assert env.fake.go_calls == ["20"]
    assert "The Hall" not in env.fake.go_calls


def test_gq_none_and_missing(env: Env) -> None:
    """No gq mobs, then no gq plugin."""
    assert "not on a global quest" in text(env.run(env.plugin._command_gq, number=""))
    env.fake.missing.add(GQ)
    assert not env.run(env.plugin._command_gq, number="").success


# qu


def test_qu_no_quest(env: Env) -> None:
    """An empty target is no quest."""
    assert "no quest" in text(env.run(env.plugin._command_qu))
    assert env.fake.go_calls == []


@pytest.mark.parametrize("state", ["killed", "completed"])
def test_qu_done_goes_anyway(env: Env, state: str) -> None:
    """A killed or completed quest still goes to its target."""
    env.fake.quest = {"state": state, "mob": "a moss gnarl", "area": "ember", "room": "The Hall"}
    env.run(env.plugin._command_qu)
    assert env.fake.go_calls == ["20"]


def test_qu_unknown_area_is_the_room_name(env: Env) -> None:
    """A quest area string that is no known area is the room name."""
    env.fake.quest = {"state": "active", "mob": "an imp", "area": "The Hall", "room": ""}
    env.run(env.plugin._command_qu)
    assert env.fake.go_calls == ["20"]
    assert "The Hall" not in env.fake.go_calls


def test_qu_mob_without_area_and_room_has_nothing_to_go_to(env: Env) -> None:
    """A target with a mob but no area and no room says there is nothing to go to."""
    env.fake.quest = {"state": "active", "mob": "an imp", "area": "", "room": ""}
    result = env.run(env.plugin._command_qu)
    assert "nothing to go to" in text(result)
    assert env.fake.go_calls == []


def test_qu_active_goes(env: Env) -> None:
    """An active quest runs the room choice with its mob, area and room."""
    env.fake.quest = {
        "state": "active",
        "mob": "a moss gnarl",
        "area": "The Mossy Wood",
        "room": "A Quiet Glade",
        "room_uid": None,
    }
    env.run(env.plugin._command_qu)
    assert env.fake.go_calls == ["10"]


def test_qu_api_missing(env: Env) -> None:
    """A missing quest plugin gives a clear line."""
    env.fake.missing.add(QUEST)
    assert not env.run(env.plugin._command_qu).success


# find and efind


def _entry(name: str, **fields: object) -> dict[str, Any]:
    """Return a summary entry of the kill API; the fields override the defaults."""
    entry: dict[str, Any] = {
        "name": name,
        "kills": 1,
        "levels": [],
        "xp_kills": 0,
        "total_xp": 0,
        "rooms": [],
    }
    entry.update(fields)
    return entry


def _linked(line: str) -> "tuple[LinkAnchor, ...]":
    """Return the links of an output line (none for a plain string)."""
    links: tuple[LinkAnchor, ...] = getattr(line, "links", ())
    return links


def test_find_single_match_lines(env: Env) -> None:
    """One match shows the header, the name, dashes and the stats, rooms with their links."""
    env.fake.summaries = [
        _entry(
            "a moss gnarl",
            kills=7,
            levels=[30, 12],
            xp_kills=2,
            total_xp=101,
            rooms=[{"room_id": 11, "kills": 1}, {"room_id": 10, "kills": 5}],
        )
    ]
    result = env.run(env.plugin._command_find, name=["moss"])
    lines = list(result.message)
    assert result.success
    assert lines[:3] == ["== Mob ==", "Name: a moss gnarl", "-" * 71]
    assert lines[3] == "Total Killed         : 7" + " " * 23
    assert lines[4] == "Killed at levels     : 12, 30"
    assert lines[5] == "Ave XP               : 50.5" + " " * 20
    assert lines[6] == "Killed in rooms      : "
    assert lines[7] == "10  (The Mossy Wood)  A Quiet Glade, 5 kills"
    assert lines[8] == "11  (The Mossy Wood)  A Quiet Glade, 1 kill"
    assert lines[9] == ""
    assert len(lines) == 10
    assert env.fake.summary_calls == [("moss", False)]


def test_find_room_links_run_goto(env: Env) -> None:
    """A room id is a link to the runto goto command with the id as its argument."""
    env.fake.summaries = [_entry("a gnarl", rooms=[{"room_id": 10, "kills": 1}])]
    lines = list(env.run(env.plugin._command_find, name=["gnarl"]).message)
    anchors = _linked(lines[6])
    assert len(anchors) == 1
    assert anchors[0].text == "10"
    assert anchors[0].command == "bastaard.runto.goto"
    assert anchors[0].args == ("10",)


def test_find_several_matches_are_efind_links(env: Env) -> None:
    """Several matches list the sorted names, each a link to efind."""
    env.fake.summaries = [_entry("a newt"), _entry("a gnarl"), _entry("a bat")]
    result = env.run(env.plugin._command_find, name=["a"])
    lines = list(result.message)
    assert lines == ["== The following mobs were found ==", "a bat", "a gnarl", "a newt"]
    anchors = _linked(lines[2])
    assert anchors[0].command == "bastaard.moblookup.efind"
    assert anchors[0].args == ("a gnarl",)


def test_find_no_match(env: Env) -> None:
    """No match prints no header box, only No mobs found."""
    result = env.run(env.plugin._command_find, name=["zzz"])
    assert result.success
    assert list(result.message) == ["No mobs found"]
    assert not any("==" in line for line in result.message)


@pytest.mark.parametrize(("typed", "found"), [("a mo%gnarl", True), ("a mos_ gnarl", True)])
def test_find_wildcards_reach_the_api(env: Env, typed: str, found: bool) -> None:
    """The % and _ wildcards are passed to the API as typed."""
    env.fake.summaries = [_entry("a moss gnarl")]
    result = env.run(env.plugin._command_find, name=typed.split(" "))
    assert env.fake.summary_calls == [(typed, False)]
    assert ("Name: a moss gnarl" in text(result)) is found


def test_efind_exact(env: Env) -> None:
    """efind asks for the exact name and does not match a part."""
    env.fake.summaries = [_entry("a moss gnarl"), _entry("a moss gnarl chief")]
    out = text(env.run(env.plugin._command_efind, name=["A", "Moss", "Gnarl"]))
    assert "Name: a moss gnarl\n" in out
    assert "chief" not in out
    assert env.fake.summary_calls == [("A Moss Gnarl", True)]


def test_find_merges_case_and_lower_cases(env: Env) -> None:
    """Entries that differ only in case are one mob, shown lower-cased with summed numbers."""
    env.fake.summaries = [
        _entry(
            "A Moss GNARL",
            kills=2,
            levels=[5],
            xp_kills=1,
            total_xp=10,
            rooms=[{"room_id": 10, "kills": 2}],
        ),
        _entry(
            "a moss gnarl",
            kills=3,
            levels=[5, 3],
            xp_kills=1,
            total_xp=30,
            rooms=[{"room_id": 10, "kills": 3}],
        ),
    ]
    lines = list(env.run(env.plugin._command_find, name=["gnarl"]).message)
    assert lines[1] == "Name: a moss gnarl"
    assert lines[3].startswith("Total Killed         : 5 ")
    assert lines[4] == "Killed at levels     : 3, 5"
    assert lines[5].startswith("Ave XP               : 20 ")
    assert lines[7] == "10  (The Mossy Wood)  A Quiet Glade, 5 kills"


def test_find_ave_xp_na_without_xp(env: Env) -> None:
    """With no kill that gave XP the average is n/a."""
    env.fake.summaries = [_entry("a gnarl", kills=4)]
    lines = list(env.run(env.plugin._command_find, name=["gnarl"]).message)
    assert lines[3].startswith("Ave XP") or lines[4].startswith("Ave XP")
    assert "n/a" in text(env.run(env.plugin._command_find, name=["gnarl"]))


def test_find_no_levels_or_rooms_omits_those_lines(env: Env) -> None:
    """A mob with no levels and no rooms has neither of the two labels."""
    env.fake.summaries = [_entry("a gnarl", kills=3)]
    out = text(env.run(env.plugin._command_find, name=["gnarl"]))
    assert "Killed at levels" not in out
    assert "Killed in rooms" not in out
    assert "Total Killed         : 3 " in out


def test_find_unmapped_room_and_area_are_unkn(env: Env) -> None:
    """A room not in the map, or whose area is not listed, shows Unkn."""
    env.fake.rooms["95"] = {"name": "Lost Cave", "area": "gone"}
    env.fake.summaries = [
        _entry(
            "a gnarl",
            kills=4,
            rooms=[{"room_id": 77, "kills": 1}, {"room_id": 95, "kills": 3}],
        )
    ]
    lines = list(env.run(env.plugin._command_find, name=["gnarl"]).message)
    assert lines[6] == "77  (Unkn)  1 kill"
    assert lines[7] == "95  (Unkn)  Lost Cave, 3 kills"


def test_find_rooms_sorted_by_id(env: Env) -> None:
    """Rooms come in ascending room id order, by number, not by kills or text."""
    env.fake.summaries = [
        _entry(
            "a gnarl",
            kills=3,
            rooms=[
                {"room_id": 100, "kills": 9},
                {"room_id": 20, "kills": 1},
                {"room_id": 9, "kills": 2},
            ],
        )
    ]
    lines = list(env.run(env.plugin._command_find, name=["gnarl"]).message)
    assert [line.split()[0] for line in lines[6:9]] == ["9", "20", "100"]


def test_find_kills_without_room_count_in_the_total(env: Env) -> None:
    """The total is the API kills, rooms or not."""
    env.fake.summaries = [_entry("a gnarl", kills=9, rooms=[{"room_id": 10, "kills": 2}])]
    assert "Total Killed         : 9 " in text(env.run(env.plugin._command_find, name=["gnarl"]))


def test_find_strips_colour_from_the_name(env: Env) -> None:
    """Colour codes are taken off the typed name before the lookup."""
    env.fake.strip = lambda value: value.replace("{c}", "").strip()
    env.fake.summaries = [_entry("a gnarl")]
    env.run(env.plugin._command_find, name=["{c}gnarl"])
    assert env.fake.summary_calls == [("gnarl", False)]


@pytest.mark.parametrize("words", [[], [""], ["{c}"]])
def test_find_empty_name(env: Env, words: list[str]) -> None:
    """No name, or one that is only colour codes, is refused and the API is not asked."""
    env.fake.strip = lambda value: value.replace("{c}", "").strip()
    result = env.run(env.plugin._command_find, name=words)
    assert not result.success
    assert "give a mob name" in text(result)
    assert env.fake.summary_calls == []


def test_find_statdb_missing(env: Env) -> None:
    """A missing summary API gives a clear line naming it."""
    env.fake.missing.add(SUMMARY)
    result = env.run(env.plugin._command_find, name=["moss"])
    assert not result.success
    assert SUMMARY in text(result)


def test_find_falls_back_to_text_when_a_link_is_refused(env: Env) -> None:
    """A name a link cannot carry is still listed as plain text."""
    env.fake.summaries = [_entry("a\nb"), _entry("a gnarl")]
    lines = list(env.run(env.plugin._command_find, name=["a"]).message)
    assert "a\nb" in lines


# mutation-triage gaps (#110)


def test_args_none_is_no_arguments(env: Env) -> None:
    """A command with no arguments from the core is handled as empty, not a crash."""
    env.fake.args = None
    result = env.plugin._find(exact=False)
    assert not result.success
    assert "give a mob name" in text(result)


def test_room_text_without_area_or_with_unlisted_area(env: Env) -> None:
    """A room with no area, or an area the list lacks, names no area or its keyword."""
    env.fake.rooms["91"] = {"name": "Void"}
    env.fake.rooms["92"] = {"name": "Lost Cave", "area": "gone"}
    assert env.plugin._room_text("91") == "room 91 (Void, )"
    assert env.plugin._room_text("92") == "room 92 (Lost Cave, gone)"


def test_goto_area_reports_the_move(env: Env) -> None:
    """Going to an area reports success and the lines of the move."""
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="")
    assert result.success is True
    assert list(result.message) == ["moblookup: going to the area mosswood", "runto: going"]


def test_goto_area_reports_a_failed_move(env: Env) -> None:
    """A failed move to an area is a failed result with the runto lines."""
    env.fake.go_result = (False, ["runto: no way"])
    result = env.run(env.plugin._command_goto, mob="a gnarl", area="mosswood", room="")
    assert result.success is False
    assert list(result.message) == ["moblookup: going to the area mosswood", "runto: no way"]


def test_go_mob_list_missing_api_names_the_kind(env: Env) -> None:
    """The missing-API line names campaign or global quest."""
    env.fake.missing.update({CP, GQ})
    assert "campaign is not available" in text(env.run(env.plugin._command_cp, number=""))
    assert "global quest is not available" in text(env.run(env.plugin._command_gq, number=""))


def test_cp_whole_float_number_picks_that_mob(env: Env) -> None:
    """The number 2.0 is mob 2."""
    env.fake.cp = _mobs()
    result = env.run(env.plugin._command_cp, number="2.0")
    assert "campaign mob 2 of 3: a brook newt" in text(result)
    assert env.fake.go_calls == ["mosswood"]


def test_cp_no_mobs_is_success(env: Env) -> None:
    """An empty list is reported as success."""
    result = env.run(env.plugin._command_cp, number="")
    assert result.success is True


def test_cp_zero_message(env: Env) -> None:
    """The error for zero says the number must be 1 or more."""
    env.fake.cp = _mobs()
    result = env.run(env.plugin._command_cp, number="0")
    assert result.success is False
    assert list(result.message) == ["moblookup: the number must be 1 or more, not 0"]


def test_cp_prefers_the_uncoloured_name(env: Env) -> None:
    """nocolorname is the name shown and used when the mob has one."""
    env.fake.cp = [
        {"name": "{c}a moss gnarl", "nocolorname": "a moss gnarl", "location": "mosswood"}
    ]
    env.fake.kills = [{"name": "a moss gnarl", "room_id": 12, "kills": 3}]
    result = env.run(env.plugin._command_cp, number="")
    assert next(iter(result.message)) == "moblookup: campaign mob 1 of 1: a moss gnarl - mosswood"
    assert env.fake.kill_calls == [("a moss gnarl", True)]


def test_cp_dead_marker_only_on_dead_mobs(env: Env) -> None:
    """The header marks a dead mob and leaves a live mob unmarked."""
    env.fake.cp = _mobs()
    dead = env.run(env.plugin._command_cp, number="2")
    live = env.run(env.plugin._command_cp, number="1")
    assert next(iter(dead.message)) == (
        "moblookup: campaign mob 2 of 3: a brook newt (dead) - The Mossy Wood"
    )
    assert next(iter(live.message)) == (
        "moblookup: campaign mob 1 of 3: a moss gnarl - A Quiet Glade"
    )


def test_cp_area_location_goes_to_the_kill_room_there(env: Env) -> None:
    """A mob whose location is an area goes to its kill room in that area."""
    env.fake.cp = [{"name": "a moss gnarl", "location": "mosswood", "mobdead": False}]
    env.fake.kills = [{"name": "a moss gnarl", "room_id": 12, "kills": 3}]
    result = env.run(env.plugin._command_cp, number="")
    assert env.fake.go_calls == ["12"]
    assert "room 12 (A Quiet Glade Edge, The Mossy Wood)" in text(result)


def test_find_statdb_missing_names_the_kill_list(env: Env) -> None:
    """The missing-API line says the kill list is not available."""
    env.fake.missing.add(SUMMARY)
    result = env.run(env.plugin._command_find, name=["moss"])
    assert text(result) == f"moblookup: the kill list is not available (needs {SUMMARY})"


def test_find_several_matches_is_success(env: Env) -> None:
    """A list of several matches is a successful result."""
    env.fake.summaries = [_entry("a newt"), _entry("a bat")]
    assert env.run(env.plugin._command_find, name=["a"]).success is True
