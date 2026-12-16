"""Tests for the runto plugin, with a stubbed API."""

import ast
import logging
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest

import bastaard
from bastaard.runto.libs import (
    DEFAULT_RULES,
    DEFAULT_STARTROOMS,
    canonical,
    rules_problem,
    rules_text,
)

if TYPE_CHECKING:
    from bastproxy.libs.records import NetworkData
    from bastproxy.plugins.core.commands import CommandResult

    from bastaard.runto.plugin._runto import RuntoPlugin

PLUGIN_ID = "plugins.bastaard.runto"
EQ_CARRIED = "plugins.aardwolf.eq:portal.list.carried"
MAPPER = "plugins.client.mapper"
HOLE = "11910"
SHARD = "A Heliodor Shard"


class FakeApi:
    """A stand-in for the bastproxy API, the mapper and eq."""

    def __init__(self) -> None:
        self.settings: dict[str, Any] = {}
        self.converters: dict[str, Callable[[Any], Any]] = {}
        self.validators: dict[str, Callable[[Any], str]] = {}
        self.setting_kwargs: dict[str, dict[str, Any]] = {}
        self.areas: list[dict[str, Any]] = [
            {"uid": "aylor", "name": "City of Aylor"},
            {"uid": "horath", "name": "Horath Hills"},
            {"uid": "ruins", "name": "The Ruins"},
            {"uid": "sendhian", "name": "Sendhian"},
            {"uid": "vidblain", "name": "Vidblain"},
        ]
        self.rooms: dict[str, str] = {
            "1": "aylor",
            "10": "aylor",
            "150": "horath",
            "300": "ruins",
            "40": "sendhian",
            "30": "vidblain",
            "31": "vidblain",
            "5": "outside",
            HOLE: "outside",
        }
        self.exits: dict[str, list[dict[str, Any]]] = {}
        self.current: str | None = "5"
        self.walks: list[tuple[str, bool, bool]] = []
        self.walk_result = True
        self.gotos: list[tuple[str, bool, bool]] = []
        self.goto_result = True
        self.paths: dict[str, dict[str, Any]] = {}
        self.path_calls: list[tuple[str, str, bool, bool]] = []
        self.costs: dict[tuple[str, str], float] = {}
        self.eq_present = True
        self.speedwalk_present = False
        self.speedwalk_result = True
        self.speedwalks: list[str] = []
        self.speedwalk_run_present = False
        self.speedwalk_run_result = True
        self.speedwalk_runs: list[str] = []
        self.carried: object = []
        self.carried_calls = 0
        self.gmcp: dict[str, Any] = {}
        self.args: dict[str, Any] | None = {}
        self.setting_gets: list[tuple[object, str]] = []
        self.record: dict[str, Any] = {}
        self.notes: dict[str, str] = {}

    def __call__(self, name: str) -> Callable[..., Any]:
        """Return the fake for an API name."""
        table: dict[str, Callable[..., Any]] = {
            "plugins.core.settings:setting.add": self._setting_add,
            "plugins.core.settings:setting.get": self._setting_get,
            "plugins.core.settings:setting.set": self.setting_set,
            "plugins.core.commands:command.current.args.get": lambda: self.args,
            "plugins.core.events:event.current.record.get": lambda: self.record,
            "libs.net.protocols:gmcp.value.get": self._gmcp_get,
            "libs.api:api.exists": self._api_exists,
            f"{MAPPER}:area.list": lambda: self.areas,
            f"{MAPPER}:room.get": self._room_get,
            f"{MAPPER}:room.list": self._room_list,
            f"{MAPPER}:room.note.get": lambda uid: self.notes.get(uid),
            f"{MAPPER}:room.current.get": lambda: self.current,
            f"{MAPPER}:exit.list": lambda uid: self.exits.get(uid, []),
            f"{MAPPER}:walk.start": self._walk_start,
            f"{MAPPER}:goto.start": self._goto_start,
            f"{MAPPER}:path.get": self._path_get,
            EQ_CARRIED: self._carried_get,
            "plugins.aardwolf.mapper:speedwalk.goto": self._speedwalk_goto,
            "plugins.aardwolf.mapper:speedwalk.run": self._speedwalk_run,
        }
        return table[name]

    def _setting_get(self, pid: object, name: str) -> object:
        self.setting_gets.append((pid, name))
        return self.settings[name]

    def _carried_get(self) -> object:
        self.carried_calls += 1
        return self.carried

    def _gmcp_get(self, path: str, default: object = None) -> object:
        return self.gmcp.get(path, default)

    def _speedwalk_goto(self, target: str) -> bool:
        self.speedwalks.append(target)
        return self.speedwalk_result

    def _speedwalk_run(self, area: str) -> bool:
        self.speedwalk_runs.append(area)
        return self.speedwalk_run_result

    def _api_exists(self, name: str) -> bool:
        if name == "plugins.aardwolf.mapper:speedwalk.run":
            return self.speedwalk_run_present
        if name == "plugins.aardwolf.mapper:speedwalk.goto":
            return self.speedwalk_present
        return self.eq_present if name.startswith("plugins.aardwolf.eq") else True

    def _setting_add(
        self,
        pid: str,
        name: str,
        default: str,
        stype: Callable[[Any], Any],
        help: str,
        nocolor: bool,
        validator: Callable[[Any], str],
    ) -> None:
        self.converters[name] = stype
        self.validators[name] = validator
        self.setting_kwargs[name] = {"nocolor": nocolor, "validator": validator}
        self.settings[name] = stype(default)

    def setting_set(self, pid: str, name: str, value: object) -> bool:
        """Store a value the way the settings plugin does."""
        converted = self.converters[name](value)
        error = self.validators[name](converted)
        if error:
            raise ValueError(error)
        self.settings[name] = converted
        return True

    def _room_get(self, uid: str) -> dict[str, Any] | None:
        return {"uid": uid, "area": self.rooms[uid]} if uid in self.rooms else None

    def _room_list(self, area: str | None = None) -> list[dict[str, Any]]:
        return [{"uid": u, "area": a} for u, a in self.rooms.items() if area is None or a == area]

    def _walk_start(self, target: str, portals: bool = True, recalls: bool = True) -> bool:
        self.walks.append((target, portals, recalls))
        return self.walk_result

    def _path_get(
        self, start: str, target: str, portals: bool = True, recalls: bool = True
    ) -> dict[str, Any] | None:
        self.path_calls.append((start, target, portals, recalls))
        cost = self.costs.get((start, target))
        if cost is not None:
            return {"cost": cost}
        return self.paths.get(target)

    def _goto_start(self, target: str, portals: bool = True, recalls: bool = True) -> bool:
        self.gotos.append((target, portals, recalls))
        return self.goto_result


