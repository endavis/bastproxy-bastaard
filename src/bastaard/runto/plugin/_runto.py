"""Bastaard runto plugin: walk to an area or a room by the owner's rules."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from bastproxy.libs.api import AddAPI
from bastproxy.libs.logger import log_to
from bastproxy.libs.records import (
    NetworkData,
    NetworkDataLine,
    SendDataDirectlyToClient,
    SendDataDirectlyToMud,
)
from bastproxy.plugins._baseplugin import BasePlugin, RegisterPluginHook
from bastproxy.plugins.core.commands import AddArgument, AddCommand, AddParser, CommandResult
from bastproxy.plugins.core.events import RegisterToEvent

from ..libs import (
    ANYWHERE,
    DEFAULT_LEVEL,
    DEFAULT_RULES,
    DEFAULT_STARTROOMS,
    DEFAULT_TIER,
    HOLE_COMMAND,
    HOLE_ROOM,
    SETTING_RULES,
    SETTING_STARTROOMS,
    VIDBLAIN_AREAS,
    MapView,
    Plan,
    RuleError,
    canonical,
    int_or,
    needs_hole,
    parse_rules,
    parse_startrooms,
    resolve,
    rules_problem,
    rules_text,
    startrooms_problem,
    startrooms_text,
    strip_nop,
)

MAPPER = "plugins.client.mapper"
API_EQ_CARRIED = "plugins.aardwolf.eq:portal.list.carried"
API_SPEEDWALK_GOTO = "plugins.aardwolf.mapper:speedwalk.goto"
API_SPEEDWALK_RUN = "plugins.aardwolf.mapper:speedwalk.run"
RECALL_ROOM = "32418"
GMCP_LEVEL = "char.status.level"
GMCP_TIER = "char.base.tier"
EVENT_ROOM_ARRIVED = "ev_plugins.client.mapper_room_arrived"
EVENT_WALK_FAILED = "ev_plugins.client.mapper_walk_failed"
EVENT_DISCONNECT = "ev_libs.net.mud_muddisconnect"


@dataclass(frozen=True)
class _Trip:
    """A pending trip: where to, how, its stage, and the mud command a recall trip sends.

    The stage is ``STAGE_HOLE`` while the character goes to the hole room and ``STAGE_VIDBLAIN``
    once ``enter hole`` is sent, until the character lands in a Vidblain area. ``STAGE_RECALL``
    is a trip to the Aylor recall room, where ``mud`` is sent on arrival.
    """

    target: str
    whole: bool
    stage: str = "hole"
    mud: str = ""


STAGE_HOLE = "hole"
STAGE_VIDBLAIN = "vidblain"
STAGE_RECALL = "recall"


class _ApiMap(MapView):
    """The map and the character, read through the plugin's API."""

    def __init__(self, plugin: "RuntoPlugin") -> None:
        self._plugin = plugin
        self._entrances: dict[str, set[str]] | None = None
        self._carried_list: list[dict[str, Any]] | None = None

    def _map(self, name: str) -> Callable[..., Any]:
        result: Callable[..., Any] = self._plugin.api(f"{MAPPER}:{name}")
        return result

    def areas(self) -> list[dict[str, Any]]:
        """Return the areas of the map."""
        result: list[dict[str, Any]] = self._map("area.list")()
        return result

    def room(self, uid: str) -> dict[str, Any] | None:
        """Return a room, or None."""
        result: dict[str, Any] | None = self._map("room.get")(uid)
        return result

    def rooms_in(self, area: str) -> list[str]:
        """Return the uids of the rooms of an area."""
        rooms: list[dict[str, Any]] = self._map("room.list")(area=area)
        return [str(room["uid"]) for room in rooms]

    def note_rooms(self, text: str) -> list[str]:
        """Return the uids of every mapped room whose note equals the text exactly."""
        rooms: list[dict[str, Any]] = self._map("room.list")()
        get = self._map("room.note.get")
        return [str(room["uid"]) for room in rooms if get(str(room["uid"])) == text]

    def portals(self) -> list[dict[str, Any]]:
        """Return the exits that leave from ``*``."""
        result: list[dict[str, Any]] = self._map("exit.list")(ANYWHERE[0])
        return result

    def _entrance_index(self) -> dict[str, set[str]]:
        """Return, for each room, the areas of the rooms with an exit into it; built once."""
        if self._entrances is None:
            rooms: list[dict[str, Any]] = self._map("room.list")()
            areas = {str(room["uid"]): str(room.get("area") or "").lower() for room in rooms}
            index: dict[str, set[str]] = {}
            for uid, area in areas.items():
                if not area:
                    continue
                for exit_ in self._map("exit.list")(uid):
                    touid = str(exit_.get("touid", ""))
                    if touid in areas and areas[touid] and areas[touid] != area:
                        index.setdefault(touid, set()).add(area)
            self._entrances = index
        return self._entrances

    def entrances(self, area: str) -> list[str]:
        """Return the rooms of the area that have an exit from a room of another area."""
        index = self._entrance_index()
        return [uid for uid in self.rooms_in(area) if index.get(uid)]

    def path_cost(self, start: str, target: str) -> float | None:
        """Return the cost of the mapper path from start to target, or None."""
        path: dict[str, Any] | None = self._map("path.get")(
            start=start, target=target, portals=True, recalls=True
        )
        if not path:
            return None
        cost = path.get("cost")
        return float(cost) if isinstance(cost, (int, float)) else None

    def _carried(self) -> list[dict[str, Any]]:
        """Return the portals eq says the character carries, read once per trip."""
        if self._carried_list is None:
            carried: object = []
            if self._plugin.api("libs.api:api.exists")(API_EQ_CARRIED):
                carried = self._plugin.api(API_EQ_CARRIED)()
            self._carried_list = (
                [item for item in carried if isinstance(item, dict)]
                if isinstance(carried, list)
                else []
            )
        return self._carried_list

    def owns_item(self, name: str) -> bool:
        """Return True when the character carries a portal with exactly this name."""
        return any(item.get("name") == name for item in self._carried())

    def owns_serial(self, serial: object) -> bool:
        """Return True when the character carries a portal with this serial."""
        return any(item.get("serial") == serial for item in self._carried())


