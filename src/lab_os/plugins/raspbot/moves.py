"""Exact moves of the Raspbot (issue #657): a turn by degrees, a drive by centimetres.

`Mover.run` drives one move through the shared controller (`RaspbotDesk.press`), so STOP, the
freeze, one controller at a time, Max Speed, the person's Speed slider and the front stop are the
same as for every other drive. During the move it follows the car:
- a turn, and the direction of a drive: the camera's pictures (`sight.Track`);
- forward and back: the front distance sensor;
- between two pictures or readings, and without them: the calibration's times.

A picture comes late, and the car rolls on after a stop. The brain knows both from the calibration,
so it stops that much earlier. It then waits until the car stands still, and says how far the car
really came. One move lasts MOVE_MAX_S at most.

`Mover.turn` is a turn that ends near its goal (issue #705): when the car stands still and the
camera says that a part is missing, the car turns the rest. All its parts together last MOVE_MAX_S
at most. `steer.Steering` holds the direction of a drive.

Before an object, the AI's drive forward becomes slower (issue #706, `slow_near`): the car rolls on
after the front stop, and a fast car came as near as 5 cm. The front stop itself is the same."""

import asyncio
import contextlib
import logging
import math
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from statistics import median

import aiohttp
import numpy as np

from lab_os.permissions import PERMISSIONS
from lab_os.plugins.base import NO_MOTION
from lab_os.plugins.raspbot import driver, sight
from lab_os.plugins.raspbot.calibration import KIND, Numbers
from lab_os.plugins.raspbot.driver import INPUT_STOPPED, RaspbotDesk
from lab_os.plugins.raspbot.steer import Steering
from lab_os.stops import MARKS

log = logging.getLogger(__name__)

MOVE_MAX_S = 5.0  # one AI move (issue #657; 1 s before)
APPROACH_MAX_S = 10.0  # raspbot_approach: straight to the front stop
STEP_S = 0.02  # how often the brain looks whether the move is far enough
FIRST_PICTURE_S = 3.0  # the camera opens when somebody looks
LOOK_S = 0.7  # the camera's servos, until they stand still
OLD_PICTURE_S = 0.7  # an older picture does not hold the direction any more
STILL_S, STILL_MAX_S = 0.35, 2.0  # after the stop, until the car stands still
STILL_DEG, STILL_PART = 0.4, 0.006  # two pictures that differ less: it stands still
READINGS_S = 0.25  # the front distance before and after a move: the readings of this long
SENSOR_S = 0.05  # how old a distance reading is when it comes
SENSOR_MAX_MM = 3000  # a longer distance is not exact
LEAST_S = 0.3  # a move with less time left does not start
TURN_REST_DEG = 4.0  # a turn that misses its goal by more gets another part
TURN_AGAIN = 3  # other parts at most
TURN_PART = 0.6  # the last part gave less than was asked: ask for more, by this much at most
STOOD_CM, STOOD_MM, STOOD_PART = 8.0, 15, 0.005  # nothing changed: the car stood still
SHORT_S = 0.1  # a move that ends this soon after the start's delay never has its full speed
SHORTEST_S = 0.06
SLOW_FROM_MM, SLOW_MM = 1000, 400  # from here on slower, and from here on at the slow speed
SLOW_SPEED = 0.2  # the slow speed of a car with no calibration


def now() -> float:
    return driver.time.monotonic()


@dataclass
class Move:
    """What really happened. Degrees for a turn, else cm; positive in the move's direction."""

    direction: str
    result: str = "done"
    message: str = ""
    amount: float = 0.0
    seen: bool = False  # the camera or the sensor measured it (False: from the times)
    turned_deg: float | None = None  # during a drive: the turn that nobody asked for
    ahead_cm: float | None = None  # during a drive sideways: the move forward
    started: float | None = None  # the first drive command; None: the car did not move
    ended: float = 0.0  # the stop
    drove_s: float = 0.0  # how long the wheels had power
    speed: float = 0.0  # at the end
    slowed: bool = False  # the speed changed during the move
    distance_mm: int | None = None
    samples: list[tuple[float, float]] = field(default_factory=list)  # (when, the amount)
    turns: list[tuple[float, float]] = field(default_factory=list)  # (when, the turn)
    track: sight.Track | None = None


