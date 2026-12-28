"""The shared part of a plug-in robot's controller (issue #750): `RaspbotDesk`, `Ros2Desk`, more.

A desk derives from `Desk`, and has no code for STOP except what stops its robot (`stop`):
- Each method in `Desk.MOVES` that it has (`press`, `look`) first asks `lab_os.permissions`: no page
  and no AI moves a stopped robot, no page moves it from a screen that may not drive it, and no AI
  moves it against its AI mode (issue #777). These methods get the page (or the AI tool) first, and
  return "" or a sentence that says why not.
- Its Speed and its limit are the shared ones (`lab_os.speeds.RobotSpeed`, issue #776): the subclass
  drives at `speed`, and gives its robot's name (`name`) and its Speed at the start.
- After `stop(by)`, the AI requests that use the robot end, and every page that holds a button must
  let go first. `stop` returns False when the command did not go out: STOP is not confirmed.
"""

import functools
import time
from collections.abc import Awaitable, Callable

from lab_os.permissions import PERMISSIONS, SCREEN
from lab_os.speeds import START_SPEED, RobotSpeed
from lab_os.stops import MARKS, by_ai

LET_GO_S = 0.5  # a look stick that sent nothing for this long was let go (it sends no `release`)
LET_GO = "Let go of the stick after STOP, then move it again."


def _asks_first(move: Callable[..., Awaitable[str]]) -> Callable[..., Awaitable[str]]:
    looks = move.__name__ == "look"

    @functools.wraps(move)
    async def asked(self: "Desk", page, *args, **kw) -> str:
        if not by_ai():
            self._screens = {p: a for p, a in self._screens.items() if p in self.held or p is page}
            self._screens[page] = SCREEN.get()
        if why := PERMISSIONS.why_not(self.name, fake=self.is_fake):
            if not by_ai():
                self._wait_for_release(page, looks)
            return why
        if by_ai():
            self._ai_pages = {p for p in self._ai_pages if p is self.mover} | {page}
        elif looks and self._still_looks(page):
            return LET_GO
        return await move(self, page, *args, **kw)

    return asked


def _ends_requests(stop: Callable[..., Awaitable]) -> Callable[..., Awaitable[bool]]:
    @functools.wraps(stop)
    async def stops(self: "Desk", by: str = "") -> bool:
        MARKS.hit(self.name)
        now = time.monotonic()
        self._blocked |= self.held  # not only the driver (issue #647)
        self._look_blocked |= {p for p, at in self._look_at.items() if now - at <= LET_GO_S}
        self.stop_failed = await stop(self, by) is False
        return not self.stop_failed

    return stops


class Desk(RobotSpeed):
    """One robot that the pages and the AI tools share: who drives, STOP, and the AI's part."""

    MOVES = ("press", "look")

    def __init_subclass__(cls, **kw) -> None:
        super().__init_subclass__(**kw)
        for name in cls.MOVES:
            if name in cls.__dict__:
                setattr(cls, name, _asks_first(cls.__dict__[name]))
        if "stop" in cls.__dict__:
            cls.stop = _ends_requests(cls.__dict__["stop"])

    def __init__(self, speed: float = START_SPEED) -> None:
        super().__init__(speed)
        self.driver = None  # the page (or the AI tool) that drives, or None
        self.held: set = set()  # pages whose button or stick is held now, also the refused ones
        self._blocked: set = set()  # pages that held a button at STOP: they must let go first
        self._look_at: dict = {}  # page → when its look stick last sent (monotonic)
        self._look_blocked: set = set()  # pages whose look stick was held at STOP
        self.stop_failed = False  # the last stop command did not go out: it may still move
        self._ai_pages: set = set()  # an AI's: the one that moves the robot, and the last to ask
        self._screens: dict = {}  # page → its screen's address (None: the brain's own computer)

    @property
    def mover(self) -> object | None:
        """Who moves the robot now: the driver, or who started another move of it."""
        return self.driver

    @property
    def in_use(self) -> bool:
        """Someone or something moves the robot now, or has it for itself: no switch of the venue
        (issue #806)."""
        return self.mover is not None

    @property
    def stops(self) -> int:
        """How many times this robot was stopped so far."""
        return MARKS.count(self.name)

    def _wait_for_release(self, page, looks: bool) -> None:
        """This page's button or stick is held while the robot is stopped: it must be let go before
        it moves the robot. After Resume, it moves nothing."""
        if looks:
            self._look_at[page] = time.monotonic()
            self._look_blocked.add(page)
        else:
            self.held.add(page)
            self._blocked.add(page)

    def _still_looks(self, page) -> bool:
        """The page's look stick has been held since STOP."""
        now = time.monotonic()
        self._look_at = {p: at for p, at in self._look_at.items() if now - at <= LET_GO_S}
        held = page in self._look_blocked and page in self._look_at
        self._look_blocked &= self._look_at.keys()
        self._look_at[page] = now
        return held

    async def stop(self, by: str = "") -> bool | None:
        """Stop the robot now, whoever drives it (a STOP button, or an AI's own stop). False: the
        command did not go out."""
        raise NotImplementedError

    async def stop_ai(self, by: str = "") -> bool | None:
        """Stop AI: stop the robot if an AI moves it now. A person who drives it goes on."""
        if self.mover is not None and self.mover in self._ai_pages:
            return await self.stop(by)
        return None

    async def end_ai_move(self) -> None:
        """The robot became Read-only for an AI (issue #777): if an AI moves it now, it holds still.
        This is no STOP: a person may drive it at once."""
        if self.mover is not None and self.mover in self._ai_pages:
            await self._let_go(self.mover)

    async def check_driver(self) -> None:
        """The screens' permissions changed: the robot holds still when the page that drives it is
        on a screen that may not drive it any more."""
        page = self.mover
        if page is None or page in self._ai_pages or self.is_fake:
            return
        address = self._screens.get(page)
        if address is not None and not PERMISSIONS.screens.drives(address, self.name):
            await self._let_go(page)

    async def _let_go(self, page) -> None:
        """Hold still and free the control (a desk's `hold`); a desk without one stops."""
        hold = getattr(self, "hold", None)
        await (hold(page) if hold else self.stop("Permission"))
