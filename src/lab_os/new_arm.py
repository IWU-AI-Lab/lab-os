"""An AI request that began on the fake arm never moves the real arm that replaces it (issue #728).

Started with no arm, the brain drives the fake arm and takes a real one that is plugged in later
(`hub.server.take_new_arm`). An AI often thinks for longer than the fake arm must be still for
that. So each request keeps the arm that it began on (`StartArm`), in a context variable like the
asking screen (lab_os.asker): every step and background task of the request has it. Once another
arm took its place, the request ends, and nothing of it moves any more. A request on another robot
(the Raspbot) goes on.
"""

import contextlib
import contextvars
from collections.abc import Iterator

NEW_ARM = "A real arm was plugged in, so this task ended. Start it again to use the real arm."


class StartArm:
    """The arm that `robot` (an arm's `RobotTools`) had when a request began. Another robot has no
    arm that can be replaced: never `replaced`."""

    def __init__(self, robot: object):
        self.robot = robot
        self._arm = getattr(robot, "arm", None)

    @property
    def replaced(self) -> bool:
        return getattr(self.robot, "arm", None) is not self._arm


START_ARM: contextvars.ContextVar[StartArm | None] = contextvars.ContextVar(
    "start_arm", default=None
)


@contextlib.contextmanager
def started_on(start: StartArm | None) -> Iterator[None]:
    """Everything in this block, and every task started in it, began on this arm."""
    token = START_ARM.set(start)
    try:
        yield
    finally:
        START_ARM.reset(token)


def arm_replaced() -> bool:
    """A real arm took the place of the arm that this request began on: nothing of it moves."""
    start = START_ARM.get()
    return start is not None and start.replaced
