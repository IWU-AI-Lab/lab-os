"""The screen that started an AI request, and whether May drive was taken away from it since (issue
#653).

A question to the assistant, or an AI task, from another screen runs inside `asked_by(asker)`. A
context variable carries the asker, so every step and every background task of the request has it.
The robot tools, the programs and the task loop ask `drive_taken()` before and during each move.
Once the permission is taken away, the request stays ended, also when the permission comes back. A
request from the brain's own computer (also an AI tool's, over MCP) has no asker: it goes on.

`TASK_ROBOT` is the robot that an AI task is for (issue #752): its programs move no other robot.
`AI_TOOL` says which AI tool makes a call, so that a robot knows an AI tool's first move (#665).
"""

import contextlib
import contextvars
from collections.abc import Callable, Iterator
from dataclasses import dataclass

DRIVE_TAKEN = "May drive was taken away from the screen that started this, so it ended."


@dataclass(frozen=True)
class AskingScreen:
    """The screen that asks for an AI task in words (issue #659): whether it may drive now, and
    where its result goes."""

    may_drive: Callable[[], bool]  # the brain's own computer, or a screen with May drive
    device: str = ""  # its device name
    address: str = ""
    link: object = None  # its voice connection (hub.voice.VoiceLink), for a spoken question


class Asker:
    """One request's screen. `taken()`: how many times its address lost May drive so far."""

    def __init__(self, address: str, taken: Callable[[], int]):
        self.address = address
        self._taken, self._before = taken, taken()

    @property
    def lost(self) -> bool:
        return self._taken() != self._before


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


def drive_taken() -> bool:
    """The screen that started this request lost May drive since: nothing of it moves any more."""
    asker = ASKER.get()
    return asker is not None and asker.lost
