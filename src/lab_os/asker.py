"""The screen that started an AI request, and which robots were taken away from it since (issues
#653 and #777).

A question to the assistant, or an AI task, from another screen runs inside `asked_by(asker)`. A
context variable carries the asker, so every step and every background task of the request has it.
`lab_os.permissions` asks it before and during each move. Once a robot is taken away from the
screen, the request stays ended for that robot, also when the permission comes back; it goes on with
the screen's other robots. A request from the brain's own computer (also an AI tool's, over MCP) has
no asker: it goes on.

`TASK_ROBOT` is the robot that an AI task is for (issue #752): its programs move no other robot.
`AI_TOOL` says which AI tool makes a call, so that a robot knows an AI tool's first move (#665).
"""

import contextlib
import contextvars
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

from lab_os.stops import MARKS

DRIVE_TAKEN = "May drive was taken away from the screen that started this, so it ended."


@dataclass(frozen=True)
class AskingScreen:
    """The screen that asks for an AI task in words (issue #659): which robots it may drive
    now, and where its result goes."""

    may_drive: Callable[[str], bool]  # may it drive the robot of this name now?
    device: str = ""  # its device name
    address: str = ""
    link: object = None  # its voice connection (hub.voice.VoiceLink), for a spoken question


class Asker:
    """One request's screen. `taken()`: how many times its address lost each robot so far (`""`: its
    last robot), by the robots' names in STOP (`MARKS.body`)."""

    def __init__(self, address: str, taken: Callable[[], Mapping[str, int]]):
        self.address = address
        self._taken, self._before = taken, dict(taken())

    def lost(self, robot: str = "") -> bool:
        """The screen lost this robot since. No robot: it lost its last one."""
        robot = MARKS.body(robot)
        return self._taken().get(robot, 0) != self._before.get(robot, 0)


# The AI tool that makes a call: its MCP session, "" for the brain's own AI (the assistant, a task)
AI_TOOL: contextvars.ContextVar[str] = contextvars.ContextVar("ai_tool", default="")

# The program (lab_os.tools.program) that makes a call: its own number, 0 outside a program
PROGRAM_RUN: contextvars.ContextVar[int] = contextvars.ContextVar("program_run", default=0)

# The name (devices.yaml) of the robot that the running AI task is for, "" outside a task
TASK_ROBOT: contextvars.ContextVar[str] = contextvars.ContextVar("task_robot", default="")

ASKER: contextvars.ContextVar[Asker | None] = contextvars.ContextVar("asker", default=None)


def which_ai() -> tuple[str, str, int]:
    """The AI that makes this call (issue #779): an AI tool, an AI task, a program that an AI runs,
    or the brain's own assistant. Only the same one may change a move's target during the move."""
    return AI_TOOL.get(), TASK_ROBOT.get(), PROGRAM_RUN.get()


@contextlib.contextmanager
def in_program(number: int) -> Iterator[None]:
    """Every tool call in this block is of this program."""
    token = PROGRAM_RUN.set(number)
    try:
        yield
    finally:
        PROGRAM_RUN.reset(token)


@contextlib.contextmanager
def asked_by(asker: Asker | None) -> Iterator[None]:
    """Everything in this block, and every task started in it, is this screen's request."""
    token = ASKER.set(asker)
    try:
        yield
    finally:
        ASKER.reset(token)


@contextlib.contextmanager
def for_task_robot(name: str) -> Iterator[None]:
    """Every tool call in this block is of an AI task for this robot."""
    token = TASK_ROBOT.set(name)
    try:
        yield
    finally:
        TASK_ROBOT.reset(token)


def drive_taken(robot: str = "") -> bool:
    """The screen that started this request lost the robot since (no robot: its last one): nothing
    of the request moves it any more."""
    asker = ASKER.get()
    return asker is not None and asker.lost(robot)
