"""Visitor mode (quick job 35): "It's demo time" on the brain's own screen.

Visitor mode is on or off, in any venue (issue #805). It changes what the hub shows, and nothing
about a robot: the venue, the limits, the speeds, the AI modes and the persona stay as they are.
`visitor_mode:` in place.yaml says what it hides and which cards it shows (⚙ → Visitor Mode).

The hub's assistant gets three tools, and the AI decides when to use them (no fixed phrases):
- `start_visitor_mode`: when told visitors are here, a demo or tour is starting, guests arrived…
  The tool returns facts for the welcome (the place, what it is, the robot arms really plugged in
  now, the cards on the screen); the assistant says it in its own words.
- `exit_visitor_mode`: when told to exit visitor mode, the visitors have left, the demo is over.
- `wave` (only while visitor mode is on): the arm plays gestures.yaml's fixed wave. The AI decides
  to wave; it never chooses the motion.
Only offered to a question asked on the brain's own computer (or a headset on its USB cable):
other screens may be in a hallway. Settings → Visitor Mode does the same without asking.
It lasts until it's exited or the brain restarts.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from lab_os import plugins
from lab_os.devices import Registry

START, EXIT, WAVE = "start_visitor_mode", "exit_visitor_mode", "wave"

NO_ARGS = {"type": "object", "properties": {}}
TOOLS = {
    START: "Switch this hub to visitor mode. Use it when someone says visitors or guests are here, "
    "it's demo time, a tour or a demo is starting, or asks you to say hello to the visitors. It "
    "returns facts for your welcome: then welcome them in two or three short sentences (the place, "
    "what it is, the robots that are here if it lists any: only those). If it lists cards, point "
    "them to the cards on the screen, saying what they are.",
    EXIT: "Leave visitor mode: the hub shows everything again. Use it when someone asks to exit or "
    "stop visitor mode, says the visitors have left or the demo is over.",
    WAVE: "Wave hello with the robot arm: a fixed, gentle wave (the arm goes to its ready pose "
    "first). Use it when someone asks you or the robot to wave or say hi with the arm.",
}


def tool(name: str) -> dict:
    """A tool in the OpenAI-style format the chat sends."""
    return {
        "type": "function",
        "function": {"name": name, "description": TOOLS[name], "parameters": NO_ARGS},
    }


def spoken_name(name: str, kind: str) -> str:
    """A robot as said aloud: so101-white → "the white SO-101 arm"."""
    label = plugins.arm_kinds().get(kind, kind)  # each arm plug-in's words (issue #477)
    rest = name.removeprefix(f"{kind}-")
    return f"the {rest.replace('-', ' ')} {label}" if rest != name else f"the {label} {name}"


def robots_here(
    registry: Registry, open_arms: set[str], exists=lambda p: Path(p).exists()
) -> list[str]:
    """The robot arms really plugged in now, by device-list name: those that the
    brain has open (`open_arms`, connected) and any other arm whose serial port is there. Leaders,
    cameras and the software arm aren't robots here."""
    out = []
    for d in registry.devices.values():
        if d.kind not in plugins.arm_kinds():
            continue
        if d.name in open_arms or any(exists(p) for p in d.ports):
            out.append(d.name)
    return out


@dataclass
class VisitorDesk:
    """The visitor-mode tools for the hub's chat. `is_on()`: visitor mode is on now; `set_on(on)`
    switches it; `facts()` is what the welcome may say; `wave()` checks and starts the wave (raises
    ValueError with a sentence if the arm can't)."""

    is_on: Callable[[], bool]
    set_on: Callable[[bool], None]
    facts: Callable[[], dict]
    wave: Callable[[], Awaitable[None]]

    moves = frozenset((WAVE,))  # not after a STOP in the same question (issue #625)

    def tools(self, local: bool) -> list[dict]:
        """What the assistant may do now: start visitor mode, or (while it's on) exit it and wave.
        Nothing for a screen other than the brain's own."""
        if not local:
            return []
        return [tool(EXIT), tool(WAVE)] if self.is_on() else [tool(START)]

    async def call(self, name: str, local: bool, arguments: str = "{}") -> tuple[str, list[dict]]:
        """Run one: (the result for the AI, events for the asking page). The tools take no
        arguments."""
        if not local or name not in TOOLS:
            return f"Error: {name} isn't a tool you have here.", []
        if name == START:
            self.set_on(True)
            facts = self.facts() | {"visitor_mode": "on"}
            return json.dumps(facts), [{"type": "visitor_mode", "on": True}]
        if name == EXIT:
            if not self.is_on():
                return "Visitor mode was already off.", []
            self.set_on(False)
            said = "Visitor mode is off. Say so in a few words."
            return said, [{"type": "visitor_mode", "on": False}]
        if not self.is_on():
            return "Error: the wave is only for visitor mode.", []
        try:
            await self.wave()
        except ValueError as e:
            return f"Error: the arm can't wave right now: {e} Say so kindly.", []
        return "The arm is waving now (a few seconds). Say hello.", [{"type": "wave"}]
