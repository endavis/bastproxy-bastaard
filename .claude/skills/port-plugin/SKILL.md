---
name: port-plugin
description: Use when porting an original plugin to this project, or when changing a plugin that was ported. Reads the original plugin file itself, builds a parity table of every original behaviour against the planned port, treats every difference as an ask-first decision for the owner, writes one test per original branch, and runs an independent parity review before the PR.
---

# Port Plugin

Port an original plugin so that it behaves like the original — never like a summary of it. Every
difference from the original is the owner's decision, made before the PR, not found at the owner's
live check.

The plugin to port, and the issue that tracks it, come from the user's request or the task that
needs it. If neither says which original plugin file to port, ask before doing anything else.

Ports have drifted from their originals repeatedly, and each time the owner found it live:

- #16: the `runto` parity audit found hole learning, the meaning of `-n` and dropped rules had
  drifted from the original.
- #17: the `moblookup` find output differed from the original.
- #14: the `moblookup` port sent a campaign location that is only an area to the area's start room
  instead of the most-killed room, because the port's summary missed the original's dynamically
  built SQL `WHERE`.

- `endavis/bastproxy-aardwolf#413` and `endavis/bastproxy-aardwolf#384`: window actions became typed
  commands and gaps were bundled into an accept-all (`endavis/bastproxy-aardwolf#408`,
  `endavis/bastproxy-aardwolf#412`, `endavis/bastproxy-aardwolf#414`,
  `endavis/bastproxy-aardwolf#409`).

(The first three are issues or PRs in `endavis/bastproxy-bastaard`.) The causes were the same: the spec
was a summary rather than the original, the tests were derived from the same summary, agents made
unflagged "improvements", and review checked process rather than parity with the original.

## What a ported window is for

The point of a miniwindow is to use the plugin's functionality from the window. A ported window must
let the user do from the window everything the original window let them do: view, change settings,
add, remove, rename, pick and toggle. If a ported window only displays data while its actions move
to typed commands, it is not a port of the window.

An original window action (menu, dialog, click or input box) that the port does not offer from its
window is a gap by default. When core or the web client lacks the feature, the plan proposes adding
that feature first and names the core or web-client issues to file; it does not default to "make it
a command". Typed `#bp` commands are added alongside the window controls, never instead.

## Instructions

### Step 1: Read the original

Read the original plugin file itself, start to finish — never only a summary of it, an issue
description, or an earlier port. Read the helpers it calls too, since behaviour hides there. Watch
for two things a summary loses:

- **Dynamically built SQL and strings.** A `WHERE` clause or a pattern assembled from several
  conditions has one behaviour per combination; read how it is built, not what it is for.
- **Lua truthiness.** In Lua only `nil` and `false` are false: `0`, `""` and an empty table are
  true. A port that tests `if x:` in Python changes behaviour.

### Step 2: Build the parity table

Make a table with one row per original behaviour or branch: the original's line references, what it
does, and the planned port behaviour. Put it in the issue or the plan comment, before writing code.
A branch you cannot find a row for has not been read yet.

| Original behaviour or branch | Original line(s) | Planned port behaviour | Where in the port | Class | Difference |
| :--- | :--- | :--- | :--- | :--- | :--- |

Include every trigger, alias, timer, option, error path and early return, not only the main path.
A row with no planned port behaviour is a difference: the port would drop it.

Inventory every user entry point of the original as rows too: each menu item, submenu, dialog or
input box, alias, hotspot or click, and keyboard shortcut, with its line references. Add a "Where
in the port" column saying where the user does the same thing, and a "Class" column (platform gap,
mechanism swap or behaviour choice, see Step 3). Mark any action the port's window cannot perform.

### Step 3: Ask about every difference

Any difference between the original and the port — a behaviour changed, missing or added — is an
ask-first decision for the owner. Do not decide it yourself, and do not fold in an "improvement"
because it looks better. Ask, and record each approved difference in the parity table with the
owner's decision. A difference that is not in the table is a defect.

Class every difference by where the user acts:

- **Mechanism swap**: the same action from the same place. A window menu item stays a window menu
  item, a click stays a click, an alias becomes a `#bp` command.
- **Platform gap**: the action moves from the window to a typed command, or disappears, because
  core or the web client lacks a feature. This is also a behaviour change.
- **Behaviour choice**: any other difference the owner decides.

Ask one owner question per platform gap, stating the user-visible loss and offering "add it to core
or the web client first" as an option. Never bundle a gap into an accept-all. Mechanism swaps may be
batched in one question.

### Step 4: One test per original branch

Write one test per original branch, named after the branch it covers, with inputs shaped like real
MUD output: the same line formats, colour codes and ordering as a real session, but with made-up
names and values, never private data. Derive the tests from the original and the
parity table, not from the port's own code or the same summary the port was written from.

### Step 5: Independent parity review

Before the PR, run a review by a separate agent that is given only the original plugin file and the
port — no summary, no parity table, no plan. It lists every behavioural difference it finds. You then
check its list against the entry-point inventory from Step 2: every entry point with no same-place
equivalent must appear. Put that list in the PR body, with the entry points that have no same-place
equivalent (gaps) listed apart from other differences, and each item marked **approved** (it is in the parity table) or
**fixed** (the port now matches). An item that is neither blocks the PR.

## Notes

- Claims in the parity table, the plan and the PR body follow the `verified-claims` skill: paste the
  command and output that show a behaviour, and re-read the original instead of repeating a claim
  from an earlier issue.
- Refer to "the original plugin file" in issues, plans, PRs and commits. Do not write the path of
  the private repository the originals live in.
- Write scratch files to `tmp/agents/<agent>/` with the issue number in the name, and delete them
  when the task is done.