class Env:
    """The plugin under test with its fake API and captured mud and client lines."""

    def __init__(
        self,
        plugin: "RuntoPlugin",
        fake: FakeApi,
        mud: list[str],
        client: list[str],
        mud_data: list["NetworkData"],
        client_data: list["NetworkData"],
    ) -> None:
        self.plugin = plugin
        self.fake = fake
        self.mud = mud
        self.client = client
        self.mud_data = mud_data
        self.client_data = client_data

    def _run(
        self, command: Callable[[], "CommandResult"], words: tuple[str, ...], noportal: bool
    ) -> "CommandResult":
        self.fake.args = {"target": list(words), "noportal": noportal}
        return command()

    def runto(self, *words: str, noportal: bool = False) -> "CommandResult":
        """Run the runto command."""
        return self._run(self.plugin._command_runto, words, noportal)

    def goto(self, *words: str, noportal: bool = False) -> "CommandResult":
        """Run the goto command."""
        return self._run(self.plugin._command_goto, words, noportal)

    def walk(self, *words: str, noportal: bool = False) -> "CommandResult":
        """Run the walk command."""
        return self._run(self.plugin._command_walk, words, noportal)

    def event(self, callback: Callable[[], None], **record: object) -> None:
        """Call an event callback with a record."""
        self.fake.record = record
        callback()


def build(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: FakeApi) -> Env:
    """Build a plugin with a fake API and fake sends, and load it."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastaard.runto.plugin import _runto

    mud: list[str] = []
    client: list[str] = []
    mud_data: list[NetworkData] = []
    client_data: list[NetworkData] = []

    class FakeMud:
        def __init__(self, message: "NetworkData") -> None:
            self.message = message

        def __call__(self) -> None:
            mud_data.append(self.message)
            mud.extend(str(item.line) for item in self.message)

    class FakeClient(FakeMud):
        def __call__(self) -> None:
            client_data.append(self.message)
            client.extend(str(item.line) for item in self.message)

    monkeypatch.setattr(_runto, "SendDataDirectlyToMud", FakeMud)
    monkeypatch.setattr(_runto, "SendDataDirectlyToClient", FakeClient)
    plugin = _runto.RuntoPlugin.__new__(_runto.RuntoPlugin)
    plugin.plugin_id = PLUGIN_ID
    plugin.api = MagicMock(side_effect=fake)
    plugin._phook_init_plugin()
    plugin._phook_initialize()
    return Env(plugin, fake, mud, client, mud_data, client_data)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Env]:
    """A loaded plugin; the character is in room 5 of no mapped area."""
    yield build(monkeypatch, tmp_path, FakeApi())


def test_plugin_is_discovered(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The loader finds runto without errors, and the hello placeholder is gone."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastproxy.libs.plugins.imputils import find_packages_and_plugins

    root = Path(bastaard.__file__).resolve().parent
    result = find_packages_and_plugins(root, "bastaard.")
    assert not result.errors
    ids = {p["plugin_id"] for p in result.plugins}
    assert "bastaard.runto" in ids
    assert "bastaard.hello" not in ids
    assert not (root / "hello").exists()


def test_plugin_metadata_parses(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The core reads the PLUGIN_* metadata from the package ``__init__``."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastproxy.libs.plugins.plugininfo import PluginInfo

    package_path = Path(bastaard.__file__).resolve().parent / "runto"
    info = PluginInfo(PLUGIN_ID)
    info.package_path = package_path
    info.package_init_file_path = package_path / "__init__.py"
    info.package_import_location = "bastaard.runto"
    info.update_from_init()

    assert info.import_errors == []
    assert info.is_plugin
    assert info.name == "Bastaard Runto"
    assert info.author == "Bast"
    assert info.version == 1
    assert not info.is_required
    assert "plugins.client.mapper" in info.dependencies
    assert "plugins.aardwolf.mapper" in info.dependencies


def test_plugin_class_imports_through_the_loader(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The plugin module imports and exposes a ``BasePlugin`` subclass as ``Plugin``."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastproxy.libs.plugins.imputils import importmodule
    from bastproxy.plugins._baseplugin import BasePlugin

    loaded = importmodule("bastaard.runto.plugin")
    assert loaded["success"], loaded["exception"]
    assert issubclass(loaded["module"].Plugin, BasePlugin)


def test_plugin_imports_no_other_plugin() -> None:
    """A plugin reaches another through its API: no import from another plugin's package."""
    root = Path(bastaard.__file__).resolve().parent / "runto"
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                assert not node.module.startswith("aardwolf"), path
                if node.module.startswith("bastproxy.plugins"):
                    assert node.module.split(".")[2] in {"_baseplugin"} or node.module in {
                        "bastproxy.plugins.core.commands",
                        "bastproxy.plugins.core.events",
                    }, path


def test_after_load_adds_both_settings(env: Env) -> None:
    """The settings hold the canonical default text, with nocolor and a validator."""
    assert env.fake.settings["rules"] == canonical(DEFAULT_RULES)
    assert env.fake.settings["startrooms"] == canonical(DEFAULT_STARTROOMS)
    for kwargs in env.fake.setting_kwargs.values():
        assert kwargs["nocolor"] is True
        assert callable(kwargs["validator"])


def test_walk_area_walks(env: Env) -> None:
    """walk <area> walks to the chosen room with portals and recalls."""
    result = env.walk("aylor")
    assert result.success
    assert env.fake.walks == [("1", True, True)]


@pytest.mark.parametrize("command", ["goto", "walk", "runto"])
@pytest.mark.parametrize("words", [("aylor", "nop"), ("nop", "aylor")])
def test_nop_word_drops_the_portal_landing(env: Env, command: str, words: tuple[str, ...]) -> None:
    """The word nop before or after the target acts as -n for every command."""
    env.fake.exits["*"] = [{"touid": "10", "cost": 1}]
    assert getattr(env, command)(*words).success
    sent = env.fake.walks if command == "walk" else env.fake.gotos
    if command == "runto":
        sent = env.fake.gotos or env.fake.walks
    assert sent[-1][0] == "1"
    assert env.mud == []


def test_nop_word_with_the_flag(env: Env) -> None:
    """nop and -n together still work."""
    env.fake.exits["*"] = [{"touid": "10", "cost": 1}]
    assert env.goto("aylor", "nop", noportal=True).success
    assert env.fake.gotos[-1][0] == "1"


def test_go_api_does_not_parse_nop(env: Env) -> None:
    """Only the commands read the word nop; the API takes the text as it is."""
    success, lines = env.plugin._api_go("aylor nop")
    assert not success
    assert env.fake.gotos == []
    assert "no path to Aylor recall" in lines[0]


def test_note_anywhere_in_the_map_is_walked_to(env: Env) -> None:
    """The note room is in another area; that area's rule moves it."""
    env.fake.notes = {"150": "aylor"}
    assert env.walk("aylor").success
    assert env.fake.walks == [("112", True, True)]


def test_runto_area_goes_to_the_cheapest_entrance(env: Env) -> None:
    """Exits from other areas make entrances; `*`, `**`, -1 and same-area exits do not."""
    env.fake.rooms["11"] = "aylor"
    env.fake.rooms["12"] = "aylor"
    env.fake.exits = {
        "*": [{"touid": "1"}],
        "**": [{"touid": "1"}],
        "5": [{"touid": "-1"}, {"touid": "12"}],
        "150": [{"touid": "11"}, {"touid": "10"}],
        "1": [{"touid": "10"}],
    }
    env.fake.costs = {("5", "11"): 7.0, ("5", "12"): 2.0}
    env.walk("aylor", noportal=True)
    assert env.fake.walks == [("12", True, True)]
    env.fake.walks.clear()
    env.fake.costs = {}
    env.walk("aylor", noportal=True)
    assert env.fake.walks == [("10", True, True)]


