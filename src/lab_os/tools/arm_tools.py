"""The robot tools of every open arm, by the arm's name (issue #784).

An AI can use each connected arm that its mode permits, also one that no hand is chosen for. It
names the arm. `pick` says which arm a call without a name is for: the AI task's; else the only one
that is connected; else none, and the message names them.
"""

from collections.abc import Callable, Iterator

from lab_os.asker import TASK_ROBOT
from lab_os.plugins.base import WhichRobot
from lab_os.teleop.arms import Arms
from lab_os.tools.calllog import CallLog
from lab_os.tools.robot import RobotTools


class ArmTools:
    def __init__(self, arms: Arms, make: Callable[..., RobotTools], calls: CallLog) -> None:
        """`make(loop)`: the tools of one arm."""
        self.arms, self.calls, self._make = arms, calls, make
        # the MCP sessions that used the brain: they hear about an arm that took the software
        # arm's place (issue #728)
        self.mcp_sessions: set[str] = set()
        self._tools: list[RobotTools] = []
        for loop in arms:
            self._add(loop)
        arms.on_open.append(self._add)

    @classmethod
    def of(cls, tools: "ArmTools | RobotTools") -> "ArmTools":
        """One arm's tools alone: one arm."""
        if isinstance(tools, ArmTools):
            return tools
        return cls(Arms.of(tools.loop), lambda _loop: tools, tools.calls)

    def _add(self, loop) -> None:
        tools = self._make(loop)
        tools.mcp_sessions = self.mcp_sessions
        self._tools.append(tools)

    def __iter__(self) -> Iterator[RobotTools]:
        """In the arms' order: the right hand's, the left hand's, then the others."""
        by_loop = {id(t.loop): t for t in self._tools}
        return iter([by_loop[id(x)] for x in self.arms if id(x) in by_loop])

    def names(self) -> list[str]:
        return [t.name for t in self]

    def get(self, name: str) -> RobotTools | None:
        return next((t for t in self if t.name == name), None)

    @property
    def right(self) -> RobotTools:
        """The right hand's arm: what the pages with one arm show."""
        return next(iter(self))

    @property
    def replaceable(self) -> RobotTools:
        """The arm whose place another one can take (`Arms.stand_in`), else the right hand's."""
        return self.get(self.arms.stand_in) or self.right

    def pick(self, arm: str | None = None, camera: str | None = None) -> RobotTools:
        """The arm that an AI's call is for. `camera`: a call about a camera is for the arm that has
        it. Raises WhichRobot when the call must name the arm, or names one that is not open."""
        if arm:
            if (named := self.get(arm)) is not None:
                return named
            raise WhichRobot(self._not_here(arm))
        if camera:
            has = (t for t in self if camera.startswith(f"{t.name}-cam-"))
            return next(has, self.right)
        if (mine := self.get(TASK_ROBOT.get())) is not None:
            return mine
        here = [t for t in self if t.connected]
        if len(here) == 1:
            return here[0]
        if not here:
            return self.right  # it refuses with its own sentence: disconnected
        raise WhichRobot(f"Give the arm's name in `arm`. The arms: {', '.join(self._names(here))}.")

    @staticmethod
    def _names(tools: list[RobotTools]) -> list[str]:
        return [t.name for t in tools]

    def _not_here(self, arm: str) -> str:
        if arm in self.arms.waiting:
            why = self.arms.waiting[arm]
            return (
                why
                and f"{arm} is not open. {why}"
                or (
                    f"{arm} is not open. A person opens it: they choose it on Arm Control, or they "
                    "give it to an AI task."
                )
            )
        names = self._names([t for t in self if t.connected]) or self.names()
        return (
            f"no arm called {arm!r} is connected; the connected "
            f"{'arm is' if len(names) == 1 else 'arms are'} {', '.join(map(repr, names))}"
        )
