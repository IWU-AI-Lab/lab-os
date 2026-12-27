"""The parts of the brain's terminal log (issue #593): each log line gets a short coloured tag for
its part (VOICE, ARM, HUB, …), and a part may add a line to the startup summary.

A module joins in one place, its own file, with no change here (docs/dev/dev-setup.md → "The
terminal log"):

    from lab_os import logparts

    logparts.add_part("XARM", "fg_141", __name__, basic="purple", summary=my_summary_line)

`summary(start)` returns a `Line`, a list of them, or None; `start.app` is the brain's app and
`start.args` the command line. The parts below are the brain's own ones."""

import logging
from collections.abc import Callable
from dataclasses import dataclass

log = logging.getLogger(__name__)

MARKS = ("ok", "warn", "missing", "off")  # ✓ fine, ! look here, ✗ missing, – none or off


@dataclass(frozen=True)
class Line:
    """One line of the startup summary: a mark (`MARKS`), a short label, the text."""

    mark: str
    label: str
    text: str


@dataclass(frozen=True)
class Start:
    """What a part's summary gets: the brain's aiohttp app and the command line's options."""

    app: object = None
    args: object = None


@dataclass(frozen=True)
class Part:
    tag: str  # at most 8 letters, CAPS: VOICE, ARM, RASPBOT
    colour: str  # a colorlog colour: "cyan", or one of 256: "fg_45"
    basic: str  # the same in the 8 basic colours (Windows' old console)
    loggers: tuple[str, ...]  # its loggers' names (a name covers the loggers under it too)
    summary: Callable[[Start], "Line | list[Line] | None"] | None = None


PARTS: dict[str, Part] = {}
TAG_WIDTH = 8
DEFAULT_TAG = "LAB-OS"  # a lab-os logger no part names
_by_logger: dict[str, str] = {}  # logger name → tag


def add_part(
    tag: str,
    colour: str,
    *loggers: str,
    basic: str = "",
    summary: Callable[[Start], "Line | list[Line] | None"] | None = None,
) -> Part:
    """Add a part (or more loggers and a summary to a part with that tag). Call it once, when
    the module is imported."""
    tag = tag.upper()[:TAG_WIDTH]
    old = PARTS.get(tag)
    part = Part(
        tag,
        colour,
        basic or (old.basic if old else "white"),
        (old.loggers if old else ()) + tuple(loggers),
        summary or (old.summary if old else None),
    )
    PARTS[tag] = part
    for name in loggers:
        _by_logger[name] = tag
    return part


def part_of(logger: str) -> Part | None:
    """The part of a logger: the one that names it or the nearest logger above it."""
    name = logger
    while name:
        tag = _by_logger.get(name)
        if tag:
            return PARTS[tag]
        name = name.rpartition(".")[0]
    return None


def tag_of(logger: str) -> str:
    """The tag for a logger: its part's, else LAB-OS for lab-os, else the library's name."""
    part = part_of(logger)
    if part:
        return part.tag
    if logger == "lab_os" or logger.startswith("lab_os."):
        return DEFAULT_TAG
    return (logger.split(".")[0] or "LOG").upper()[:TAG_WIDTH]


def summary_lines(start: Start) -> list[Line]:
    """Each part's summary lines, in the order the parts were added. A summary that fails gives
    a line that says so (the brain still starts)."""
    out: list[Line] = []
    for part in PARTS.values():
        if part.summary is None:
            continue
        try:
            got = part.summary(start)
        except Exception as e:  # a module's bug must not stop the brain
            log.warning("%s: the startup summary line failed: %s", part.tag, e)
            got = Line("warn", part.tag.title(), "No summary (see the log).")
        if isinstance(got, Line):
            out.append(got)
        elif got:
            out.extend(got)
    return out


# The brain's own parts. Colours after config/theme.yaml where it has one (primary cyan, ok
# green); amber and red stay for warnings and errors. RASPBOT adds itself in
# plugins/raspbot/driver.py.
add_part("HUB", "fg_153", "lab_os", basic="white")
add_part(
    "DEVICE",
    "fg_109",
    "lab_os.devices",
    "lab_os.hub.live_devices",
    "lab_os.hub.live_devices_api",
    "lab_os.hub.hub_devices",
    "lab_os.hub.hub_devices_api",
    "lab_os.hub.card_reader",
    "lab_os.hub.center_lock",
    "lab_os.hub.room",
    "lab_os.hub.screens",
    "lab_os.quest_view",
    "lab_os.usb_map",
    basic="cyan",
)
add_part(
    "ARM",
    "fg_78",
    "lab_os.robots",
    "lab_os.plugins.so101",  # the arm plug-ins (issue #477)
    "lab_os.plugins.xarm",
    "lab_os.plugins.base",
    "lab_os.teleop",
    "lab_os.hub.arm_desk",
    "lab_os.lerobot_teleop",
    basic="green",
)
add_part("CAMERA", "fg_116", "lab_os.camera_feed", "lab_os.tools.robot_pictures", basic="cyan")
add_part(
    "AI",
    "fg_45",
    "lab_os.ai",
    "lab_os.hub.chat_api",
    "lab_os.personas",
    "lab_os.hub.visitors",
    basic="cyan",
)
add_part(
    "VOICE",
    "fg_141",
    "lab_os.hub.voice",
    "lab_os.hub.wake_clips",
    "lab_os.ai.speech",
    "lab_os.ai.voices",
    "lab_os.ai.wake",
    basic="purple",
)
add_part("MCP", "fg_110", "lab_os.tools", "mcp", basic="blue")
add_part(
    "TRAINING",
    "fg_150",
    "lab_os.plugins.so101.training",
    "lab_os.trained_policy",
    "lab_os.green",
    basic="green",
)