def test_runto_noportal(env: Env) -> None:
    """--noportal (and -n, the same flag) only drops the portal landing; the walk keeps both."""
    env.walk("aylor", noportal=True)
    assert env.fake.walks == [("1", True, True)]


def test_runto_area_name_is_joined(env: Env) -> None:
    """A multi-word area name is joined."""
    env.walk("city", "of", "aylor")
    assert env.fake.walks == [("1", True, True)]


def test_runto_rule_applies(env: Env) -> None:
    """An area with a default rule goes where the rule says."""
    env.walk("horath")
    assert env.fake.walks == [("112", True, True)]


def test_unknown_text_goes_to_the_mud(env: Env) -> None:
    """runto xyz with no path to Aylor recall sends nothing and fails."""
    result = env.runto("xyz")
    assert not result.success
    assert "no path to Aylor recall" in result.message[0]
    assert env.mud == []
    assert env.fake.walks == []
    assert env.fake.gotos == []


def test_room_not_in_the_map(env: Env) -> None:
    """A room number the map lacks is reported and nothing is sent."""
    result = env.runto("99999")
    assert not result.success
    assert "room 99999 is not in the map" in result.message[0]
    assert env.mud == []
    assert env.fake.walks == []


def test_walk_room_and_already_there(env: Env) -> None:
    """walk <room> walks to a room; in the room it says so."""
    assert env.walk("150").success
    assert env.fake.walks == [("112", True, True)]
    env.fake.current = "10"
    result = env.walk("10")
    assert result.success
    assert "already" in result.message[0]
    assert len(env.fake.walks) == 1


def test_walk_failure(env: Env) -> None:
    """walk.start returning False gives a failure result."""
    env.fake.walk_result = False
    result = env.walk("aylor")
    assert not result.success
    assert "current room is not known" in result.message[0]


def test_setstart(env: Env) -> None:
    """setstart merges the room into the setting and the next runto walks there."""
    env.fake.current = "10"
    result = env.plugin._command_setstart()
    assert result.success
    assert result.message == ["Zone: aylor now has start room of 10"]
    assert '"aylor": 10' in env.fake.settings["startrooms"]
    assert '"zodiac": 15857' in env.fake.settings["startrooms"]
    env.fake.current = "5"
    env.walk("aylor")
    assert env.fake.walks == [("10", True, True)]


def test_setstart_unknown_room(env: Env) -> None:
    """With an unknown current room it fails and changes nothing."""
    before = env.fake.settings["startrooms"]
    env.fake.current = None
    assert not env.plugin._command_setstart().success
    env.fake.current = "777"
    assert not env.plugin._command_setstart().success
    assert env.fake.settings["startrooms"] == before


def test_set_rules_changes_routing(env: Env) -> None:
    """Editing the rules setting changes where runto walks, with no code change."""
    env.fake.setting_set(PLUGIN_ID, "rules", '{"aylor": [{"go": 10}]}')
    env.walk("aylor")
    assert env.fake.walks[-1] == ("10", True, True)
    with pytest.raises(ValueError, match="rules: not JSON"):
        env.fake.setting_set(PLUGIN_ID, "rules", "nope")
    assert rules_problem(env.fake.settings["rules"]) == ""
    assert rules_text(env.fake.settings["rules"]) == env.fake.settings["rules"]


def test_item_gated_clause_uses_carried_list(env: Env) -> None:
    """A carried portal with exactly the name changes the room; eq absent counts as not owned."""
    env.fake.setting_set(
        PLUGIN_ID, "rules", '{"ruins": [{"item": "A Heliodor Shard", "go": 301}, {"go": 300}]}'
    )
    env.fake.carried = [{"serial": 4, "name": SHARD, "level": 1}]
    env.walk("ruins")
    assert env.fake.walks[-1][0] == "301"
    env.fake.carried = [{"serial": 4, "name": "A Heliodor Shard Fragment", "level": 1}]
    env.walk("ruins")
    assert env.fake.walks[-1][0] == "300"
    env.fake.carried = []
    env.walk("ruins")
    assert env.fake.walks[-1][0] == "300"
    env.fake.carried = [{"serial": 4, "name": SHARD, "level": 1}]
    env.fake.eq_present = False
    env.walk("ruins")
    assert env.fake.walks[-1][0] == "300"


def test_serial_portal_needs_carried_serial(env: Env) -> None:
    """A portal that needs an item is used only when the carried list has its serial."""
    env.fake.exits["*"] = [
        {"touid": "10", "cost": 1, "requirement": {"level": 1, "tier": 0, "serial": 8}}
    ]
    env.walk("aylor")
    assert env.fake.walks[-1][0] == "1"
    env.fake.carried = [{"serial": 8, "name": "A Made Up Portal", "level": 1}]
    env.walk("aylor")
    assert env.fake.walks[-1][0] == "10"
    env.fake.eq_present = False
    env.walk("aylor")
    assert env.fake.walks[-1][0] == "1"


def test_carried_list_is_read_once_per_trip(env: Env) -> None:
    """Several item and serial checks in one trip read the carried list once."""
    env.fake.setting_set(
        PLUGIN_ID,
        "rules",
        '{"ruins": [{"item": "A Made Up Gem", "go": 301}, {"item": "A Made Up Rod", "go": 302},'
        ' {"go": 300}]}',
    )
    env.fake.exits["*"] = [
        {"touid": "10", "cost": 1, "requirement": {"level": 1, "tier": 0, "serial": 8}},
        {"touid": "1", "cost": 2, "requirement": {"level": 1, "tier": 0, "serial": 9}},
    ]
    env.fake.carried = [{"serial": 8, "name": "A Made Up Rod", "level": 1}]
    env.walk("ruins")
    assert env.fake.walks[-1][0] == "302"
    assert env.fake.carried_calls == 1


@pytest.mark.parametrize("bad", [None, "nope", {"serial": 8, "name": "A Made Up Gem"}, 5])
def test_non_list_carried_owns_nothing(env: Env, bad: object) -> None:
    """A carried result that is not a list owns nothing, and does not raise."""
    env.fake.setting_set(PLUGIN_ID, "rules", '{"ruins": [{"item": "A Made Up Gem", "go": 301}]}')
    env.fake.carried = bad
    env.walk("ruins")
    assert env.fake.walks[-1][0] != "301"


def test_legacy_item_only_rules_setting_loads(env: Env) -> None:
    """A saved rules setting with an item-only, null-go rule loads and keeps the target."""
    env.fake.setting_set(PLUGIN_ID, "rules", '{"aylor": [{"item": "A Made Up Wing", "go": null}]}')
    env.fake.carried = [{"serial": 1, "name": "A Made Up Wing", "level": 1}]
    env.walk("aylor")
    assert env.fake.walks[-1][0] == "1"


def test_level_comes_from_gmcp(env: Env) -> None:
    """The portal's level is checked against GMCP, and 201 is assumed when it is missing."""
    env.fake.exits["*"] = [{"touid": "10", "cost": 1, "requirement": {"level": 150, "tier": 0}}]
    env.fake.gmcp = {"char.status.level": 100, "char.base.tier": 0}
    env.walk("aylor")
    assert env.fake.walks[-1][0] == "1"
    env.fake.gmcp = {}
    env.walk("aylor")
    assert env.fake.walks[-1][0] == "10"


