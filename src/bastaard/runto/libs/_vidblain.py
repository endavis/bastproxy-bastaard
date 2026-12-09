"""Pure helpers for Vidblain: which trips enter it, and the hole exit learned from movement."""

from collections.abc import Iterable
from typing import Any

HOLE_ROOM = "11910"
HOLE_COMMAND = "enter hole"
HOLE_AREA = "vidblain"
# The MUD's own command into Vidblain; the hole's landing room varies.
VIDBLAIN_COMMAND = "runto vidblain"
# The areas Lua's vidblaina setting listed; reaching them from outside enters Vidblain first.
VIDBLAIN_AREAS: frozenset[str] = frozenset(
    {"vidblain", "sendhian", "omentor", "imperial", "darklight"}
)
UNKNOWN_UID = "-1"


def hole_touid(exits: Iterable[dict[str, Any]]) -> str | None:
    """Return the touid of the hole exit, or None when it is missing or not explored."""
    for exit_ in exits:
        if exit_.get("dir") == HOLE_COMMAND:
            touid = str(exit_.get("touid", UNKNOWN_UID))
            if touid != UNKNOWN_UID:
                return touid
    return None


def needs_hole(target_area: str | None, current_area: str | None, hole_known: bool) -> bool:
    """Return True when the trip must enter Vidblain first, then go on from the landing room.

    A known hole needs no entering trip, so a caller that always wants the split passes
    hole_known=False (the plugin does: the hole's landing room varies).
    """
    if hole_known or target_area is None:
        return False
    if target_area.lower() not in VIDBLAIN_AREAS:
        return False
    return current_area is None or current_area.lower() not in VIDBLAIN_AREAS


def should_record(
    previous: str | None,
    uid: str,
    arrived_area: str | None,
    hole_known: bool,
    landing_uids: set[str],
) -> bool:
    """Return True when an arrival shows where the hole leads."""
    if hole_known or previous != HOLE_ROOM:
        return False
    if (arrived_area or "").lower() != HOLE_AREA:
        return False
    return uid not in landing_uids
