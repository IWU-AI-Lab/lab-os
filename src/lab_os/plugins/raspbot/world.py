"""A fake Raspbot in a simple room (issue #657): tests and the test mode drive it. Its four walls
have patterns, its camera sees them in perspective, and its motors are not exact: each wheel has its
own strength, the car starts late, rolls on after a stop, and no two moves are the same. Its camera
picture comes late too, as the real one. Plain 2D physics: good enough to test the calibration."""

import asyncio
import math
from bisect import bisect_left
from collections.abc import AsyncIterator
from dataclasses import dataclass

import numpy as np

from lab_os.plugins.raspbot import driver
from lab_os.plugins.raspbot.driver import OBSTACLE_STOP_MM, STOPPED_WHEELS, FakeRaspbot

STEP_S = 0.01
KEEP_S = 2.0  # how long it remembers where it was (for the late camera)
CATCH_UP_S = 5.0  # after a long time with no look at the room, only this much is played
CM_PER_PX = 0.5  # the walls' pictures
WALL_UP_CM, WALL_DOWN_CM = 220, 12  # above and below the camera


@dataclass(frozen=True)
class Thing:
    """Something that stands on the floor of the room, as a round post of one colour."""

    x: float
    y: float
    radius: float = 15.0
    up_cm: float = 40.0  # above the camera
    rgb: tuple[int, int, int] = (200, 30, 30)

    def hits(self, x: float, y: float, angles: np.ndarray) -> np.ndarray:
        """How far it is in each direction (inf: not there)."""
        dx, dy = self.x - x, self.y - y
        along = dx * np.sin(angles) + dy * np.cos(angles)
        off = dx * np.cos(angles) - dy * np.sin(angles)
        half = np.sqrt(np.maximum(0, self.radius**2 - off**2))
        return np.where((np.abs(off) < self.radius) & (along > 0), along - half, np.inf)


def _wall(rng: np.random.Generator, width_cm: float) -> np.ndarray:
    """One wall with things on it."""
    import cv2

    w, h = round(width_cm / CM_PER_PX), round((WALL_UP_CM + WALL_DOWN_CM) / CM_PER_PX)
    wall = np.full((h, w), 150, np.uint8)
    for _ in range(round(width_cm * 2.5)):
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        a, b = (int(n) for n in rng.integers(6, 60, 2))
        cv2.rectangle(wall, (x, y), (x + a, y + b), int(rng.integers(10, 245)), -1)
    return cv2.GaussianBlur(wall, (0, 0), 1.0)