# the Vidblain hole


def hole_exit(touid: str) -> dict[str, Any]:
    """Return the hole exit."""
    return {"dir": "enter hole", "touid": touid, "cost": 1}


def test_known_hole_walks_normally(env: Env) -> None:
    """With the hole known and a portal path there is no trip."""
    env.fake.exits[HOLE] = [hole_exit("30")]
    env.fake.paths["40"] = portal_path("40")
    env.walk("sendhian")
    assert env.fake.walks == [("40", True, True)]


def test_unknown_hole_first_trip(env: Env) -> None:
    """The first trip goes to the hole, goes in, then walks on."""
    env.walk("sendhian")
    assert env.fake.gotos == [(HOLE, True, True)]
    env.event(env.plugin._eventcb_room_arrived, uid=HOLE, previous="5")
    assert env.mud == ["enter hole"]
    env.event(env.plugin._eventcb_room_arrived, uid="30", previous=HOLE)
    assert env.fake.walks[-1] == ("40", True, True)
    env.event(env.plugin._eventcb_room_arrived, uid="40", previous="30")
    assert env.mud == ["enter hole"]


def test_trip_from_the_hole_room_goes_in_at_once(env: Env) -> None:
    """In the hole room already, the command is sent without walking."""
    env.fake.current = HOLE
    env.runto("sendhian")
    assert env.mud == ["enter hole"]
    assert env.fake.walks == []


def test_trip_walk_failure_reported(env: Env) -> None:
    """A trip that cannot start reports the unknown room and keeps nothing pending."""
    env.fake.goto_result = False
    assert not env.runto("sendhian").success
    env.event(env.plugin._eventcb_room_arrived, uid=HOLE, previous="5")
    assert env.mud == []


def test_arrival_after_pending_start_failure_reports(env: Env) -> None:
    """When the walk on cannot start, the client is told."""
    env.walk("sendhian")
    env.event(env.plugin._eventcb_room_arrived, uid=HOLE, previous="5")
    env.fake.walk_result = False
    env.event(env.plugin._eventcb_room_arrived, uid="30", previous=HOLE)
    assert env.client == ["runto: could not start the walk to 40"]


def test_walk_failed_and_disconnect_clear_the_trip(env: Env) -> None:
    """A failed walk or a disconnect ends the pending trip."""
    for callback in (env.plugin._eventcb_walk_failed, env.plugin._eventcb_disconnect):
        env.runto("sendhian")
        env.event(callback)
        env.event(env.plugin._eventcb_room_arrived, uid=HOLE, previous="5")
        assert env.mud == []
        env.fake.walks.clear()


# goto and walk


def test_goto_sends_the_whole_path(env: Env) -> None:
    """goto <area> goes through goto.start and never walks."""
    result = env.goto("aylor")
    assert result.success
    assert "going to room 1" in result.message[0]
    assert env.fake.gotos == [("1", True, True)]
    assert env.fake.walks == []


def test_walk_does_not_goto(env: Env) -> None:
    """walk <area> goes through walk.start and never sends the whole path."""
    result = env.walk("aylor")
    assert result.success
    assert "walking to room 1" in result.message[0]
    assert env.fake.walks == [("1", True, True)]
    assert env.fake.gotos == []


def test_noportal_on_goto_and_walk(env: Env) -> None:
    """-n only drops the portal landing; goto and walk still use portals and recalls."""
    env.goto("aylor", noportal=True)
    env.walk("aylor", noportal=True)
    assert env.fake.gotos == [("1", True, True)]
    assert env.fake.walks == [("1", True, True)]


def test_runto_is_goto(env: Env) -> None:
    """runto is kept as another name for goto."""
    assert env.runto("aylor").success
    assert env.fake.gotos == [("1", True, True)]
    assert env.fake.walks == []
    env.runto("aylor", noportal=True)
    assert env.fake.gotos[-1] == ("1", True, True)


def test_goto_and_walk_take_a_room_uid(env: Env) -> None:
    """A room number goes through the rule of its area; in the room it says so."""
    assert env.goto("150").success
    assert env.walk("150").success
    assert env.fake.gotos == [("112", True, True)]
    assert env.fake.walks == [("112", True, True)]
    env.fake.current = "10"
    for command in (env.goto, env.walk):
        result = command("10")
        assert result.success
        assert "already" in result.message[0]
    assert len(env.fake.gotos) == 1
    assert len(env.fake.walks) == 1


def test_goto_failure(env: Env) -> None:
    """goto.start returning False gives a failure result."""
    env.fake.goto_result = False
    result = env.goto("aylor")
    assert not result.success
    assert "current room is not known" in result.message[0]


def test_goto_and_walk_fall_back_to_the_mud(env: Env) -> None:
    """With no path to Aylor recall, both fail, send nothing, and nothing goes or walks."""
    for result in (env.goto("xyz"), env.walk("xyz")):
        assert not result.success
        assert "no path to Aylor recall" in result.message[0]
    assert env.mud == []
    assert env.fake.gotos == []
    assert env.fake.walks == []


def test_goto_known_hole_inside_vidblain_is_one_goto(env: Env) -> None:
    """A goto that does not cross the hole is a single goto, with the hole known."""
    env.fake.exits[HOLE] = [hole_exit("30")]
    env.fake.current = "30"
    env.goto("sendhian")
    assert env.fake.gotos == [("40", True, True)]
    assert env.fake.walks == []
    assert env.mud == []


def test_goto_known_hole_outside_vidblain_is_one_goto(env: Env) -> None:
    """A goto to an area outside Vidblain is a single goto, with the hole known."""
    env.fake.exits[HOLE] = [hole_exit("30")]
    env.goto("aylor")
    assert env.fake.gotos == [("1", True, True)]
    assert env.fake.walks == []
    assert env.mud == []


# entering Vidblain: the mapper's shortest path decides


def hole_path(target: str) -> dict[str, Any]:
    """Return a path from outside that goes through the hole."""
    steps = [
        {"fromuid": "5", "touid": HOLE, "dir": "n", "cost": 1, "requirement": None},
        {"fromuid": HOLE, "touid": "30", "dir": "enter hole", "cost": 1, "requirement": None},
    ]
    return {"start": "5", "target": target, "cost": 2, "steps": steps}


def portal_path(target: str) -> dict[str, Any]:
    """Return a path from outside that reaches Vidblain by a portal."""
    steps = [{"fromuid": "5", "touid": "30", "dir": "portal", "cost": 1, "requirement": None}]
    return {"start": "5", "target": target, "cost": 1, "steps": steps}


def arrive(env: Env, uid: str, previous: str = "5") -> None:
    """Fire a room arrival."""
    env.event(env.plugin._eventcb_room_arrived, uid=uid, previous=previous)


@pytest.mark.parametrize("command", ["goto", "walk", "runto"])
def test_trip_goes_to_the_hole_first_with_a_goto(env: Env, command: str) -> None:
    """From elsewhere the first leg is goto.start to the hole room, for every command."""
    env.fake.paths["40"] = hole_path("40")
    assert getattr(env, command)("sendhian").success
    assert env.fake.gotos == [(HOLE, True, True)]
    assert env.fake.walks == []
    assert env.mud == []
    assert env.fake.path_calls == [("5", "40", True, True)]


