"""Bastaard moblookup plugin: find killed mobs and go to campaign, gq and quest mobs.

Every move starts from a command the owner types, and goes through runto's ``go`` API.
"""

from collections.abc import Callable
from typing import Any

from bastproxy.plugins._baseplugin import BasePlugin
from bastproxy.plugins.core.commands import AddArgument, AddCommand, AddParser, CommandResult

from ..libs import (
    area_keyword,
    choose_room,
    exact_rooms,
    group_kills,
    kill_room,
    pick,
    same_name,
    split_location,
)

MAPPER = "plugins.client.mapper"
API_RUNTO_GO = "plugins.bastaard.runto:go"
API_CP_MOBS = "plugins.aardwolf.cp:mobs.left.get"
API_GQ_MOBS = "plugins.aardwolf.gq:mobs.left.get"
API_KILLS = "plugins.aardwolf.statdb:mobkills.rooms.get"
API_QUEST = "plugins.aardwolf.quest:target.get"
API_STRIP = "plugins.core.colors:colorcode.strip"
API_EXISTS = "libs.api:api.exists"

PREFIX = "moblookup:"
STATES_DONE = ("killed", "completed")


class MoblookupPlugin(BasePlugin):
    """Find the mobs you killed, and go to a mob by name, area and room."""

    # helpers

    def _args(self) -> dict[str, Any]:
        """Return the arguments of the running command."""
        args = self.api("plugins.core.commands:command.current.args.get")()
        return dict(args) if args else {}

    def _map(self, name: str) -> Callable[..., Any]:
        """Return an API of the core mapper."""
        result: Callable[..., Any] = self.api(f"{MAPPER}:{name}")
        return result

    def _exists(self, name: str) -> bool:
        """Return True when an API exists."""
        return bool(self.api(API_EXISTS)(name))

    def _missing(self, name: str, what: str) -> CommandResult | None:
        """Return a failure naming what is missing when the API does not exist."""
        if self._exists(name):
            return None
        return CommandResult(False, [f"{PREFIX} {what} is not available (needs {name})"])

    def _plain(self, text: object) -> str:
        """Return text with its colour codes taken off."""
        return str(self.api(API_STRIP)(str(text or ""))).strip()

    def _room_text(self, uid: str) -> str:
        """Return ``room <uid> (<name>, <area>)``, or say the room is not in the map."""
        room = self._map("room.get")(uid)
        if not room:
            return f"room {uid} (not in the map)"
        area_uid = str(room.get("area") or "")
        area_name = next(
            (str(a.get("name")) for a in self._map("area.list")() if str(a.get("uid")) == area_uid),
            area_uid,
        )
        return f"room {uid} ({room.get('name')}, {area_name})"

    def _go(self, target: str) -> tuple[bool, list[str]]:
        """Go through runto, which owns the area rules and the Vidblain hole."""
        success, lines = self.api(API_RUNTO_GO)(target)
        return bool(success), [str(line) for line in lines]

    def _current_area(self) -> str:
        """Return the area keyword of the current room, or an empty string."""
        uid = self._map("room.current.get")()
        room = self._map("room.get")(str(uid)) if uid is not None else None
        return str(room.get("area") or "") if room else ""

    def _kill_rooms(self, mob: str) -> list[str]:
        """Return the rooms the mob was killed in, most kills first."""
        if not mob or not self._exists(API_KILLS):
            return []
        rows = self.api(API_KILLS)(mob, exact=True)
        return [str(row.get("room_id")) for row in rows]

    # the room choice

    def _goto_mob(self, mob: str, area_text: str, room_name: str) -> CommandResult:
        """Choose a room for a mob and go there, or its area; report when nothing is found.

        With a room name the candidates are the map rooms with that name. With only an area they
        are all the map rooms of the area, and only the kill step applies: the most-killed room
        among them, else the area itself.
        """
        area_text = area_text.strip()
        room_name = room_name.strip()
        if not area_text and not room_name:
            return CommandResult(False, [f"{PREFIX} nothing to go to: give an area or a room name"])
        keyword = area_keyword(area_text, self._map("area.list")()) if area_text else None
        candidates: list[str] = []
        if room_name:
            found = (
                self._map("room.list")(name=room_name, area=keyword)
                if keyword
                else self._map("room.list")(name=room_name)
            )
            candidates = exact_rooms(found, room_name)
            kills = self._kill_rooms(mob) if len(candidates) > 1 else []
            choice = choose_room(candidates, kills)
        else:
            if keyword:
                candidates = [str(room["uid"]) for room in self._map("room.list")(area=keyword)]
            kills = self._kill_rooms(mob) if candidates else []
            choice = kill_room(candidates, kills)
        if choice.room is not None:
            success, lines = self._go(choice.room)
            return CommandResult(
                success, [f"{PREFIX} going to {self._room_text(choice.room)}", *lines]
            )
        if keyword:
            if same_name(self._current_area(), keyword):
                return CommandResult(True, [f"{PREFIX} you are already in the area {keyword}"])
            success, lines = self._go(keyword)
            return CommandResult(success, [f"{PREFIX} going to the area {keyword}", *lines])
        if area_text:
            success, lines = self._go(area_text)
            return CommandResult(success, [f"{PREFIX} going to '{area_text}'", *lines])
        return CommandResult(
            False, [f"{PREFIX} nothing to go to: no room named '{room_name}' is in the map"]
        )

    def _go_mob_list(self, kind: str, api_name: str, number: str) -> CommandResult:
        """Go to mob ``number`` (the last by default) of the campaign or global quest."""
        failure = self._missing(api_name, kind)
        if failure:
            return failure
        try:
            wanted = int(number) if number.strip() else None
        except ValueError:
            return CommandResult(False, [f"{PREFIX} '{number}' is not a number"])
        mobs: list[dict[str, Any]] = list(self.api(api_name)())
        if not mobs:
            return CommandResult(True, [f"{PREFIX} you are not on a {kind}: no mobs left"])
        try:
            index, mob = pick(mobs, wanted)
        except ValueError as exc:
            return CommandResult(False, [f"{PREFIX} {exc}"])
        name = self._plain(mob.get("nocolorname") or mob.get("name"))
        location = self._plain(mob.get("location"))
        dead = " (dead)" if mob.get("mobdead") else ""
        area, room = split_location(location, self._map("area.list")())
        result = self._goto_mob(name, area, room)
        header = f"{PREFIX} {kind} mob {index} of {len(mobs)}: {name}{dead} - {location}"
        return CommandResult(result.success, [header, *list(result.message)])

    # commands

    @AddCommand()
    @AddParser(description="list the mobs you killed whose name contains the text")
    @AddArgument("name", help="part of a mob name", nargs="+")
    def _command_find(self) -> CommandResult:
        """List killed mobs by part of the name."""
        return self._find(exact=False)

    @AddCommand()
    @AddParser(description="list the mobs you killed with exactly this name")
    @AddArgument("name", help="the whole mob name", nargs="+")
    def _command_efind(self) -> CommandResult:
        """List killed mobs by exact name."""
        return self._find(exact=True)

    def _find(self, exact: bool) -> CommandResult:
        """List the kills of the mobs matching the name, with the rooms."""
        failure = self._missing(API_KILLS, "the kill list")
        if failure:
            return failure
        name = " ".join(self._args().get("name") or []).strip()
        if not name:
            return CommandResult(False, [f"{PREFIX} give a mob name"])
        mobs = group_kills(self.api(API_KILLS)(name, exact=exact))
        if not mobs:
            return CommandResult(True, [f"{PREFIX} no killed mob matches '{name}'"])
        lines: list[str] = []
        for mob in mobs:
            lines.append(f"{mob.name}: {mob.total} kills")
            for room_id, kills in mob.rooms:
                lines.append(f"    {kills:>5}  {self._room_text(room_id)}")
        return CommandResult(True, lines)

    @AddCommand()
    @AddParser(description="go to a mob by its name, area and room name")
    @AddArgument("mob", help="the mob name; its kill rooms help to choose a room")
    @AddArgument("area", help="an area keyword or name", nargs="?", default="")
    @AddArgument("room", help="the name of the room", nargs="?", default="")
    def _command_goto(self) -> CommandResult:
        """Go to a mob from its name, area and room name."""
        args = self._args()
        return self._goto_mob(
            str(args.get("mob") or ""), str(args.get("area") or ""), str(args.get("room") or "")
        )

    @AddCommand()
    @AddParser(description="go to campaign mob n, the last one by default")
    @AddArgument("number", help="the number of the mob", nargs="?", default="")
    def _command_cp(self) -> CommandResult:
        """Go to a campaign mob."""
        return self._go_mob_list("campaign", API_CP_MOBS, str(self._args().get("number") or ""))

    @AddCommand()
    @AddParser(description="go to global quest mob n, the last one by default")
    @AddArgument("number", help="the number of the mob", nargs="?", default="")
    def _command_gq(self) -> CommandResult:
        """Go to a global quest mob."""
        return self._go_mob_list("global quest", API_GQ_MOBS, str(self._args().get("number") or ""))

    @AddCommand()
    @AddParser(description="go to the current quest target")
    def _command_qu(self) -> CommandResult:
        """Go to the quest target."""
        failure = self._missing(API_QUEST, "the quest target")
        if failure:
            return failure
        target: dict[str, Any] = dict(self.api(API_QUEST)())
        if not target:
            return CommandResult(True, [f"{PREFIX} no quest"])
        state = str(target.get("state") or "")
        mob = str(target.get("mob") or "")
        if state in STATES_DONE:
            return CommandResult(True, [f"{PREFIX} the quest is {state}: {mob or 'no target'}"])
        if not mob:
            return CommandResult(False, [f"{PREFIX} the quest has no target mob yet"])
        result = self._goto_mob(mob, str(target.get("area") or ""), str(target.get("room") or ""))
        where = f"{target.get('room') or ''}, {target.get('area') or ''}"
        header = f"{PREFIX} quest target {mob} - {where}"
        return CommandResult(result.success, [header, *list(result.message)])
