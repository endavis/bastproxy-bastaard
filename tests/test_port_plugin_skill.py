"""The `port-plugin` skill must keep its five steps and its porting-parity rule (#15).

Ports of original plugins drifted from the originals three times (#14, #16, #17) because the spec
was a summary, the tests came from the same summary, and review checked process rather than parity.
The skill's steps are the control, and the `porting-parity` rule is its always-loaded self-check.

Scoped to the agents a project actually wires, per `tests/agent_roster.py` (#690).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from agent_roster import agent_is_present

REPO_ROOT = Path(__file__).resolve().parents[1]

CLAUDE_COPY = REPO_ROOT / ".claude" / "skills" / "port-plugin" / "SKILL.md"
SHARED_SKILL = REPO_ROOT / ".agents" / "skills" / "port-plugin" / "SKILL.md"
RULE_FILES = (
    REPO_ROOT / ".claude" / "rules" / "porting-parity.md",
    REPO_ROOT / ".agents" / "skills" / "porting-parity" / "SKILL.md",
    REPO_ROOT / ".github" / "instructions" / "porting-parity.instructions.md",
)

STEPS: tuple[str, ...] = (
    "### Step 1: Read the original",
    "### Step 2: Build the parity table",
    "### Step 3: Ask about every difference",
    "### Step 4: One test per original branch",
    "### Step 5: Independent parity review",
)

# (step index, label, substring) triples the body must carry, each inside its step.
CONTRACT: tuple[tuple[int, str, str], ...] = (
    (0, "the original file, not a summary", "never only a summary"),
    (0, "helpers it calls", "helpers it calls"),
    (0, "dynamic SQL", "Dynamically built SQL"),
    (0, "Lua truthiness", "Lua truthiness"),
    (1, "line references", "line references"),
    (1, "in the issue or plan", "issue or the plan"),
    (2, "ask-first", "ask-first decision for the owner"),
    (2, "approved differences recorded", "record each approved difference"),
    (3, "one test per branch", "one test per original branch"),
    (3, "real MUD output", "real MUD output"),
    (4, "separate agent", "separate agent"),
    (4, "no summary", "no summary"),
    (4, "list in the PR body", "PR body"),
    (4, "approved or fixed", "**approved**"),
)

CITED_FAILURES: tuple[str, ...] = (
    "endavis/bastproxy-bastaard",
    "#14",
    "#16",
    "#17",
)

# The private repository the originals live in must never be named.
PRIVATE_MARKERS: tuple[str, ...] = ("mud-private",)


def _bodies() -> list[tuple[str, Path]]:
    bodies: list[tuple[str, Path]] = []
    if agent_is_present("claude"):
        bodies.append(("claude", CLAUDE_COPY))
    if any(agent_is_present(a) for a in ("codex", "antigravity", "copilot")):
        bodies.append(("shared", SHARED_SKILL))
    return bodies


def _text(path: Path) -> str:
    """Return the body with wrapped lines joined, so a sentence that wraps still matches."""
    return re.sub(r"[ \t]*\n[ \t]*", " ", path.read_text(encoding="utf-8"))


def _step(text: str, number: int) -> str:
    start = text.find(STEPS[number])
    if start == -1:
        return ""
    end = text.find(STEPS[number + 1]) if number + 1 < len(STEPS) else len(text)
    return text[start:end]


def test_a_body_exists_on_every_wired_surface() -> None:
    if not _bodies():
        pytest.skip("no AI agent is wired in this project")
    missing = [s for s, p in _bodies() if not p.is_file()]
    assert not missing, f"port-plugin is missing on: {missing}"


def test_steps_run_in_order() -> None:
    for surface, path in _bodies():
        text = path.read_text(encoding="utf-8")
        positions = [text.find(step) for step in STEPS]
        assert -1 not in positions, f"{surface} is missing a step: {positions}"
        assert positions == sorted(positions), f"{surface} steps are out of order"


def test_each_step_carries_its_contract() -> None:
    missing = []
    for surface, path in _bodies():
        text = _text(path)
        for number, label, needle in CONTRACT:
            if needle not in _step(text, number):
                missing.append(f"{surface}: step {number + 1} lacks {label}")
    assert not missing, missing


def test_observed_failures_are_cited() -> None:
    missing = [
        f"{surface}: {needle}"
        for surface, path in _bodies()
        for needle in CITED_FAILURES
        if needle not in _text(path)
    ]
    assert not missing, missing


def test_no_private_path_is_named() -> None:
    leaked = [
        f"{surface}: {marker}"
        for surface, path in _bodies()
        for marker in PRIVATE_MARKERS
        if marker in path.read_text(encoding="utf-8")
    ]
    assert not leaked, leaked


def test_the_rule_is_mirrored_with_one_body() -> None:
    existing = [p for p in RULE_FILES if p.is_file()]
    if not existing:
        pytest.skip("no rule surface is present")
    assert len(existing) == len(RULE_FILES), f"porting-parity rule missing: {RULE_FILES}"
    marker = "Skill: port-plugin"
    bodies = {p.read_text(encoding="utf-8").split(marker, 1)[1] for p in RULE_FILES}
    assert len(bodies) == 1, "the porting-parity bodies differ between surfaces"
    for path in RULE_FILES:
        text = path.read_text(encoding="utf-8")
        assert "Observed failures: endavis/bastproxy-bastaard#16" in text
        assert not any(m in text for m in PRIVATE_MARKERS)
