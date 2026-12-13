---
name: porting-parity
description: Use when porting an original plugin to this project or changing a ported plugin — before writing the port, before claiming it matches the original, and before opening the PR.
---

Skill: port-plugin

Self-check before porting or changing a ported plugin:
The point of a miniwindow is to use the plugin's functionality from the window. A ported window
must let the user do from the window everything the original window let them do: view, change
settings, add, remove, rename, pick and toggle. If a ported window only displays data while its
actions move to typed commands, it is not a port of the window. A window action the port lacks in
its window is a gap; if core or the web client lacks the feature, propose adding it first (name
the issues to file), not "make it a command". `#bp` commands go alongside, never instead.

1. Is this a port of an original plugin? If not, this rule does not apply.
2. Did I read the original plugin file and its helpers, not a summary? Dynamic SQL,
   string building and Lua truthiness hide in summaries (#14).
3. Does the parity table list every entry point (menu item, submenu, dialog,
   alias, click, shortcut) with line refs and where the port does it?
4. Is every difference classed (platform gap, mechanism swap, behaviour choice)
   and approved? A swap is the same action from the same place; window to typed
   command, or dropped, is a gap. One owner question per gap (#16).
5. Does each original branch have its own MUD-shaped test (#17)?
6. Did an independent review (original and port only) run, get checked against the
   inventory, and list differences in the PR body, gaps apart, each approved or fixed?

Observed failures: endavis/bastproxy-bastaard#16, endavis/bastproxy-bastaard#17, endavis/bastproxy-bastaard#14,
endavis/bastproxy-aardwolf#413, endavis/bastproxy-aardwolf#384, endavis/bastproxy-aardwolf#408,
endavis/bastproxy-aardwolf#412, endavis/bastproxy-aardwolf#414, endavis/bastproxy-aardwolf#409