class _Eye:
    """Reads the camera during a move and follows it. Without a picture it stays blind."""

    def __init__(self, stream, track: sight.Track, compute, robot: str) -> None:
        self.stream, self.track, self.compute = stream, track, compute
        self.robot = robot
        self.pictures = 0
        self._news = asyncio.Event()
        self._task: asyncio.Task | None = None

    async def _read(self) -> None:
        try:
            async with contextlib.aclosing(self.stream()) as pictures:
                async for jpeg in pictures:
                    came = now()
                    view = await self.compute(sight.view, jpeg)
                    await self.compute(self.track.add, view, came)
                    self.pictures += 1
                    self._news.set()
        except (LookupError, OSError, TimeoutError, aiohttp.ClientError) as e:
            log.info("%s: no picture for the move: %s", self.robot, e)
        except Exception:  # the move goes on without the pictures
            log.exception("%s: the pictures of the move", self.robot)
        finally:
            self._news.set()

    @property
    def open(self) -> bool:
        return self._task is not None and not self._task.done()

    async def __aenter__(self) -> "_Eye":
        self._task = asyncio.create_task(self._read())
        return self

    async def __aexit__(self, *_exc) -> None:
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task

    async def next(self, timeout: float) -> None:
        """Wait for the next picture, or until there are none."""
        if self.open:
            self._news.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._news.wait(), timeout)


class _Ranger:
    """The front distance readings during a move."""

    def __init__(self, bot) -> None:
        self.bot = bot
        self.readings: list[tuple[float, int]] = []  # (when it came, mm)

    def look(self) -> bool:
        """Keep a new reading."""
        mm, at = self.bot.fresh_distance_mm, self.bot.distance_at
        if mm is None or (self.readings and at <= self.readings[-1][0]):
            return False
        self.readings.append((at, mm))
        return True

    async def still(self) -> float | None:
        """The distance while the car stands still (mm), or None."""
        start, end = now(), now() + READINGS_S
        while now() < end:
            if self.bot.fresh_distance_mm is None:
                return None
            self.look()
            await asyncio.sleep(STEP_S)
        mm = [mm for at, mm in self.readings if at >= start]
        return median(mm) if mm and median(mm) <= SENSOR_MAX_MM else None


