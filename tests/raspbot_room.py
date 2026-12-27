"""Help for the tests that drive the fake Raspbot in its room (issue #657): a clock that jumps.

A calibration takes the car minutes. Here, the event loop's time does not wait: when nothing is
ready, the clock goes on to the next timer at once. So a test is fast, and the same each time. Only
for code with no threads and no network: the pictures' work runs in the loop (`at_once`)."""

import asyncio
import selectors
from types import SimpleNamespace

from lab_os.plugins.raspbot import driver
from lab_os.plugins.raspbot.calibrate import Calibrator
from lab_os.plugins.raspbot.driver import RaspbotDesk
from lab_os.plugins.raspbot.moves import Mover
from lab_os.plugins.raspbot.world import Room, RoomRaspbot
from lab_os.speeds import LIMITS

SMALL = (320, 240)  # the camera's picture: 4 times less work


class _Jump(selectors.DefaultSelector):
    """Never waits: the time goes on instead."""

    clock = 1000.0

    def select(self, timeout=None):
        ready = super().select(0)
        if not ready and timeout is None:
            raise RuntimeError("nothing happens any more")
        if not ready and timeout > 0:
            self.clock += timeout
        return ready


class JumpLoop(asyncio.SelectorEventLoop):
    def __init__(self) -> None:
        self.jump = _Jump()
        super().__init__(self.jump)

    def time(self) -> float:
        return self.jump.clock


async def at_once(work, *args):
    return work(*args)


def play(monkeypatch, scene) -> None:
    """Run `scene()` (a coroutine function) with a clock that jumps."""
    with asyncio.Runner(loop_factory=JumpLoop) as runner:
        loop = runner.get_loop()
        monkeypatch.setattr(driver, "time", SimpleNamespace(monotonic=loop.time))
        runner.run(scene())


class Car:
    """The fake Raspbot in its room, with the desk that drives it."""

    def __init__(self, **room) -> None:
        self.room = Room(**{"size": SMALL} | room)
        self.bot = RoomRaspbot(room=self.room)
        LIMITS.set_max(self.bot.name, 0.5)  # a calibration up to 50 %, as in the lab
        self.desk = RaspbotDesk(self.bot)
        self.allowed = True
        self.mover = Mover(self.desk, self.bot.pictures, lambda: self.allowed)
        self.calibrator = Calibrator(self.desk, self.bot.pictures, lambda: self.allowed)
        self.mover.compute = self.calibrator.mover.compute = at_once
        self._tasks = [asyncio.create_task(self.desk.run()), asyncio.create_task(self.bot.run())]

    async def __aenter__(self) -> "Car":
        await asyncio.sleep(1)
        return self

    async def __aexit__(self, *_exc) -> None:
        await self.calibrator.end()
        for task in self._tasks:
            task.cancel()

    async def calibrate(self) -> str:
        """The whole calibration; returns what the panel says."""
        page = object()
        assert self.calibrator.start(page) == ""
        while self.calibrator.running:
            await asyncio.sleep(0.5)
        return self.calibrator.message
