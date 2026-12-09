"""Walk to an Aardwolf area or room by its keyword, using the owner's rules."""

# these are required
PLUGIN_NAME = "Bastaard Runto"
PLUGIN_PURPOSE = "walk to an area or room, choosing portals, notes and start rooms by rule"
PLUGIN_AUTHOR = "Bast"
PLUGIN_VERSION = 1

PLUGIN_REQUIRED = False
PLUGIN_DEPENDENCIES = [
    "plugins.core.events",
    "plugins.core.commands",
    "plugins.core.settings",
    "plugins.client.mapper",
    "plugins.aardwolf.mapper",
]