def test_arrival_at_the_hole_sends_enter_hole_once(env: Env) -> None:
    """On the arrival at the hole room `enter hole` is sent, once."""
    env.fake.paths["40"] = hole_path("40")
    env.goto("sendhian")
    arrive(env, HOLE)
    assert env.mud == ["enter hole"]
    arrive(env, HOLE)
    assert env.mud == ["enter hole"]


def test_goto_lands_in_vidblain_and_goes_on(env: Env) -> None:
    """After `enter hole` the first Vidblain arrival starts goto.start, once."""
    env.fake.paths["40"] = hole_path("40")
    env.goto("sendhian")
    arrive(env, HOLE)
    arrive(env, "31", HOLE)
    assert env.fake.gotos == [(HOLE, True, True), ("40", True, True)]
    assert env.fake.walks == []
    arrive(env, "30", "31")
    assert len(env.fake.gotos) == 2


def test_walk_lands_in_vidblain_and_walks_on(env: Env) -> None:
    """A walk goes to the hole by goto.start, then walk.start runs from the landing room."""
    env.fake.paths["40"] = hole_path("40")
    env.walk("sendhian")
    arrive(env, HOLE)
    arrive(env, "30", HOLE)
    assert env.fake.gotos == [(HOLE, True, True)]
    assert env.fake.walks == [("40", True, True)]


def test_noportal_keeps_portals_and_recalls_on_every_leg(env: Env) -> None:
    """-n changes no leg: the path search, the hole leg and the last leg use both."""
    env.fake.paths["40"] = hole_path("40")
    env.goto("sendhian", noportal=True)
    assert env.fake.path_calls == [("5", "40", True, True)]
    assert env.fake.gotos == [(HOLE, True, True)]
    arrive(env, HOLE)
    arrive(env, "30", HOLE)
    assert env.fake.gotos[-1] == ("40", True, True)
    env.walk("sendhian", noportal=True)
    arrive(env, HOLE)
    arrive(env, "31", HOLE)
    assert env.fake.walks == [("40", True, True)]


def test_already_at_the_hole_sends_enter_hole_at_once(env: Env) -> None:
    """In the hole room there is no leg to it; goto and walk go on after landing."""
    env.fake.current = HOLE
    env.fake.paths["40"] = hole_path("40")
    assert env.goto("sendhian").success
    assert env.mud == ["enter hole"]
    assert env.fake.gotos == []
    arrive(env, "30", HOLE)
    assert env.fake.gotos == [("40", True, True)]
    env.walk("sendhian")
    arrive(env, "30", HOLE)
    assert env.fake.walks == [("40", True, True)]


def test_vidblain_arrival_during_the_hole_leg_does_nothing(env: Env) -> None:
    """Only the hole room moves the trip on; other arrivals are ignored."""
    env.fake.paths["40"] = hole_path("40")
    env.goto("sendhian")
    arrive(env, "30")
    arrive(env, "10")
    arrive(env, "9999")
    assert env.mud == []
    assert env.fake.gotos == [(HOLE, True, True)]
    assert env.client == []


def test_arrival_outside_vidblain_after_enter_hole_does_nothing(env: Env) -> None:
    """After `enter hole` the trip waits through rooms outside Vidblain."""
    env.fake.paths["40"] = hole_path("40")
    env.goto("sendhian")
    arrive(env, HOLE)
    arrive(env, "10", HOLE)
    arrive(env, "9999", "10")
    assert env.fake.gotos == [(HOLE, True, True)]
    assert env.client == []
    arrive(env, "30", "10")
    assert env.fake.gotos[-1] == ("40", True, True)


def test_arrival_at_the_hole_without_a_trip_does_nothing(env: Env) -> None:
    """The hole room or a Vidblain room with no pending trip sends and starts nothing."""
    arrive(env, HOLE)
    arrive(env, "30", HOLE)
    assert env.mud == []
    assert env.fake.gotos == []
    assert env.fake.walks == []


def test_start_failure_after_landing_keeps_the_failure_line(env: Env) -> None:
    """When goto.start or walk.start cannot start from the landing room, the client is told."""
    env.fake.paths["40"] = hole_path("40")
    env.goto("sendhian")
    arrive(env, HOLE)
    env.fake.goto_result = False
    arrive(env, "30", HOLE)
    assert env.client == ["runto: could not start the trip to 40"]
    env.fake.goto_result = True
    env.walk("sendhian")
    arrive(env, HOLE)
    env.fake.walk_result = False
    arrive(env, "30", HOLE)
    assert env.client[-1] == "runto: could not start the walk to 40"


def test_goto_to_the_hole_failure_is_reported_and_clears_the_trip(env: Env) -> None:
    """When the leg to the hole cannot start, today's failure line shows and nothing waits."""
    env.fake.goto_result = False
    for command in (env.goto, env.walk):
        result = command("sendhian")
        assert not result.success
        assert "current room is not known" in result.message[0]
    arrive(env, HOLE)
    arrive(env, "30", HOLE)
    assert env.mud == []
    assert env.fake.walks == []


def test_portal_path_into_vidblain_starts_directly(env: Env) -> None:
    """A shortest path that reaches Vidblain by a portal skips runto vidblain."""
    env.fake.paths["40"] = portal_path("40")
    env.goto("sendhian")
    env.walk("sendhian")
    assert env.mud == []
    assert env.fake.gotos == [("40", True, True)]
    assert env.fake.walks == [("40", True, True)]
    env.event(env.plugin._eventcb_room_arrived, uid="30", previous="5")
    assert env.fake.gotos == [("40", True, True)]
    assert env.fake.walks == [("40", True, True)]


def test_no_path_into_vidblain_takes_the_hole_route(env: Env) -> None:
    """With no path from the map, the trip goes to the hole, enters it and goes on."""
    assert env.goto("sendhian").success
    assert env.fake.gotos == [(HOLE, True, True)]
    arrive(env, HOLE)
    assert env.mud == ["enter hole"]
    arrive(env, "30", HOLE)
    assert env.fake.gotos[-1] == ("40", True, True)


def test_unknown_current_room_is_the_old_failure(env: Env) -> None:
    """With no current room nothing is sent and the start reports the failure."""
    env.fake.current = None
    env.fake.goto_result = False
    result = env.goto("sendhian")
    assert not result.success
    assert "current room is not known" in result.message[0]
    assert env.mud == []


def test_trip_inside_vidblain_is_a_single_start(env: Env) -> None:
    """Inside Vidblain no path search and no runto vidblain: one start."""
    env.fake.current = "30"
    env.goto("sendhian")
    env.walk("sendhian")
    assert env.fake.gotos == [("40", True, True)]
    assert env.fake.walks == [("40", True, True)]
    assert env.mud == []
    assert env.fake.path_calls == []


def test_trip_outside_vidblain_is_unchanged(env: Env) -> None:
    """A trip that does not enter Vidblain is a single start, with no path search."""
    env.goto("aylor")
    env.walk("aylor")
    assert env.fake.gotos == [("1", True, True)]
    assert env.fake.walks == [("1", True, True)]
    assert env.mud == []
    assert env.fake.path_calls == []