class RuntoPlugin(BasePlugin):
    """Go or walk to an area or a room; the rules and start rooms are settings."""

    @RegisterPluginHook("__init__")
    def _phook_init_plugin(self) -> None:
        """Start with no trip into Vidblain pending."""
        self._pending: _Trip | None = None

    @RegisterPluginHook("after_load")
    def _phook_initialize(self) -> None:
        """Add the rules and start rooms settings."""
        add = self.api("plugins.core.settings:setting.add")
        add(
            self.plugin_id,
            SETTING_RULES,
            canonical(DEFAULT_RULES),
            rules_text,
            "area keyword to clauses of from, to, item and go; the first match wins",
            nocolor=True,
            validator=rules_problem,
        )
        add(
            self.plugin_id,
            SETTING_STARTROOMS,
            canonical(DEFAULT_STARTROOMS),
            startrooms_text,
            "area keyword to the room runto uses when it has no better one",
            nocolor=True,
            validator=startrooms_problem,
        )

    # helpers

    def _args(self) -> dict[str, Any]:
        """Return the arguments of the running command."""
        args = self.api("plugins.core.commands:command.current.args.get")()
        return dict(args) if args else {}

    def _map(self, name: str) -> Callable[..., Any]:
        """Return an API of the core mapper."""
        result: Callable[..., Any] = self.api(f"{MAPPER}:{name}")
        return result

    def _setting(self, name: str) -> object:
        """Return the value of a setting."""
        value: object = self.api("plugins.core.settings:setting.get")(self.plugin_id, name)
        return value

    def _record(self) -> dict[str, Any]:
        """Return the record of the current event."""
        return dict(self.api("plugins.core.events:event.current.record.get")() or {})

    def _gmcp(self, path: str) -> object:
        """Return a GMCP value."""
        return self.api("libs.net.protocols:gmcp.value.get")(path)

    def _send_to_mud(self, line: str) -> None:
        """Send a line straight to the mud."""
        SendDataDirectlyToMud(NetworkData([line], owner_id=f"{self.plugin_id}:send"))()

    def _client(self, line: str) -> None:
        """Send a line to the clients."""
        data = NetworkData(
            [NetworkDataLine(line, preamble=False)], owner_id=f"{self.plugin_id}:notice"
        )
        SendDataDirectlyToClient(data)()

    def _area_of(self, uid: str | None) -> str | None:
        """Return the area keyword of a room, or None."""
        if uid is None:
            return None
        room = self._map("room.get")(uid)
        return str(room["area"]).lower() if room and room.get("area") else None

    def _through_the_hole(self, current: str, target: str) -> bool:
        """Return True when the shortest path to target uses the hole, or there is no path."""
        path = self._map("path.get")(start=current, target=target, portals=True, recalls=True)
        if path is None:
            return True
        return any(
            str(step.get("fromuid")) == HOLE_ROOM and step.get("dir") == HOLE_COMMAND
            for step in path.get("steps", [])
        )

    def _enter_hole(self, trip: _Trip, current: str) -> CommandResult:
        """Start a trip through the hole: enter at once in the hole room, else go there first."""
        if current == HOLE_ROOM:
            self._pending = replace(trip, stage=STAGE_VIDBLAIN)
            self._send_to_mud(HOLE_COMMAND)
            return CommandResult(True, [f"runto: entering the hole on the way to {trip.target}"])
        # the leg to the hole is always a whole-path goto: the mapper picks the fastest way, and
        # the arrival at the hole room is what sends the command
        self._pending = replace(trip, stage=STAGE_HOLE)
        if self._start(HOLE_ROOM, whole=True):
            return CommandResult(True, [f"runto: going to the hole, then to {trip.target}"])
        self._pending = None
        return CommandResult(False, ["runto: the current room is not known"])

    def _speedwalk_fallback(self, current: str | None, target: str) -> bool:
        """Walk the area's speedwalk route when the map has no path to target.

        Returns True when the aardwolf mapper's speedwalk.goto took the trip. It returns False,
        leaving the normal start to run, when there is no current room, the API is missing, the
        map has a path, or the API declines.
        """
        if current is None or not self.api("libs.api:api.exists")(API_SPEEDWALK_GOTO):
            return False
        path = self._map("path.get")(start=current, target=target, portals=True, recalls=True)
        if path is not None:
            return False
        return bool(self.api(API_SPEEDWALK_GOTO)(target))

    def _mud_fallback(
        self, plan: Plan, arg: str, current: str | None, whole: bool
    ) -> CommandResult:
        """Handle an argument the map has no room for.

        The mud's own ``runto`` only works from Aylor recall, so: walk the area's speedwalk route
        when the aardwolf mapper has one; else send the command at once when already in the recall
        room; else go to the recall room and send it on arrival; else send nothing.
        """
        self._pending = None
        if self.api("libs.api:api.exists")(API_SPEEDWALK_RUN) and bool(
            self.api(API_SPEEDWALK_RUN)(plan.area or arg.strip())
        ):
            return CommandResult(
                True,
                [f"runto: no mapped room for '{arg}'; walking the area's speedwalk route"],
            )
        if current == RECALL_ROOM:
            self._send_to_mud(plan.mud)
            return CommandResult(True, [f"runto: no mapped room for '{arg}'; sent '{plan.mud}'"])
        if current is not None and (
            self._map("path.get")(start=current, target=RECALL_ROOM, portals=True, recalls=True)
            is not None
        ):
            self._pending = _Trip(RECALL_ROOM, whole, stage=STAGE_RECALL, mud=plan.mud)
            if self._start(RECALL_ROOM, whole):
                return CommandResult(
                    True,
                    [
                        f"runto: no mapped room for '{arg}'; going to Aylor recall ({RECALL_ROOM}),"
                        f" then sending '{plan.mud}'"
                    ],
                )
            self._pending = None
        return CommandResult(False, [f"runto: no mapped room for '{arg}'; no path to Aylor recall"])

    # going

    def _start(self, target: str, whole: bool) -> bool:
        """Start the trip, sending the whole path (goto) or walking it (walk)."""
        name = "goto.start" if whole else "walk.start"
        return bool(self._map(name)(target, portals=True, recalls=True))

    def _go(self, arg: str, noportal: bool, whole: bool) -> CommandResult:
        """Choose and start the trip for a goto, walk or runto argument."""
        try:
            rules = parse_rules(self._setting(SETTING_RULES))
            startrooms = parse_startrooms(self._setting(SETTING_STARTROOMS))
        except RuleError as exc:
            return CommandResult(False, [f"runto: the settings are not valid: {exc}"])
        current = self._map("room.current.get")()
        plan = resolve(
            arg,
            noportal=noportal,
            view=_ApiMap(self),
            current=current,
            rules=rules,
            startrooms=startrooms,
            level=int_or(self._gmcp(GMCP_LEVEL), DEFAULT_LEVEL),
            tier=int_or(self._gmcp(GMCP_TIER), DEFAULT_TIER),
        )
        log_to([self.plugin_id], logging.DEBUG, "runto %r: %s", arg, plan)
        return self._act(plan, arg, current, whole)

    def _act(self, plan: Plan, arg: str, current: str | None, whole: bool) -> CommandResult:
        """Carry out a plan."""
        if plan.action == "mud":
            return self._mud_fallback(plan, arg, current, whole)
        if plan.action == "missing":
            return CommandResult(False, [f"runto: room {plan.target} is not in the map"])
        if plan.action == "here" or plan.target is None:
            return CommandResult(True, [f"runto: already in room {plan.target}"])
        target = plan.target
        # into Vidblain from outside, the mapper's shortest path decides: through the hole (or no
        # path at all) the trip goes to the hole room and enters it; where the hole lands varies,
        # so the rest is planned from the landing room (see the room-arrived handler). A path that
        # reaches the target by a portal is started as it is.
        if (
            current is not None
            and needs_hole(plan.area, self._area_of(current))
            and self._through_the_hole(current, target)
        ):
            return self._enter_hole(_Trip(target, whole), current)
        self._pending = None
        if self._speedwalk_fallback(current, target):
            return CommandResult(
                True,
                [f"runto: no mapped path to room {target}; walking the area's speedwalk route"],
            )
        if self._start(target, whole):
            verb = "going" if whole else "walking"
            return CommandResult(True, [f"runto: {verb} to room {target}"])
        return CommandResult(False, ["runto: the current room is not known"])

    # API

    @AddAPI(
        "go",
        description="go or walk to an area or room by runto's rules; returns success and lines",
    )
    def _api_go(
        self, target: str, whole: bool = True, noportal: bool = False
    ) -> tuple[bool, list[str]]:
        """Go to ``target`` (an area keyword or name, or a room number) as ``goto`` does.

        ``whole`` sends the whole path, otherwise the trip is walked step by step. This
        function returns whether it worked and the lines the command would show.
        """
        result = self._go(str(target), bool(noportal), bool(whole))
        message = result.message
        lines = [message] if isinstance(message, str) else list(message)
        return result.success, lines

    # commands

    def _run(self, whole: bool) -> CommandResult:
        """Run goto, walk or runto with the arguments of the running command."""
        args = self._args()
        words, nop = strip_nop(list(args.get("target") or []))
        return self._go(" ".join(words), bool(args.get("noportal")) or nop, whole)

    @AddCommand()
    @AddParser(description="send the whole path to an area or a room, or send runto to the mud")
    @AddArgument("target", help="an area keyword or name, or a room number", nargs="+")
    @AddArgument(
        "-n",
        "--noportal",
        help=(
            "do not pick a portal landing room for an area "
            "(or add the word nop before or after the target)"
        ),
        action="store_true",
    )
    def _command_goto(self) -> CommandResult:
        """Go to an area by the rules or a room by number, sending the whole path at once."""
        return self._run(whole=True)

    @AddCommand()
    @AddParser(description="walk to an area or a room step by step, or send runto to the mud")
    @AddArgument("target", help="an area keyword or name, or a room number", nargs="+")
    @AddArgument(
        "-n",
        "--noportal",
        help=(
            "do not pick a portal landing room for an area "
            "(or add the word nop before or after the target)"
        ),
        action="store_true",
    )
    def _command_walk(self) -> CommandResult:
        """Walk to an area by the rules or a room by number, one step at a time."""
        return self._run(whole=False)

    @AddCommand()
    @AddParser(description="the same as goto")
    @AddArgument("target", help="an area keyword or name, or a room number", nargs="+")
    @AddArgument(
        "-n",
        "--noportal",
        help=(
            "do not pick a portal landing room for an area "
            "(or add the word nop before or after the target)"
        ),
        action="store_true",
    )
    def _command_runto(self) -> CommandResult:
        """Do what goto does; kept under the old name."""
        return self._run(whole=True)

    @AddCommand()
    @AddParser(description="make the current room the start room of its area")
    def _command_setstart(self) -> CommandResult:
        """Store the current room as the start room of the area it is in."""
        uid = self._map("room.current.get")()
        if uid is None or not str(uid).isdigit() or int(uid) < 1:
            return CommandResult(False, ["setstart: the current room is not known"])
        area = self._area_of(uid)
        if area is None:
            return CommandResult(False, [f"setstart: room {uid} is not in the map"])
        try:
            rooms = parse_startrooms(self._setting(SETTING_STARTROOMS))
        except RuleError as exc:
            return CommandResult(False, [f"setstart: the setting is not valid: {exc}"])
        rooms[area] = int(uid)
        try:
            self.api("plugins.core.settings:setting.set")(
                self.plugin_id, SETTING_STARTROOMS, canonical(rooms)
            )
        except ValueError as exc:
            return CommandResult(False, [f"setstart: {exc}"])
        return CommandResult(True, [f"Zone: {area} now has start room of {uid}"])

    # entering Vidblain

    @RegisterToEvent(event_name=EVENT_ROOM_ARRIVED)
    def _eventcb_room_arrived(self) -> None:
        """Move a trip on: enter the hole, start it in Vidblain, or send the runto at recall."""
        record = self._record()
        uid = record.get("uid")
        if uid is None:
            return
        uid = str(uid)
        if self._pending is None:
            return
        if self._pending.stage == STAGE_RECALL:
            if uid == RECALL_ROOM:
                pending, self._pending = self._pending, None
                self._send_to_mud(pending.mud)
            return
        if self._pending.stage == STAGE_HOLE:
            if uid == HOLE_ROOM:
                self._pending = replace(self._pending, stage=STAGE_VIDBLAIN)
                self._send_to_mud(HOLE_COMMAND)
            return
        area = self._area_of(uid)
        if area is None or area not in VIDBLAIN_AREAS:
            return
        pending, self._pending = self._pending, None
        if not self._start(pending.target, pending.whole):
            verb = "trip" if pending.whole else "walk"
            self._client(f"runto: could not start the {verb} to {pending.target}")

    @RegisterToEvent(event_name=EVENT_WALK_FAILED)
    def _eventcb_walk_failed(self) -> None:
        """A walk failed: forget the pending trip."""
        self._pending = None

    @RegisterToEvent(event_name=EVENT_DISCONNECT)
    def _eventcb_disconnect(self) -> None:
        """The mud disconnected: forget the pending trip."""
        self._pending = None