class Room:
    """The car in its room: where it is, how it moves and what its camera sees. Centimetres, and
    degrees to the right."""

    def __init__(
        self,
        *,
        gains: tuple[float, ...] = (1.0, 0.97, 0.93, 0.96),  # each wheel's strength
        dead: float = 0.07,  # the wheel power that does not move the car yet
        cm_s: float = 75.0,  # the speed for each wheel power above it
        slip: float = 0.8,  # sideways, the wheels slip
        arm_cm: float = 13.0,  # how far the wheels are from the middle, for a turn
        start_s: float = 0.08,
        roll_s: float = 0.09,
        camera_s: float = 0.22,
        focal: float = 0.9,
        noise: float = 0.02,
        size: tuple[int, int] = (640, 480),
        wall_cm: float = 150.0,
        plain: bool = False,  # empty walls: the pictures do not help
        seed: int = 1,
        things: tuple[Thing, ...] = (),
    ) -> None:
        self.things = list(things)
        self.held = False  # the wheels turn, and the car does not move
        self.rng = np.random.default_rng(seed)
        self.gains, self.dead, self.cm_s, self.slip = np.array(gains), dead, cm_s, slip
        self.arm_cm, self.start_s, self.roll_s, self.noise = arm_cm, start_s, roll_s, noise
        self.camera_s, self.focal, self.size, self.plain = camera_s, focal, size, plain
        self.now = driver.time.monotonic()
        self.x = self.y = self.turn = 0.0  # it starts in the middle and looks at the front wall
        self.speed = np.zeros(3)  # forward, to the right (cm/s), turn (degrees/s)
        self.wheels = np.zeros(4)
        self.luck = np.ones(4)  # this move's own small differences
        self.next: list[tuple[float, np.ndarray]] = []
        self.pan = self.tilt = self.want_pan = self.want_tilt = 0.0
        front = wall_cm + 9  # the distance sensor is 9 cm in front of the middle
        self.walls = (front, 190.0, -210.0, -180.0)  # front (y), right (x), back, left
        self.past: list[tuple[float, ...]] = [(self.now, 0.0, 0.0, 0.0, 0.0, 0.0)]
        widths = (370, front + 210, 370, front + 210)
        parts = [_wall(self.rng, w) for w in widths]
        self.texture = np.hstack(parts)
        self.offset = np.cumsum([0] + [p.shape[1] for p in parts[:-1]])

    def command(self, wheels: tuple[float, ...]) -> None:
        self.step()
        power = np.array(wheels, float)
        if power.any():
            self.next.append((self.now + self.start_s, power))
        else:  # a stop is fast, and nothing that came before it counts
            self.next = [(self.now + 0.02, power)]

    def step(self) -> None:
        """Move on to the time that it is now."""
        end = driver.time.monotonic()
        self.now = max(self.now, end - CATCH_UP_S)
        while self.now + STEP_S <= end:
            self.now += STEP_S
            while self.next and self.next[0][0] <= self.now:
                wheels = self.next.pop(0)[1]
                if wheels.any() and not self.wheels.any():
                    self.luck = 1 + self.rng.normal(0, self.noise, 4)
                self.wheels = wheels
            self._move()
            self.past.append((self.now, self.x, self.y, self.turn, self.pan, self.tilt))
        if self.past[0][0] < self.now - 2 * KEEP_S:
            self.past = self.past[bisect_left(self.past, (self.now - KEEP_S,)) :] or self.past[-1:]

    def _move(self) -> None:
        power = self.wheels * self.gains * self.luck
        fl, rl, fr, rr = np.sign(power) * np.maximum(0, np.abs(power) - self.dead) * self.cm_s
        want = (
            (fl + rl + fr + rr) / 4,
            (fl - rl - fr + rr) / 4 * self.slip,
            math.degrees((fl + rl - fr - rr) / 4 / self.arm_cm),
        )
        self.speed += (np.array(want) - self.speed) * min(1, STEP_S / self.roll_s)
        if self.held:
            self.speed[:] = 0
        ahead, right, turn = (float(s) * STEP_S for s in self.speed)
        a = math.radians(self.turn)
        self.x += ahead * math.sin(a) + right * math.cos(a)
        self.y += ahead * math.cos(a) - right * math.sin(a)
        self.turn += turn
        most = 400 * STEP_S
        self.pan += max(-most, min(self.want_pan - self.pan, most))
        self.tilt += max(-most, min(self.want_tilt - self.tilt, most))

    def _hits(self, x: float, y: float, angles: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """For each direction (radians from the front wall): how far the wall is, and its column in
        the walls' picture."""
        front, right, back, left = self.walls
        sx, cy = np.sin(angles), np.cos(angles)
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            far = np.stack([(front - y) / cy, (right - x) / sx, (back - y) / cy, (left - x) / sx])
        far = np.where((far > 0) & np.isfinite(far), far, np.inf)
        wall = np.argmin(far, axis=0)
        near = np.min(far, axis=0)
        hx, hy = x + near * sx, y + near * cy
        along = np.choose(wall, [hx - left, front - hy, right - hx, hy - back])
        return near, along / CM_PER_PX + self.offset[wall]

    def distance_mm(self) -> int:
        """The front distance sensor."""
        self.step()
        a = math.radians(self.turn)
        x, y = self.x + 9 * math.sin(a), self.y + 9 * math.cos(a)
        beam = np.radians(np.array([-6.0, -3.0, 0.0, 3.0, 6.0]))  # for the things only
        near = float(self._hits(x, y, np.array([a]))[0][0])
        near = min([near, *(float(t.hits(x, y, a + beam).min()) for t in self.things)])
        return max(20, round(near * 10 + self.rng.normal(0, 2)))

    def picture(self) -> bytes:
        """The camera's newest picture: the room as it was `camera_s` ago."""
        import cv2

        self.step()
        at = bisect_left(self.past, (self.now - self.camera_s,))
        _, x, y, turn, pan, tilt = self.past[min(at, len(self.past) - 1)]
        w, h = self.size
        f = self.focal * w
        a = math.radians(turn)
        bend = np.arctan((np.arange(w) - (w - 1) / 2) / f)
        v = (np.arange(h) - (h - 1) / 2) / f - math.tan(math.radians(tilt))
        eye = x + 6 * math.sin(a), y + 6 * math.cos(a)
        angles = a - math.radians(pan) + bend
        near, column = self._hits(*eye, angles)
        rows = (v[:, None] * (near * np.cos(bend))[None, :] + WALL_UP_CM) / CM_PER_PX
        if self.plain:
            image = np.full((h, w), 120, np.uint8)
        else:
            columns = np.broadcast_to(column, rows.shape).astype(np.float32)
            image = cv2.remap(
                self.texture,
                columns,
                rows.astype(np.float32),
                cv2.INTER_LINEAR,
                borderValue=90,  # the floor and the ceiling
            )
            image = cv2.add(image, self.rng.integers(0, 7, image.shape, np.uint8))
        if self.things:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
            nearest = near
            far = [(t, t.hits(*eye, angles)) for t in self.things]
            for t, d in sorted(far, key=lambda f: -f[1].min()):
                seen = d < nearest
                rows = v[:, None] * (np.where(seen, d, 1) * np.cos(bend))[None, :]
                image[seen[None, :] & (rows > -t.up_cm) & (rows < WALL_DOWN_CM)] = t.rgb[::-1]
        return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()


class RoomRaspbot(FakeRaspbot):
    """The fake Raspbot in a room: it has a camera picture, a front distance, and the program's own
    two stops (20 cm in front, and no command for 0.5 s)."""

    host = "fake-room"
    PICTURE_S = 0.1

    def __init__(self, name: str = "fake-raspbot", room: Room | None = None) -> None:
        super().__init__(name=name, camera_port=1)
        self.room = room or Room()
        self.drive_stop = ""
        self._last, self._forward, self._ai = 0.0, False, False  # the last drive command
        self._read, self._read_at = 0, -math.inf

    @property
    def is_fake(self) -> bool:
        return True

    def _check(self) -> None:
        """The program's own checks, and the sensor (10 times a second)."""
        now = driver.time.monotonic()
        if now - self._read_at >= driver.DIAGNOSTICS_S:
            self._read, self._read_at = self.room.distance_mm(), now
        if self._last and now - self._last > driver.WATCHDOG_S:
            self._end("input_timeout")
        elif self._last and self._forward and self._read <= OBSTACLE_STOP_MM:
            self._end("obstacle")

    def _end(self, why: str) -> None:
        self.room.command(STOPPED_WHEELS)
        self.drive_stop = why if self._ai else ""
        self._last = 0.0

    @property
    def fresh_distance_mm(self) -> int | None:
        if not self.connected:
            return None
        self._check()
        return self._read

    @property
    def distance_at(self) -> float:
        self._check()
        return self._read_at

    async def drive(self, wheels: tuple[float, ...], *, require_clear: bool = False) -> None:
        await super().drive(wheels, require_clear=require_clear)
        if require_clear and self.drive_stop:
            return
        # as the program on the car sees it (lab_os_raspbot.py, SPEED_CAP)
        forward = math.fsum(wheels) > 0 or sum(round(w * 120) for w in wheels) > 0
        self._ai, self._forward = require_clear, forward
        self._last = driver.time.monotonic()
        if self._forward and self.room.distance_mm() <= OBSTACLE_STOP_MM:
            self._end("obstacle")
        else:
            self.room.command(wheels)

    async def stop(self) -> None:
        await super().stop()
        self._end("")
        self.drive_stop = ""

    async def look(self, pan: float, tilt: float) -> None:
        await super().look(pan, tilt)
        self.room.step()
        self.room.want_pan, self.room.want_tilt = pan, tilt

    async def run(self) -> None:
        """The program on the car checks by itself, also when nobody looks."""
        while True:
            self._check()
            await asyncio.sleep(0.05)

    async def pictures(self, _url: str = "") -> AsyncIterator[bytes]:
        """The camera's stream (as page.mjpeg_frames gives the real one)."""
        while self.connected:
            yield self.room.picture()
            await asyncio.sleep(self.PICTURE_S)