def test_a_later_trip_replaces_the_pending_one(env: Env) -> None:
    """A trip that does not enter Vidblain forgets one waiting for the landing."""
    env.goto("sendhian")
    env.goto("aylor")
    arrive(env, HOLE)
    arrive(env, "30", HOLE)
    assert env.mud == []
    assert env.fake.gotos == [(HOLE, True, True), ("1", True, True)]


def test_walk_failed_and_disconnect_forget_the_waiting_trip(env: Env) -> None:
    """A failed walk or a disconnect ends a trip in either stage."""
    for callback in (env.plugin._eventcb_walk_failed, env.plugin._eventcb_disconnect):
        env.goto("sendhian")
        env.event(callback)
        arrive(env, HOLE)
        env.goto("sendhian")
        arrive(env, HOLE)
        env.event(callback)
        arrive(env, "30", HOLE)
    assert env.fake.gotos == [(HOLE, True, True)] * 4
    assert env.fake.walks == []
    assert env.mud == ["enter hole"] * 2


def test_runto_vidblain_is_never_sent(env: Env) -> None:
    """No route sends the MUD's `runto vidblain`."""
    for path in (hole_path("40"), None):
        env.fake.paths.clear()
        if path:
            env.fake.paths["40"] = path
        env.goto("sendhian")
        arrive(env, HOLE)
        arrive(env, "30", HOLE)
        env.walk("sendhian")
        arrive(env, HOLE)
        arrive(env, "30", HOLE)
    assert env.mud
    assert "runto vidblain" not in env.mud


# the go API


def test_go_api_area_goes_with_the_whole_path(env: Env) -> None:
    """go(<area>) sends the whole path and returns success with the lines."""
    success, lines = env.plugin._api_go("aylor")
    assert success
    assert "going to room 1" in lines[0]
    assert env.fake.gotos == [("1", True, True)]
    assert env.fake.walks == []


def test_go_api_room(env: Env) -> None:
    """go(<room>) goes to the room through the rule of its area."""
    success, _lines = env.plugin._api_go("150")
    assert success
    assert env.fake.gotos == [("112", True, True)]


def test_go_api_whole_false_walks(env: Env) -> None:
    """whole=False walks step by step."""
    success, lines = env.plugin._api_go("aylor", whole=False)
    assert success
    assert "walking to room 1" in lines[0]
    assert env.fake.walks == [("1", True, True)]
    assert env.fake.gotos == []


def test_go_api_noportal(env: Env) -> None:
    """noportal drops the portal landing room, as -n does."""
    env.fake.exits = {"*": [{"touid": "10"}]}
    env.plugin._api_go("aylor", noportal=True)
    assert env.fake.gotos == [("1", True, True)]


def test_go_api_unknown_text_goes_to_the_mud(env: Env) -> None:
    """With no path to Aylor recall, unknown text sends nothing and fails."""
    success, lines = env.plugin._api_go("xyz")
    assert not success
    assert env.mud == []
    assert "no path to Aylor recall" in lines[0]
    assert env.fake.gotos == []


def test_go_api_unknown_current_room(env: Env) -> None:
    """goto.start failing gives False and the failure line."""
    env.fake.goto_result = False
    success, lines = env.plugin._api_go("aylor")
    assert not success
    assert lines == ["runto: the current room is not known"]


