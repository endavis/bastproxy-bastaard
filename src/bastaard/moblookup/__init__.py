"""Find the mobs you killed and go to campaign, global quest and quest mobs."""

# these are required
PLUGIN_NAME = "Bastaard Moblookup"
PLUGIN_PURPOSE = "find killed mobs and go to the campaign, global quest and quest mobs"
PLUGIN_AUTHOR = "Bast"
PLUGIN_VERSION = 1

PLUGIN_REQUIRED = False
PLUGIN_DEPENDENCIES = [
    "plugins.core.commands",
    "plugins.client.mapper",
    "plugins.bastaard.runto",
]
