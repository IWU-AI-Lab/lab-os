"""STOP and Resume: the one place that knows what is stopped (issue #750).

A STOP stops exactly what its name says. There is one for each robot ("Stop so101-white"), one for
the AI ("Stop AI": all that an AI does with a robot, on every robot) and Stop All (every robot).
Each robot, and the AI, has two marks: stopped by its own button, and stopped by Stop All. It moves
only when both are off. An AI moves a robot only when the robot and the AI both have no mark.
- Resume of a robot, or Resume AI, clears both marks of that one.
- Resume All clears only the marks of Stop All.
- A robot plugged in while Stop All is on is stopped too. A new start of the brain has no marks.

`MARKS` is the only copy. Every way to move a robot asks it: the arm loop (`teleop.loop`), each
plug-in robot's desk (`plugins.desk.Desk`), the MCP server for every AI, the AI tasks, the programs
and the Training page's starts. `lab_os.stop_desk` presses the buttons: it sets the marks and stops
the robots. Things that move no robot never ask.

A request of an AI (a question's tools, a task, one MCP call, a program) runs inside `request()`. It
keeps how many STOPs there were when it began, so it stays ended after a STOP, also after Resume
(`ended`). Code outside a request is a person's: the pages, the headset, the car's calibration.
"""

import contextlib
import contextvars
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

ALL, AI = "all", "ai"  # the two targets that are no robot
AI_WAITS = "Only a person can press it: tell the user, and do not try again until the user says so."
# an AI's request that a STOP ended moves nothing more, also after Resume
STOP_ENDED = "A STOP ended this request. Do not start it again unless the user asks."


@dataclass(frozen=True)
class Mark:
    at: float  # epoch seconds
    by: str  # the device that the STOP came from, "" when the page did not say


# How many STOPs each target had when the AI's request began; None: no AI's request
BEGAN: contextvars.ContextVar[dict[str, int] | None] = contextvars.ContextVar("began", default=None)


def by_ai() -> bool:
    """The code that runs now belongs to an AI's request."""
    return BEGAN.get() is not None


class Stops:
    def __init__(self) -> None:
        self.robots: Callable[[], Iterable[str]] = tuple  # the robots there are now
        # one physical robot can have two names (raspbot1-ros is raspbot1 through ROS 2): a name →
        # the name that its STOP uses
        self.body: Callable[[str], str] = lambda name: name
        self._own: dict[str, Mark] = {}
        self._all: Mark | None = None
        self._resumed: set[str] = set()  # resumed one by one since the last Stop All
        self._count: Counter[str] = Counter()

    def clear(self) -> None:
        """A new start of the brain: nothing is stopped."""
        self._own.clear()
        self._all = None
        self._resumed.clear()

    def stop_name(self, target: str) -> str:
        """The button's words: "Stop All", "Stop AI", "Stop so101-white"."""
        return f"Stop {self._word(target)}"

    def resume_name(self, target: str) -> str:
        return f"Resume {self._word(target)}"

    def _word(self, target: str) -> str:
        return {ALL: "All", AI: "AI"}.get(target) or self.body(target)

    # ---------- the buttons (lab_os.stop_desk) ----------

    def press(self, target: str, by: str = "") -> None:
        target = self.body(target)
        mark = Mark(time.time(), by)
        if target == ALL:
            self._all = mark
            self._resumed.clear()
        else:
            self._own[target] = mark
        self._count[target] += 1

    def resume(self, target: str) -> None:
        target = self.body(target)
        if target == ALL:
            self._all = None
        else:
            self._own.pop(target, None)
            if self._all is not None:
                self._resumed.add(target)
                if self._resumed.issuperset((AI, *map(self.body, self.robots()))):
                    self._all = None  # each one was resumed: Stop All is over
        if self._all is None:
            self._resumed.clear()

    # ---------- what is stopped ----------

    def on(self, target: str) -> list[tuple[str, Mark]]:
        """The STOPs that hold this target: each button's words, and its mark."""
        own, everything = self.own_mark(target), self.all_mark(target)
        out = [(self.stop_name(target), own)] if own and target != ALL else []
        return [*out, (self.stop_name(ALL), everything)] if everything else out

    def own_mark(self, target: str) -> Mark | None:
        return self._all if target == ALL else self._own.get(self.body(target))

    def all_mark(self, target: str) -> Mark | None:
        """The mark of Stop All on this target."""
        return None if self.body(target) in self._resumed else self._all

    def stopped(self, target: str) -> bool:
        return self.own_mark(target) is not None or self.all_mark(target) is not None

    @property
    def something(self) -> bool:
        """Something is stopped now."""
        return self._all is not None or bool(self._own)

    def why_not(self, robot: str = "", ai: bool | None = None) -> str:
        """Why nothing may move this robot now: which STOP is on, and which Resume to press. ""
        when it may move. `ai`: an AI will move it (None: `by_ai`). No robot: only the AI's own
        marks. An AI that asks is told that it cannot press Resume."""
        ai = by_ai() if ai is None else ai
        held = [t for t in ((robot,) if robot else ()) + ((AI,) if ai else ()) if self.stopped(t)]
        if not held:
            return ""
        on = [t for t in held if self.own_mark(t)]
        only_all = not on
        if any(self.all_mark(t) for t in held):
            on.append(ALL)
        names = " and ".join(self.stop_name(t) for t in on)
        press = " and ".join(self.resume_name(t) for t in ((ALL,) if only_all else held))
        said = f"{names} {'are' if len(on) > 1 else 'is'} on. Press {press} first."
        return f"{said} {AI_WAITS}" if by_ai() else said

    # ---------- a request that a STOP ended ----------

    def hit(self, robot: str) -> None:
        """This robot was stopped, by a button or by an AI's own `stop` (which sets no mark): the
        requests that use it end."""
        self._count[self.body(robot)] += 1

    def count(self, robot: str) -> int:
        """How many times this robot was stopped so far."""
        return self._count[self.body(robot)] + self._count[ALL]

    def snapshot(self) -> dict[str, int]:
        return dict(self._count)

    @contextlib.contextmanager
    def request(self, began: dict[str, int] | None = None, new: bool = False) -> Iterator[None]:
        """Everything in this block, and every task started in it, is one request of an AI. Inside
        another request: part of that one, except with `new`. `began`: a snapshot from before."""
        if began is None and BEGAN.get() is not None and not new:
            yield
            return
        token = BEGAN.set(self.snapshot() if began is None else began)
        try:
            yield
        finally:
            BEGAN.reset(token)

    def ended(self, robot: str = "", began: dict[str, int] | None = None, ai: bool = True) -> bool:
        """A STOP that counts for this AI request came since it began: of this robot, of the AI, or
        Stop All. False outside a request. `ai=False`: for a person's start, from the snapshot
        `began`; Stop AI does not count."""
        began = BEGAN.get() if began is None else began
        if began is None:
            return False
        targets = (ALL, *((self.body(robot),) if robot else ()), *((AI,) if ai else ()))
        return any(self._count[t] != began.get(t, 0) for t in targets)


MARKS = Stops()