def test_go_api_returns_a_list_for_a_str_message(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    """A command result with one str line becomes a one-item list."""
    from bastproxy.plugins.core.commands import CommandResult

    monkeypatch.setattr(env.plugin, "_go", lambda *_a: CommandResult(True, "one line"))
    assert env.plugin._api_go("x") == (True, ["one line"])


# speedwalk fallback when the map has no path


NO_PATH_TEXT = "no mapped path to room 1; walking the area's speedwalk route"


def test_speedwalk_fallback_for_goto(env: Env) -> None:
    """With no path and the API present, goto walks the speedwalk route."""
    env.fake.speedwalk_present = True
    result = env.goto("aylor")
    assert result.success
    assert NO_PATH_TEXT in result.message[0]
    assert env.fake.speedwalks == ["1"]
    assert env.fake.gotos == []
    assert env.fake.walks == []


def test_speedwalk_fallback_for_walk(env: Env) -> None:
    """walk takes the same fallback."""
    env.fake.speedwalk_present = True
    result = env.walk("aylor")
    assert result.success
    assert NO_PATH_TEXT in result.message[0]
    assert env.fake.speedwalks == ["1"]
    assert env.fake.gotos == []
    assert env.fake.walks == []


@pytest.mark.parametrize("whole", [True, False])
def test_speedwalk_fallback_for_the_go_api(env: Env, whole: bool) -> None:
    """The go API takes the fallback too."""
    env.fake.speedwalk_present = True
    success, lines = env.plugin._api_go("aylor", whole=whole)
    assert success
    assert NO_PATH_TEXT in lines[0]
    assert env.fake.speedwalks == ["1"]
    assert env.fake.gotos == []
    assert env.fake.walks == []


def test_speedwalk_not_used_when_a_path_exists(env: Env) -> None:
    """A mapped path means the normal start."""
    env.fake.speedwalk_present = True
    env.fake.paths["1"] = {"steps": []}
    assert env.goto("aylor").success
    assert env.fake.speedwalks == []
    assert env.fake.gotos == [("1", True, True)]


def test_speedwalk_api_missing_is_the_old_behaviour(env: Env) -> None:
    """Without the API the start runs and path.get is not called."""
    assert env.goto("aylor").success
    assert env.fake.speedwalks == []
    assert env.fake.gotos == [("1", True, True)]
    assert env.fake.path_calls == []


def test_speedwalk_api_declining_is_the_old_behaviour(env: Env) -> None:
    """When the API returns False the normal start runs."""
    env.fake.speedwalk_present = True
    env.fake.speedwalk_result = False
    assert env.goto("aylor").success
    assert env.fake.speedwalks == ["1"]
    assert env.fake.gotos == [("1", True, True)]
    env.fake.goto_result = False
    result = env.goto("aylor")
    assert not result.success
    assert "current room is not known" in result.message[0]


def test_speedwalk_not_used_without_a_current_room(env: Env) -> None:
    """With no current room the fallback is skipped."""
    env.fake.speedwalk_present = True
    env.fake.current = None
    env.fake.goto_result = False
    result = env.goto("aylor")
    assert not result.success
    assert env.fake.speedwalks == []
    assert env.fake.path_calls == []


def test_speedwalk_leaves_the_hole_route_alone(env: Env) -> None:
    """Into Vidblain with no path the trip still goes to the hole."""
    env.fake.speedwalk_present = True
    assert env.goto("sendhian").success
    assert env.fake.gotos == [(HOLE, True, True)]
    assert env.fake.speedwalks == []


# an area the map has no room for: recall, then the mud's runto

RECALL = "32418"


def with_recall_path(env: Env) -> None:
    """Give the fake map a path from the current room to Aylor recall."""
    env.fake.paths[RECALL] = {"cost": 1, "steps": []}


def test_speedwalk_run_takes_the_area(env: Env) -> None:
    """With speedwalk.run present and accepting, the area's route is walked, nothing sent."""
    env.fake.areas.append({"uid": "labyrinth", "name": "The Labyrinth"})
    env.fake.speedwalk_run_present = True
    result = env.runto("labyrinth")
    assert result.success
    assert "speedwalk route" in result.message[0]
    assert env.fake.speedwalk_runs == ["labyrinth"]
    assert env.mud == []
    assert env.fake.gotos == []
    arrive(env, RECALL)
    assert env.mud == []


def test_speedwalk_run_declining_falls_through(env: Env) -> None:
    """When speedwalk.run returns False the recall trip is used, with the raw text for unknown."""
    env.fake.speedwalk_run_present = True
    env.fake.speedwalk_run_result = False
    with_recall_path(env)
    assert env.runto("xyz").success
    assert env.fake.speedwalk_runs == ["xyz"]
    assert env.fake.gotos == [(RECALL, True, True)]


def test_recall_then_runto_by_goto(env: Env) -> None:
    """With a path to recall, goto it and send runto once on arrival."""
    env.fake.areas.append({"uid": "labyrinth", "name": "The Labyrinth"})
    with_recall_path(env)
    result = env.runto("labyrinth")
    assert result.success
    assert "going to Aylor recall (32418), then sending 'runto labyrinth'" in result.message[0]
    assert env.fake.gotos == [(RECALL, True, True)]
    assert env.mud == []
    arrive(env, RECALL)
    assert env.mud == ["runto labyrinth"]
    arrive(env, RECALL)
    assert env.mud == ["runto labyrinth"]


def test_recall_trip_walks_in_walk_mode(env: Env) -> None:
    """walk uses walk.start for the leg to recall."""
    with_recall_path(env)
    assert env.walk("xyz").success
    assert env.fake.walks == [(RECALL, True, True)]
    assert env.fake.gotos == []
    arrive(env, RECALL)
    assert env.mud == ["runto xyz"]


@pytest.mark.parametrize("whole", [True, False])
def test_recall_trip_for_the_go_api(env: Env, whole: bool) -> None:
    """The go API starts the recall leg by goto or walk as whole says."""
    with_recall_path(env)
    success, lines = env.plugin._api_go("xyz", whole=whole)
    assert success
    assert "going to Aylor recall" in lines[0]
    assert (env.fake.gotos if whole else env.fake.walks) == [(RECALL, True, True)]
    assert (env.fake.walks if whole else env.fake.gotos) == []


def test_arrival_at_another_room_sends_nothing(env: Env) -> None:
    """Rooms on the way to recall send nothing and keep the trip pending."""
    with_recall_path(env)
    env.runto("xyz")
    arrive(env, "1")
    assert env.mud == []
    arrive(env, RECALL)
    assert env.mud == ["runto xyz"]


def test_already_in_recall_sends_at_once(env: Env) -> None:
    """In the recall room the runto goes to the mud at once, with nothing pending."""
    with_recall_path(env)
    env.fake.current = RECALL
    result = env.runto("xyz")
    assert result.success
    assert "sent 'runto xyz'" in result.message[0]
    assert env.mud == ["runto xyz"]
    assert env.fake.gotos == []
    arrive(env, RECALL)
    assert env.mud == ["runto xyz"]


def test_no_path_to_recall_sends_nothing(env: Env) -> None:
    """No path to recall fails with nothing sent or started."""
    result = env.runto("xyz")
    assert not result.success
    assert "no path to Aylor recall" in result.message[0]
    assert env.mud == []
    assert env.fake.gotos == []


def test_recall_start_failure_sends_nothing(env: Env) -> None:
    """A path exists but the start fails: fail, and the arrival sends nothing."""
    with_recall_path(env)
    env.fake.goto_result = False
    result = env.runto("xyz")
    assert not result.success
    assert "no path to Aylor recall" in result.message[0]
    arrive(env, RECALL)
    assert env.mud == []


def test_recall_without_a_current_room(env: Env) -> None:
    """With no current room nothing is sent or started."""
    with_recall_path(env)
    env.fake.current = None
    result = env.runto("xyz")
    assert not result.success
    assert env.mud == []
    assert env.fake.gotos == []


def test_speedwalk_run_api_missing_uses_recall(env: Env) -> None:
    """Without speedwalk.run the recall trip is used and the API is not called."""
    with_recall_path(env)
    assert env.runto("xyz").success
    assert env.fake.speedwalk_runs == []
    assert env.fake.gotos == [(RECALL, True, True)]


def test_recall_trip_dropped_on_walk_failed(env: Env) -> None:
    """A walk failure forgets the pending runto."""
    with_recall_path(env)
    env.runto("xyz")
    env.event(env.plugin._eventcb_walk_failed)
    arrive(env, RECALL)
    assert env.mud == []


def test_recall_trip_dropped_on_disconnect(env: Env) -> None:
    """A disconnect forgets the pending runto."""
    with_recall_path(env)
    env.runto("xyz")
    env.event(env.plugin._eventcb_disconnect)
    arrive(env, RECALL)
    assert env.mud == []


def test_recall_trip_dropped_by_a_new_trip(env: Env) -> None:
    """A new trip to a mapped area drops the pending runto."""
    with_recall_path(env)
    env.runto("xyz")
    env.goto("aylor")
    arrive(env, RECALL)
    assert env.mud == []


def test_second_mud_trip_sends_only_the_new_one(env: Env) -> None:
    """A second unmapped trip replaces the first."""
    with_recall_path(env)
    env.runto("xyz")
    env.runto("abc")
    arrive(env, RECALL)
    assert env.mud == ["runto abc"]


# issue #109: behavior of the plugin's helpers, seen from outside


def test_entrance_costs_ask_the_path_with_portals_and_recalls(env: Env) -> None:
    """Every cost of an entrance is a path from the current room with portals and recalls on."""
    env.fake.rooms["11"] = "aylor"
    env.fake.exits = {"150": [{"touid": "11"}, {"touid": "10"}]}
    env.fake.costs = {("5", "11"): 7.0}
    env.walk("aylor", noportal=True)
    assert ("5", "11", True, True) in env.fake.path_calls
    assert all(call[2:] == (True, True) for call in env.fake.path_calls)


@pytest.mark.parametrize("path", [{"steps": []}, {"cost": "far"}, {"cost": None}])
def test_a_path_without_a_numeric_cost_has_no_cost(env: Env, path: dict[str, Any]) -> None:
    """A path with no cost, or one that is not a number, gives no cost."""
    from bastaard.runto.plugin._runto import _ApiMap

    env.fake.paths["10"] = path
    assert _ApiMap(env.plugin).path_cost("5", "10") is None


def test_a_path_cost_is_a_float(env: Env) -> None:
    """An integer cost reads as a float; no path reads as None."""
    from bastaard.runto.plugin._runto import _ApiMap

    env.fake.paths["10"] = {"cost": 3}
    cost = _ApiMap(env.plugin).path_cost("5", "10")
    assert cost == 3.0
    assert isinstance(cost, float)
    assert _ApiMap(env.plugin).path_cost("5", "11") is None


def test_a_room_with_no_area_is_not_an_entrance_and_does_not_stop_the_index(env: Env) -> None:
    """A no-area room listed first has no entrances of its own; later rooms are still indexed."""
    from bastaard.runto.plugin._runto import _ApiMap

    env.fake.rooms = {"7": "", **env.fake.rooms}
    env.fake.exits = {"7": [{"touid": "1"}], "300": [{"touid": "10"}]}
    assert _ApiMap(env.plugin).entrances("aylor") == ["10"]


def test_speedwalk_fallback_asks_the_path_from_the_current_room(env: Env) -> None:
    """The check for a mapped path starts at the current room with portals and recalls on."""
    env.fake.speedwalk_present = True
    env.goto("aylor")
    assert env.fake.path_calls == [("5", "1", True, True)]


def test_mud_fallback_asks_the_path_to_recall_from_the_current_room(env: Env) -> None:
    """The path to the recall room starts at the current room with portals and recalls on."""
    with_recall_path(env)
    env.runto("xyz")
    assert env.fake.path_calls == [("5", RECALL, True, True)]


def test_hole_check_asks_the_path_from_the_current_room(env: Env) -> None:
    """The hole check asks for the path with portals and recalls on."""
    env.fake.paths["30"] = {"steps": []}
    env.plugin._through_the_hole("5", "30")
    assert env.fake.path_calls == [("5", "30", True, True)]


def test_other_steps_are_not_the_hole(env: Env) -> None:
    """The hole is the hole command from the hole room: neither half alone counts."""
    env.fake.paths["30"] = {
        "steps": [
            {"fromuid": HOLE, "touid": "31", "dir": "n"},
            {"fromuid": "5", "touid": "30", "dir": "enter hole"},
        ]
    }
    assert env.plugin._through_the_hole("5", "30") is False
    env.fake.paths["30"] = hole_path("30")
    assert env.plugin._through_the_hole("5", "30") is True


@pytest.mark.parametrize("path", [{}, {"cost": 1}])
def test_a_path_without_steps_is_not_the_hole(env: Env, path: dict[str, Any]) -> None:
    """A path with no steps does not use the hole."""
    env.fake.paths["30"] = path
    assert env.plugin._through_the_hole("5", "30") is False


def test_entering_the_hole_at_once_reports_and_waits_for_vidblain(env: Env) -> None:
    """In the hole room: the stage is the Vidblain one and the result says where it goes."""
    from bastaard.runto.plugin._runto import STAGE_VIDBLAIN, _Trip

    result = env.plugin._enter_hole(_Trip("30", True), HOLE)
    assert result.success is True
    assert result.message == ["runto: entering the hole on the way to 30"]
    assert env.plugin._pending == _Trip("30", True, stage=STAGE_VIDBLAIN)


def test_going_to_the_hole_reports_and_waits_for_the_hole_room(env: Env) -> None:
    """Elsewhere: the leg to the hole room is the hole stage, whatever stage the trip had."""
    from bastaard.runto.plugin._runto import STAGE_HOLE, STAGE_VIDBLAIN, _Trip

    result = env.plugin._enter_hole(_Trip("30", False, stage=STAGE_VIDBLAIN), "5")
    assert result.success is True
    assert result.message == ["runto: going to the hole, then to 30"]
    assert env.plugin._pending == _Trip("30", False, stage=STAGE_HOLE)
    arrive(env, HOLE)
    assert env.mud == ["enter hole"]


def test_the_hole_leg_that_cannot_start_says_the_room_is_unknown(env: Env) -> None:
    """When the leg to the hole room cannot start, the failure message is the unknown-room one."""
    from bastaard.runto.plugin._runto import _Trip

    env.fake.goto_result = False
    result = env.plugin._enter_hole(_Trip("30", True), "5")
    assert not result.success
    assert result.message == ["runto: the current room is not known"]


@pytest.mark.parametrize(
    ("setting", "text"),
    [("rules", '{"aylor": "nope"}'), ("startrooms", "[]")],
)
def test_invalid_settings_fail_with_the_message(env: Env, setting: str, text: str) -> None:
    """A rules or start rooms setting that does not parse fails the trip and says why."""
    env.fake.settings[setting] = text
    result = env.plugin._go("aylor", False, True)
    assert result.success is False
    assert len(result.message) == 1
    assert result.message[0].startswith("runto: the settings are not valid: ")
    assert len(result.message[0]) > len("runto: the settings are not valid: ")
    assert env.fake.gotos == []


def test_tier_comes_from_gmcp(env: Env) -> None:
    """A portal that needs tier 2 is used at tier 2 and skipped without a tier."""
    env.fake.exits["*"] = [{"touid": "10", "cost": 1, "requirement": {"level": 1, "tier": 2}}]
    env.fake.gmcp = {"char.status.level": 100, "char.base.tier": 2}
    env.walk("aylor")
    assert env.fake.walks[-1][0] == "10"
    env.fake.gmcp = {"char.status.level": 100}
    env.walk("aylor")
    assert env.fake.walks[-1][0] == "1"


def test_the_plan_is_logged_at_debug(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    """The DEBUG line reads runto '<arg>': <plan>."""
    import logging

    from bastaard.runto.plugin import _runto

    records: list[tuple[int, str]] = []

    def fake_log_to(sources: object, level: int, msg: object, *args: object) -> None:
        records.append((level, str(msg) % args))

    monkeypatch.setattr(_runto, "log_to", fake_log_to)
    env.walk("aylor")
    assert [level for level, _ in records] == [logging.DEBUG]
    message = records[0][1]
    assert message.startswith("runto 'aylor': Plan(")
    assert "action='walk'" in message
    assert "target='1'" in message


def test_the_debug_log_asks_for_the_plugin_logger(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real log_to is asked for the plugin's logger, not one-character names."""
    from bastproxy.libs import logger as bplogger

    asked: list[str] = []
    real = bplogger.get_logger

    def recording(name: str) -> logging.Logger:
        asked.append(name)
        return real(name)

    monkeypatch.setattr(bplogger, "get_logger", recording)
    env.walk("aylor")
    assert asked == [PLUGIN_ID]


def test_settings_are_read_for_this_plugin(env: Env) -> None:
    """setting.get is asked for the plugin's own id."""
    env.walk("aylor")
    assert env.fake.setting_gets
    assert {pid for pid, _ in env.fake.setting_gets} == {PLUGIN_ID}
    assert {name for _, name in env.fake.setting_gets} == {"rules", "startrooms"}


def test_lines_to_the_mud_are_owned_by_the_plugin(env: Env) -> None:
    """A line sent to the mud carries the plugin's send owner id."""
    env.fake.current = HOLE
    env.runto("sendhian")
    assert [data.owner_id for data in env.mud_data] == [f"{PLUGIN_ID}:send"]


def test_client_notices_are_owned_by_the_plugin_and_have_no_preamble(env: Env) -> None:
    """A notice carries the plugin's notice owner id and its line has no preamble."""
    env.walk("sendhian")
    arrive(env, HOLE)
    env.fake.walk_result = False
    arrive(env, "30", HOLE)
    assert env.client == ["runto: could not start the walk to 40"]
    assert [data.owner_id for data in env.client_data] == [f"{PLUGIN_ID}:notice"]
    assert [line.preamble for data in env.client_data for line in data] == [False]


def test_no_command_arguments_is_an_empty_dict(env: Env) -> None:
    """When the arguments API returns None, the plugin reads no arguments."""
    env.fake.args = None
    assert env.plugin._args() == {}
