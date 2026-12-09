"""Follow an object in the camera's pictures during a drive (issue #658). The object detector runs
on the newest picture again and again. The object's direction steers the car (`Mover.run`'s
`guide`). The drive ends when no picture of the last LOST_S has the object."""

import asyncio
import contextlib
import logging
import math
from collections.abc import Awaitable, Callable

import aiohttp

from lab_os.plugins.raspbot import sight
from lab_os.plugins.raspbot.calibration import Calibration
from lab_os.plugins.raspbot.moves import now

log = logging.getLogger(__name__)

LOST_S = 0.5  # no picture with the object for this long: the car stops
SAME_DEG = 15.0  # a match further away from the last direction is another object
FIRST_SIGHT_S = 2.0  # how long it looks for the object while the car stands still
AHEAD_DEG = 4.0  # the distance sensor looks about this far to each side
# An object that is this part of the picture is near. raspbot1's chair on 2026-12-08: 0.21 wide and
# 0.46 high from far away, 0.78 high in the last picture where the detector found it, and 0.58 wide
# when it stood directly in front of the car (the detector did not find it there).
LARGE_WIDTH, LARGE_HEIGHT = 0.45, 0.65


class Follower:
    """`look(jpeg)` gives the matches in a picture, as `find_object.look` does. The camera must look
    straight ahead."""

    def __init__(self, stream, look: Callable[[bytes], Awaitable[dict]], cal: Calibration) -> None:
        self.stream, self.look, self.cal = stream, look, cal
        self.seen_at = -math.inf  # when the last picture with the object came
        self.deg = 0.0  # its direction there, from the car's front
        self.edges = (0.0, 0.0)  # the same for its left and right edge
        self.large = False  # it was a large part of the picture there: it is near
        self.problem = ""  # why there are no pictures
        self._from = math.inf  # older pictures do not count
        self._near = math.inf
        self._news = asyncio.Event()
        self._task: asyncio.Task | None = None

    async def __aenter__(self) -> "Follower":
        self._task = asyncio.create_task(self._read())
        return self

    async def __aexit__(self, *_exc) -> None:
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task

    async def find(
        self,
        near: float = math.inf,
        go_on: Callable[[], bool] = lambda: True,
        about: float = 0.0,
    ) -> bool:
        """The car stands still: look for the object nearest to the direction `about` (0: the car's
        front), at most `near` degrees from it, while `go_on()`. False: no picture has it."""
        self._from = now() + self.cal.delay_s.mean + 0.1  # a picture from before is old
        self.deg, self.seen_at, self._near = about, -math.inf, near
        until = self._from + FIRST_SIGHT_S
        while self.lost and now() < until and not self._task.done() and go_on():
            self._news.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._news.wait(), 0.1)
        return not self.lost

    def pause(self) -> None:
        """The car turns on the spot: the pictures do not count until the next `find`."""
        self._from = math.inf

    async def _read(self) -> None:
        try:
            async with contextlib.aclosing(self.stream()) as pictures:
                async for jpeg in pictures:
                    came = now()
                    if came >= self._from:
                        self._take(await self.look(jpeg), came)
        except (LookupError, OSError, TimeoutError, aiohttp.ClientError) as e:
            self.problem = str(e) or "The Raspbot's camera does not answer."
        except Exception:  # the drive ends: no new picture has the object
            log.exception("raspbot: following an object")
            self.problem = "The object detector failed."
        finally:
            self._news.set()

    def _take(self, out: dict, came: float) -> None:
        if came < self._from:  # `pause` or `find` came during the detection
            return

        def deg(x_px: float) -> float:
            return sight.direction_deg(x_px / out["width_px"] - 0.5, 0, self.cal.focal, 0, 0)

        found = [(deg(one["picture_px"]["x"]), one["box_px"]) for one in out["found"]]
        found = [f for f in found if abs(f[0] - self.deg) <= self._near]
        if not found:
            return
        self.deg, box = min(found, key=lambda f: abs(f[0] - self.deg))
        self.edges = (deg(box["x"]), deg(box["x"] + box["w"]))
        wide, high = box["w"] / out["width_px"], box["h"] / out["height_px"]
        self.large = wide >= LARGE_WIDTH or high >= LARGE_HEIGHT
        self.seen_at, self._near = came, SAME_DEG
        self._news.set()

    @property
    def lost(self) -> bool:
        return now() - self.seen_at > LOST_S

    @property
    def ahead(self) -> bool:
        """The object is where the distance sensor looks."""
        return self.edges[0] <= AHEAD_DEG and self.edges[1] >= -AHEAD_DEG