class Mover:
    """Drives the car's exact moves. `stream()`: the camera's JPEGs."""

    def __init__(
        self,
        desk: RaspbotDesk,
        stream: Callable[[], AsyncIterator[bytes]],
        may_move: Callable[[], bool],
    ) -> None:
        self.desk, self.stream, self.may_move = desk, stream, may_move
        self.compute = asyncio.to_thread  # the pictures' work (tests do it at once)
        self._looked = False  # this run of the brain has sent the camera somewhere

    def why_not(self, stops: int) -> tuple[str, str] | None:
        """Why the car may not move now: (result, message), or None. `stops`: the car's STOP count
        when the request began."""
        if not self.may_move():
            return "refused", NO_MOTION
        if why := PERMISSIONS.why_ended(self.desk.name):  # issues #653 and #777
            return "stopped", why
        if self.desk.stops != stops or MARKS.ended(self.desk.name):
            return "stopped", "STOP ended the drive."
        if not self.desk.bot.connected:
            return "disconnected", self.desk.status()["message"]
        return None

    async def look(self, owner, pan: float, tilt: float, *, relative: bool = False) -> str:
        """Turn the camera, and wait until it stands still. Returns "" or why not."""
        before = self.desk.looks
        why = await self.desk.look(owner, pan, tilt, relative=relative)
        if not why and (self.desk.looks != before or not self._looked):
            self._looked = True
            if self.desk.bot.camera_port:
                await asyncio.sleep(LOOK_S)
        return why

    async def picture(self) -> sight.View:
        """The camera's view while the car stands still, or an empty view."""
        return await self.compute(sight.view, await self.jpeg())

    async def jpeg(self) -> bytes:
        """A picture that the camera took after this call began, or b""."""
        until = now() + self.desk.calibration.delay_s.mean + 0.1  # a picture from before is old
        with contextlib.suppress(LookupError, OSError, TimeoutError, aiohttp.ClientError):
            async with asyncio.timeout(5), contextlib.aclosing(self.stream()) as pictures:
                async for jpeg in pictures:
                    if now() >= until:
                        return jpeg
        return b""

    async def run(
        self,
        direction: str,
        stops: int,
        *,
        target: float | None = None,
        seconds: float | None = None,
        speed: float | None = None,
        limit_s: float = MOVE_MAX_S,
        hold: bool = True,
        owner=None,
        enough: Callable[[], bool] = lambda: False,
        guide=None,
        slow_near: bool = False,
    ) -> Move:
        """One move in a direction of `driver.DIRECTIONS`, until `target` (degrees or cm), for
        `seconds`, or until `enough()`, `limit_s` or the front stop. `hold`: keep the direction
        with the camera. `guide`: an object to drive to (`follow.Follower`): it steers, and the
        move ends ("lost") when the camera does not see it any more. `slow_near`: a drive forward
        becomes slower before an object. Never raises for a refusal:
        `Move.result` says it."""
        owner = owner or object()
        move = Move(direction)
        if why := self.why_not(stops):
            move.result, move.message = why
            return move
        if message := await self.look(owner, 0, 0):  # straight ahead
            move.result, move.message = "refused", message
            return move
        cal, kind = self.desk.calibration, KIND[direction]
        move.track = sight.Track(kind, cal.focal)
        ranger = _Ranger(self.desk.bot)
        async with _Eye(self.stream, move.track, self.compute, self.desk.name) as eye:
            until = now() + FIRST_PICTURE_S
            while eye.open and not eye.pictures and now() < until and not self.why_not(stops):
                await eye.next(0.2)
            before = None if kind == "turn" else await ranger.still()
            course = _Course(self.desk, move, ranger, before, guide, slow_near)
            try:
                await self._drive(
                    course, stops, owner, target, seconds, speed, limit_s, hold, enough
                )
            finally:
                await self.desk.release(owner)
                move.ended, move.speed = now(), self.desk.speed
                if move.started is not None:
                    move.drove_s = move.ended - move.started
            if move.started is not None:
                await self._settle(move, eye)
                course.end(None if kind == "turn" else await ranger.still(), target)
        if self.desk.stops != stops or MARKS.ended(self.desk.name):
            move.result, move.message = "stopped", "STOP ended the drive."
        move.distance_mm = self.desk.bot.fresh_distance_mm
        return move

    async def turn(
        self,
        direction: str,
        stops: int,
        *,
        target: float,
        speed: float | None = None,
        limit_s: float = MOVE_MAX_S,
        owner=None,
    ) -> Move:
        """Turn on the spot by `target` degrees, and then the rest that the camera says is missing
        (or too much). Returns all its parts as one move."""
        how = {"speed": speed, "owner": owner}
        turn = last = await self.run(direction, stops, target=target, limit_s=limit_s, **how)
        asked = target
        for _ in range(TURN_AGAIN):
            rest = target - turn.amount
            if turn.result != "done" or not last.seen or abs(rest) <= TURN_REST_DEG:
                break
            if last.amount < asked / 5 and asked > 15:
                break  # the car is stuck
            if limit_s - turn.drove_s < LEAST_S:
                turn.result = "time_limit"
                break
            asked = abs(rest) / min(1.0, max(TURN_PART, last.amount / asked))
            way = direction if rest > 0 else {"left": "right", "right": "left"}[direction]
            last = await self.run(way, stops, target=asked, limit_s=limit_s - turn.drove_s, **how)
            turn.result, turn.message = last.result, last.message
            turn.distance_mm = last.distance_mm
            if last.started is not None:
                turn.amount += last.amount if way == direction else -last.amount
                turn.drove_s += last.drove_s
                turn.seen = turn.seen and last.seen
                turn.slowed = turn.slowed or last.slowed
                turn.ended, turn.speed, turn.track = last.ended, last.speed, last.track
        return turn

    async def _drive(
        self, course, stops, owner, target, seconds, speed, limit_s, hold, enough
    ) -> None:
        desk, move, guide = self.desk, course.move, course.guide
        pressed, steer, first_speed = -math.inf, 0.0, None
        while True:
            if why := self.why_not(stops):
                move.result, move.message = why
                return
            if move.started is not None:
                if desk.driver is not owner:
                    move.result, move.message = "stopped", "STOP ended the drive."
                    return
                if desk.bot.drive_stop:
                    move.result = desk.bot.drive_stop
                    return
            if move.direction == "forward":
                mm, limit = desk.bot.fresh_distance_mm, desk.bot.obstacle_stop_mm
                if limit is not None and mm is not None and mm <= limit:
                    move.result = "obstacle"
                    return
            if guide is not None and guide.lost:
                move.result = "lost"
                return
            at = now()
            course.slow_down()
            if move.started is not None:
                if not desk.moving:
                    move.result, move.message = "stopped", INPUT_STOPPED
                    return
                course.look(at)
                if course.far_enough(at, target) or enough():
                    return
                if seconds is not None and at - move.started >= seconds:
                    return
                if at - move.started >= limit_s:
                    move.result = "time_limit"
                    return
            new = course.steer(at) if hold else 0.0
            if at - pressed >= desk.TICK_S or abs(new - steer) > 0.01:
                steer = new
                message = await desk.press(
                    owner, move.direction, ai=True, speed=speed, steer=steer, most=course.most
                )
                if message:
                    move.result, move.message = "refused", message
                    return
                pressed = now()
                course.pressed(pressed, steer)
                if move.started is None:
                    move.started, first_speed = pressed, desk.speed
                move.slowed = move.slowed or desk.speed != first_speed
            end = math.inf if move.started is None else move.started + min(seconds or 99, limit_s)
            await asyncio.sleep(max(0.001, min(STEP_S, end - now())))

    async def _settle(self, move: Move, eye: _Eye) -> None:
        """Wait until the car stands still, and the camera has shown it."""
        if KIND[move.direction] == "turn" and not eye.pictures:
            return  # nothing here can measure it
        await asyncio.sleep(STILL_S)
        shown = move.ended + self.desk.calibration.delay_s.mean + STILL_S
        until = move.ended + STILL_MAX_S
        while eye.open and now() < until:
            if len(move.track.samples) > 1:
                (_, turn, side, _), (at, turn2, side2, _) = move.track.samples[-2:]
                still = abs(turn - turn2) < STILL_DEG and abs(side - side2) < STILL_PART
                if at >= shown and still:
                    return
            elif not move.track.samples and now() >= shown:
                return  # pictures that do not help
            await eye.next(0.2)


