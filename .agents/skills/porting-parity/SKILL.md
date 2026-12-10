---
name: porting-parity
description: Use when porting an original plugin to this project or changing a ported plugin — before writing the port, before claiming it matches the original, and before opening the PR.
---

Skill: port-plugin

Self-check before porting or changing a ported plugin:

1. Is this a port of an original plugin? If not, this rule does not apply. If
   it is, the `port-plugin` skill is the procedure.
2. Did I read the original plugin file itself, and the helpers it calls, rather
   than a summary of it? Dynamically built SQL or strings and Lua truthiness
   are where summaries lose behavior (#14).
3. Is every difference from the original (changed, missing or added) in the
   parity table and approved by the owner? An unflagged "improvement" is a
   difference (#16).
4. Does each original branch have its own test, named after it, with inputs
   shaped like real MUD output (real formats, made-up names and values)?
   Tests derived from the same summary as the port prove nothing (#17).
5. Did the independent parity review run: a separate agent given only the
   original and the port, with the differences it listed in the PR body, each
   marked approved or fixed?

Observed failures: endavis/bastproxy-bastaard#16, endavis/bastproxy-bastaard#17, endavis/bastproxy-bastaard#14
