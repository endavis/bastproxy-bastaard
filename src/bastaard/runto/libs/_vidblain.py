"""Pure helpers for Vidblain: which trips enter it through the hole."""

HOLE_ROOM = "11910"
HOLE_COMMAND = "enter hole"
# The areas Lua's vidblaina setting listed; reaching them from outside enters Vidblain first.
VIDBLAIN_AREAS: frozenset[str] = frozenset(
    {"vidblain", "sendhian", "omentor", "imperial", "darklight"}
)


def needs_hole(target_area: str | None, current_area: str | None) -> bool:
    """Return True when the trip enters Vidblain first, then goes on from the landing room.

    That is a target in one of Vidblain's areas while the character is outside them.
    """
    if target_area is None or target_area.lower() not in VIDBLAIN_AREAS:
        return False
    return current_area is None or current_area.lower() not in VIDBLAIN_AREAS