class _Course:
    """How far one move has come: the calibration's times, put right by the pictures and the front
    distance."""

    def __init__(
        self,
        desk: RaspbotDesk,
        move: Move,
        ranger: _Ranger,
        before: float | None,
        guide=None,
        slow_near: bool = False,
    ) -> None:
        self.guide, self.slow_near = guide, slow_near
        self.most = 1.0  # not faster than this now
        self.desk, self.move, self.ranger, self.before = desk, move, ranger, before
        self.cal, self.kind = desk.calibration, KIND[move.direction]
        self.sign = -1 if move.direction in ("left", "back", "strafe-left") else 1
        self.at: list[float] = []  # the times' own way: (when, how far)
        self.way: list[float] = []
        self._used = 0  # the track's samples that are in the move
        self.steering = Steering(self.cal.at(move.direction, desk.speed).start_s)

    def _seen(self, sample: tuple[float, float, float, float]) -> float | None:
        """The amount that a picture shows, or None (forward and back have the sensor)."""
        if self.kind == "turn":
            return self.sign * sample[1] * self.cal.turn_factor
        if self.kind == "side" and self.before is not None:
            return self.sign * sample[2] * self.before / 10
        return None

    @property
    def speed(self) -> float:
        """How fast the car drives now: the Speed slider, or slower before an object."""
        return min(self.desk.speed, self.most)

    def slow_down(self) -> None:
        """Before an object, the car becomes slower: by the front distance, and at once when the
        camera sees the object large (the sensor looks between a chair's legs)."""
        mm = self.desk.bot.fresh_distance_mm
        if not self.slow_near or self.move.direction != "forward" or mm is None:
            return
        slow = self.cal.reliable("forward") or SLOW_SPEED
        part = (mm - SLOW_MM) / (SLOW_FROM_MM - SLOW_MM)
        if self.guide is not None and self.guide.large:
            part = 0.0
        self.most = slow + (1 - slow) * max(0.0, min(part, 1.0))

    def look(self, at: float) -> None:
        """Go on by the times, and take the new pictures and readings."""
        numbers = self.cal.at(self.move.direction, self.speed)
        last = self.at[-1] if self.at else self.move.started
        rolling = max(0.0, at - max(last, self.move.started + numbers.start_s))
        self.at.append(at)
        self.way.append((self.way[-1] if self.way else 0.0) + rolling * numbers.rate)
        self.read()

    def read(self) -> None:
        delay = self.cal.delay_s.mean
        samples = list(self.move.track.samples)
        for sample in samples[self._used :]:
            when = sample[0] - delay
            self.move.turns.append((when, sample[1]))
            if (amount := self._seen(sample)) is not None:
                self.move.samples.append((when, amount))
        self._used = len(samples)
        if self.ranger.look() and self.kind == "drive" and self.before is not None:
            when, mm = self.ranger.readings[-1]
            amount = self.sign * (self.before - mm) / 10
            if abs(amount - self.now(when)) <= 10 + 0.5 * self.now(when):  # else another thing
                self.move.samples.append((when - SENSOR_S, amount))

    def _times(self, at: float) -> float:
        return float(np.interp(at, self.at, self.way)) if self.at else 0.0

    def now(self, at: float) -> float:
        """How far the car is at this time."""
        way = self._times(at)
        if self.move.started is None or not self.move.samples:
            return way
        when, amount = self.move.samples[-1]
        if when <= self.move.started:
            return way
        then = self._times(when)
        sure = then > (15 if self.kind == "turn" else 6)
        faster = min(1.6, max(0.6, amount / then)) if sure else 1.0
        return amount + faster * (way - then)

    def _short(self, at: float, numbers: Numbers) -> float | None:
        """How far a move comes that stops now, when it is too short for full speed and pictures;
        else None. The delay at the start and the roll at the end belong together."""
        since = at - self.move.started - numbers.start_s
        return numbers.rate * since + numbers.roll if since < SHORT_S else None

    def far_enough(self, at: float, target: float | None) -> bool:
        if target is None:
            return False
        numbers = self.cal.at(self.move.direction, self.speed)
        if (short := self._short(at, numbers)) is not None:
            return at - self.move.started >= SHORTEST_S and short >= target
        return self.now(at) + numbers.roll >= target

    def steer(self, at: float) -> float:
        """What brings the car back to its direction, or to the object: how much more power the left
        wheels get than the right ones (`RaspbotDesk.press`)."""
        turns, delay = self.move.turns, self.cal.delay_s.mean
        if self.kind == "turn":
            return 0.0
        drift = self.steering.drift(*turns[-1]) if turns else 0.0
        if self.guide is not None:
            rate = self.steering.rate(at, self.guide.seen_at - delay, self.guide.deg, drift)
        elif not turns:
            return 0.0
        elif at - turns[-1][0] > OLD_PICTURE_S + delay:
            rate = -drift
        else:
            when, turn = turns[-1]
            rate = self.steering.rate(at, when, -turn, drift)
        low, high = self.desk.steer_room(self.move.direction, self.speed)
        return max(low, min(rate / self._response(), high))

    def pressed(self, at: float, steer: float) -> None:
        """A drive command was sent."""
        self.steering.ask(at, steer * self._response())

    def _response(self) -> float:
        """The degrees for each second that a `steer` of 1 gives."""
        if self.kind != "side":
            return self.cal.drive_turn
        speed = max(self.desk.speed, 0.01)
        return max(20.0, self.cal.at("right", speed).rate) / (2 * driver.TURN * speed)

    def end(self, after: float | None, target: float | None) -> None:
        """The car stands still: what the move was."""
        move, cal = self.move, self.cal
        self.read()
        self.at.append(move.ended)
        self.way.append(self.way[-1] if self.way else 0.0)
        numbers = cal.at(move.direction, min(move.speed, self.most))
        short = self._short(move.ended, numbers)
        move.amount = self.now(move.ended) + numbers.roll if short is None else max(0.0, short)
        shown = [s for s in move.track.samples if s[0] >= move.ended + cal.delay_s.mean]
        if shown:
            _, turn, _, ahead = shown[-1]
            move.turned_deg = None if self.kind == "turn" else turn
            if self.before is not None and self.kind == "side":
                move.ahead_cm = ahead * self.before / 10
            if (amount := self._seen(shown[-1])) is not None:
                move.amount, move.seen = amount, True
            if self.kind == "drive" and self._stood(shown[-1], after):
                move.amount, move.seen = 0.0, True
                return
        if self.kind == "drive" and self.before is not None and after is not None:
            amount = self.sign * (self.before - after) / 10
            # a plausible change; another one means that the sensor sees another thing now
            straight = target is None and self.guide is None
            if straight or abs(amount - move.amount) <= 8 + 0.4 * abs(move.amount):
                move.amount, move.seen = amount, True

    def _stood(self, sample: tuple[float, float, float, float], after: float | None) -> bool:
        """By the times the car moved, but the camera and the sensor saw no change: the car is
        stuck."""
        _, turn, _, ahead = sample
        if self.move.amount < STOOD_CM or abs(turn) > 1 or abs(ahead) > STOOD_PART:
            return False
        return self.before is None or after is None or abs(self.before - after) < STOOD_MM
