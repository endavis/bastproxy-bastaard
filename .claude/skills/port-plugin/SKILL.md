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

(All three are issues or PRs in `endavis/bastproxy-bastaard`.) The causes were the same: the spec
was a summary rather than the original, the tests were derived from the same summary, agents made
unflagged "improvements", and review checked process rather than parity with the original.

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

### Step 3: Ask about every difference

Any difference between the original and the port — a behaviour changed, missing or added — is an
ask-first decision for the owner. Do not decide it yourself, and do not fold in an "improvement"
because it looks better. Ask, and record each approved difference in the parity table with the
owner's decision. A difference that is not in the table is a defect.

### Step 4: One test per original branch

Write one test per original branch, named after the branch it covers, with inputs shaped like real
MUD output: the same line formats, colour codes and ordering as a real session, but with made-up
names and values, never private data. Derive the tests from the original and the
parity table, not from the port's own code or the same summary the port was written from.

### Step 5: Independent parity review

Before the PR, run a review by a separate agent that is given only the original plugin file and the
port — no summary, no parity table, no plan. It lists every behavioural difference it finds. Put
that list in the PR body, with each item marked **approved** (it is in the parity table) or
**fixed** (the port now matches). An item that is neither blocks the PR.

## Notes

- Claims in the parity table, the plan and the PR body follow the `verified-claims` skill: paste the
  command and output that show a behaviour, and re-read the original instead of repeating a claim
  from an earlier issue.
- Refer to "the original plugin file" in issues, plans, PRs and commits. Do not write the path of
  the private repository the originals live in.
- Write scratch files to `tmp/agents/<agent>/` with the issue number in the name, and delete them
  when the task is done.
