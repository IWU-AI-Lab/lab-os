"""The Raspbot measures itself (issue #657): the Calibration panel of the Raspbot Control page.

The car stands about 1.5 m in front of a flat wall with things on it. It measures, at least REPEATS
times each:
1. the camera: turned by known angles (its angle of view), and how late its picture is;
2. the lowest speed that moves the car in each direction;
3. turns at several speeds, and full turns: the first picture must come back after 360°;
4. how much the car turns during a drive at 3 speeds, for the gap between the left and the right
   wheels (`calibration.Straight`);
5. drives at several speeds (the front distance sensor), and drives sideways (the camera);
6. a test: turns of 90° and drives of 50 cm, as the AI does them.
The turns and drives are kept before the drives sideways, which come last: the car has no sensor at
its sides. A car that turns too much sideways does not do them.

"Straight only" (issue #705) does only number 4, at the same speeds, in 3 to 5 minutes. It keeps all
other numbers.

Every move goes through `Mover`, so the safety rules are the same as for the AI: STOP, the freeze,
Max Speed, the Speed slider, the front stop, May drive and the venue's rule. While it runs, nobody
else drives (`RaspbotDesk.reserved`). A calibration that ends before that is not kept."""

import asyncio
import contextlib
import copy
import logging
import math
import time
from collections.abc import AsyncIterator, Callable
from statistics import fmean, median

import aiohttp
import numpy as np

from lab_os.asker import AI_TOOL
from lab_os.plugins.base import NO_MOTION
from lab_os.plugins.raspbot import sight
from lab_os.plugins.raspbot.calibration import (
    DRIVES,
    GAP_PART,
    KIND,
    SIDES,
    TURNS,
    Calibration,
    Level,
    Spread,
    Straight,
    save,
    wheel_factors,
)
from lab_os.plugins.raspbot.driver import INPUT_STOPPED, NO_READING, TURN, RaspbotDesk, percent
from lab_os.plugins.raspbot.moves import Move, Mover, now
from lab_os.speeds import LIMITS

log = logging.getLogger(__name__)

REPEATS = 5
TRIES = 8  # a measurement that fails now and then gets this many tries for its REPEATS
WALL_MM = (1100, 2200)  # where the wall may be at the start
NEAR_MM = 500  # a drive to the wall ends here
BEHIND_MM = 60  # a drive back ends this far behind the start
TRY_BEHIND_MM = 250  # and this far while it looks for the lowest speed
STRAIGHT_DEG_S = 2.0  # a car that turns less during a drive is straight
STRAIGHT_FROM = 0.2  # the slowest speed for a straight drive, if the car moves at it
STRAIGHT_TRIES, ONLY_TRIES = 3, 2  # corrections at one speed: the full calibration, Straight only
ONLY_REPEATS = 3  # drives there and back for each one in Straight only
STRAIGHT_PART = 0.1  # and one that goes less forward during a drive sideways
TRIM_MAX = 0.1  # the first correction of the wheels
MIN_CORNERS = 60  # in the first picture
PANS = (8, 10, 6, 9, 7, 10, 8, 6)  # the camera's angles to each side
FIRST_SPEED, SPEED_STEP = 0.10, 0.05
TRY_S = 0.7
MOVES = {"turn": 6.0, "drive": 1.8, "side": 1.5}  # in TRY_S: degrees or cm. Less is no real move
TURN_S, SIDE_S = 1.6, 1.4
DRIVE_CM, SIDE_CM = 60.0, 40.0
MOVE_TRIES = 3  # a move that a missing distance or a late brain stopped gets this many
SENSOR_WAIT_S = 5.0  # how long the calibration waits until the distance is back
STEADY_S = 0.3  # after the start, the car has its full speed
SIDE_DEG_S = 6.0  # a car that turns more during a drive sideways does not do it
WORST_SIDE = 0.2  # a larger spread: sideways is not exact enough
STEPS = (
    "The camera",
    "The lowest speed for a turn",
    "Turns",
    "Full turns",
    "The lowest speed for a drive",
    "Straight or not",
    "Drives",
    "The test",
    "Sideways",
    "Drives sideways",
)
STRAIGHT_STEPS = (
    "Straight at a low speed",
    "Straight at a middle speed",
    "Straight at Max Speed",
)
NO_CALIBRATION = "Straight only needs a full calibration first. Press Start."
NO_SIGHT = (
    "The camera cannot follow the car. Switch on the light, and put the car in front of a wall "
    "that has things on it. If that does not help, set a lower Max Speed, then start again."
)
NO_DISTANCE = (
    "The distance sensor lost the wall. Put the car straight in front of a flat wall, then start "
    "again."
)
TOO_LATE = (
    "The brain's computer was too slow, and the car stopped 3 times. Close the other programs on "
    "it, then start again."
)
KEEPS = "The car keeps the numbers that it had."
KEEPS_NEW = "The car keeps the new numbers for turns and drives. The AI does not drive sideways."


class Ended(Exception):
    """The calibration cannot go on: the message says why."""


def steady(move: Move, points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """The line through the points while the car had its full speed: (for each second, at 0)."""
    use = [p for p in points if move.started + STEADY_S <= p[0] <= move.ended]
    if len(use) < 4 or use[-1][0] - use[0][0] < 0.35:
        return None
    at = np.array([p[0] for p in use])
    slope, base = np.polyfit(at - move.started, [p[1] for p in use], 1)
    return float(slope), float(base)


def numbers(move: Move) -> tuple[float, float, float] | None:
    """One move's (amount for each second, delay at the start, roll after the stop), or None."""
    line = steady(move, move.samples) if move.seen and not move.slowed else None
    if line is None or line[0] <= 0:
        return None
    rate, base = line
    roll = move.amount - (rate * (move.ended - move.started) + base)
    return rate, min(1.0, max(0.0, -base / rate)), max(0.0, roll)


def level_of(speed: float, moves: list[Move]) -> Level:
    """What these moves at one speed say."""
    rate, start, roll = zip(*(numbers(m) for m in moves), strict=True)
    return Level(speed, Spread.of(list(rate)), Spread.of(list(start)), Spread.of(list(roll)))


def correct(tries: list[tuple[float, float]], response: float) -> float:
    """The next correction of the wheels. `tries`: (the correction, the error that it gave).
    `response`: how much error a correction takes away, as far as the turns say. After two tries,
    the car itself says it."""
    used, error = tries[-1]
    if len(tries) > 1:
        before, old = tries[-2]
        if abs(used - before) > 1e-6 and (old - error) / (used - before) > response / 4:
            response = (old - error) / (used - before)
    step = error / response
    return used + max(-TRIM_MAX, min(step, TRIM_MAX))


class Calibrator:
    """Runs one calibration at a time, for the page that started it."""

    def __init__(
        self,
        desk: RaspbotDesk,
        stream: Callable[[], AsyncIterator[bytes]],
        may_move: Callable[[], bool],
    ) -> None:
        self.desk, self.may_move = desk, may_move
        self.mover = Mover(desk, stream, may_move)
        self.page = None  # the page that started it
        self.message = ""
        self.step, self.steps = 0, STEPS
        self._task: asyncio.Task | None = None
        self._why = ""  # why the page ended it
        self._kept = self._old = desk.calibration  # what the car keeps if this does not end well

    # ---- the page ----

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def status(self) -> dict:
        """For the Calibration panel."""
        desk, cal = self.desk, self._kept if self.running else self.desk.calibration
        top = min((cal.top(d) for d in (*TURNS, *DRIVES)), default=0)
        above = cal.measured and desk.limit > top + 0.005
        return {
            "running": self.running,
            "step": self.steps[self.step] if self.running else "",
            "part": self.step + 1 if self.running else 0,
            "parts": len(self.steps),
            "message": self.message,
            "date": cal.date,
            "lines": cal.words(),
            "above": (
                f"Max Speed is above the measured {percent(top)} %. At a higher speed, the AI's "
                "numbers are estimates. Start the calibration again."
                if above
                else ""
            ),
        }

    def start(self, page, straight: bool = False) -> str:
        """Start, for a page that may drive. `straight`: Straight only. Returns "" or why not."""
        desk = self.desk
        if self.running:
            return "The calibration runs already."
        if not self.may_move():
            return NO_MOTION
        if not desk.bot.connected:
            return desk.status()["message"]
        if desk.driver is not None:
            return "Another page has control."
        if not desk.bot.camera_port:
            return "The calibration needs the Raspbot's camera."
        if not desk.bot.mecanum or desk.bot.obstacle_stop_mm is None:
            return "Deploy the current Raspbot program before the calibration."
        if straight and not desk.calibration.measured:
            return NO_CALIBRATION
        self.page, self.message, self.step, self._why = page, "", 0, ""
        self.steps = STRAIGHT_STEPS if straight else STEPS
        self._kept = self._old = desk.calibration
        self.owner = desk.reserved = object()
        self.stops = desk.stops
        self._task = asyncio.create_task(self._run(straight))
        log.info("%s: the calibration starts%s", desk.name, " (Straight only)" if straight else "")
        return ""

    async def end(self, page=None, why: str = "") -> None:
        """End it: the page that started it closed or may not drive any more (`page`), or the brain
        stops. The car stops at once."""
        if self.running and (page is None or page is self.page):
            self._why = why
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def _run(self, straight: bool) -> None:
        desk = self.desk
        AI_TOOL.set("calibration")  # its speed is not the speed of the assistant
        speed, limit = desk.speed, desk.person_limit
        started = now()
        desk.start_ai_task()  # up to Max Speed, until a person lowers the slider
        try:
            if straight:
                self._save(await self._measure_straight())
                self.message = "Straight only is complete."
            else:
                self._keep(await self._measure())
                self.message = "The calibration is complete."
        except Ended as e:
            self.message = f"{e} {self._keeps()}"
        except asyncio.CancelledError:
            self.message = f"{self._why or 'The calibration ended.'} {self._keeps()}"
            raise
        except OSError as e:
            self.message = f"The brain cannot save the calibration: {e}. {self._keeps()}"
        except Exception:
            log.exception("%s: the calibration", desk.name)
            self.message = f"The calibration failed. The brain's log says why. {self._keeps()}"
        finally:
            desk.calibration = self._kept
            if desk.reserved is self.owner:
                desk.reserved = None
            desk._ai_tools.discard(AI_TOOL.get())
            if desk.person_limit is None:  # no person moved the slider since
                desk.person_limit = limit
                desk._change_speed(min(speed, desk.limit))
            log.info("%s: calibration, %.0f s: %s", desk.name, now() - started, self.message)

    def _keep(self, cal: Calibration) -> None:
        """Save it: the car uses a copy, so a later step cannot change it."""
        cal.date = time.strftime("%Y-%m-%d %H:%M")
        self._save(cal)

    def _save(self, cal: Calibration) -> None:
        save(self.desk.bot.name, cal)
        self._kept = copy.deepcopy(cal)

    def _keeps(self) -> str:
        return KEEPS if self._kept is self._old else KEEPS_NEW

    # ---- the measurement ----

    async def _measure(self) -> Calibration:
        desk = self.desk
        self.cal = desk.calibration = Calibration()  # the moves use what is measured so far
        self.speeds: dict[str, float] = {}  # for the moves between the measurements
        self.trim = [0.0, 0.0, 0.0]  # how much stronger wheels are (wheel_factors)
        await self._wall()
        await self._camera()
        await self._first_picture()

        self._at("The lowest speed for a turn")
        low = await self._lowest(TURNS)
        if len(low) < 2:
            raise Ended(self._too_slow("turn"))
        self._at("Turns")
        await self._levels(TURNS, low)
        self._at("Full turns")
        await self._circles()

        self._at("The lowest speed for a drive")
        low = await self._lowest(DRIVES)
        if len(low) < 2:
            raise Ended(self._too_slow("drive forward and back"))
        self._at("Straight or not")
        await self._straight()
        self._at("Drives")
        await self._levels(DRIVES, low)
        self._at("The test")
        await self._test(TURNS, 90.0, "Turn 90° {}", ("left", "right"))
        await self._test(DRIVES, 50.0, "Drive 50 cm {}", ("forward", "back"))
        self.cal.no_side = "The calibration ended before it. The AI does not drive sideways."
        self._keep(self.cal)
        self.cal.no_side = ""
        self._at("Sideways")
        low_side = await self._lowest(SIDES)
        if len(low_side) < 2:
            self.cal.no_side = self._too_slow("drive sideways")
        else:
            await self._straight_sideways(low_side)
        if not self.cal.no_side:
            self._at("Drives sideways")
            await self._side_levels(low_side)
            if all(self.cal.levels.get(d) for d in SIDES):
                await self._test(SIDES, 30.0, "Drive 30 cm sideways {}", ("left", "right"))
        return self.cal

    async def _measure_straight(self) -> Calibration:
        """Straight only: the car's numbers, with new ones for a straight drive."""
        self.cal = self.desk.calibration = cal = copy.deepcopy(self._old)
        self.speeds = {KIND[d]: max(cal.reliable(d), cal.reliable(b)) for d, b in (TURNS, DRIVES)}
        await self._wall()
        if max(self.speeds.values()) > self.top:
            needs = percent(max(self.speeds.values()))
            raise Ended(f"Straight only needs a Max Speed of {needs} % or more.")
        if message := await self.mover.look(self.owner, 0, 0):
            raise Ended(message)
        await self._first_picture()
        await self._straight(only=True)
        return cal

    async def _wall(self) -> None:
        """The start: the wall is at the right distance."""
        self.heading = 0.0  # how far the car is turned from the start
        self.top = self.desk.limit
        self.home_mm = await self._distance()
        if self.home_mm is None or not WALL_MM[0] <= self.home_mm <= WALL_MM[1]:
            seen = "no wall" if self.home_mm is None else f"something at {self.home_mm / 10:.0f} cm"
            raise Ended(
                f"The distance sensor sees {seen}. Put the car about 1.5 m in front of a flat wall."
            )

    async def _first_picture(self) -> None:
        self.home = await self._still()
        if len(self.home.xy) < MIN_CORNERS:
            raise Ended(NO_SIGHT)

    def _at(self, step: str) -> None:
        self.step = self.steps.index(step)
        log.info("%s: the calibration: %s", self.desk.name, step)

    def _too_slow(self, what: str) -> str:
        """The car did not move reliably up to Max Speed: which Max Speed it needs."""
        needs = self.top + 0.1
        if what == "turn":  # a turn uses only TURN of the speed
            needs = max(needs, self.top * 1.25)
        needs = min(1.0, math.ceil(round(needs * 20, 6)) / 20)
        top = f"{percent(self.top)} %"
        if self.top >= 1.0:
            return f"The car does not {what} reliably at 100 %. Charge the battery."
        return (
            f"The car does not {what} reliably at {top}. Charge the battery. If that does not "
            f"help, it needs a {LIMITS.limit_name(self.desk.name)} of about {percent(needs)} %: "
            "set it, then start again."
        )

    def _check(self) -> None:
        """Before each move and each picture."""
        why = self.mover.why_not(self.stops)
        if why:
            stop = why[0] == "stopped"
            raise Ended("STOP ended the calibration." if stop else why[1])
        if self.desk.limit != self.top:
            raise Ended("The speed limit changed during the calibration. Start it again.")
        if self.desk.person_limit is not None:
            raise Ended("A person moved the Speed slider during the calibration. Start it again.")

    async def _go(self, direction: str, speed: float, *, exact: bool = False, **how) -> Move:
        """One move (`exact`: a turn as the AI does it). It ends the calibration when the car could
        not do it. The car stops a drive forward when its sensor misses a reading, and each move
        when the next command is late: the move then starts again."""
        for _ in range(MOVE_TRIES):
            self._check()
            if direction == "forward":
                await self._sensor_back()
            go = self.mover.turn if exact else self.mover.run
            move = await go(
                direction, self.stops, speed=min(speed, self.top), owner=self.owner, **how
            )
            self._check()
            sensor = move.result == "sensor_unavailable" or move.message == NO_READING
            late = move.result == "input_timeout" or move.message == INPUT_STOPPED
            if not sensor and not late:
                break
            why = "a distance reading was missing" if sensor else "the brain was late"
            log.info("%s: calibration: %s, the car stopped (%s)", self.desk.name, why, direction)
            if KIND[direction] == "turn":
                self.heading += move.amount * (1 if direction == "right" else -1)
            else:
                self.heading += move.turned_deg or 0.0
        else:
            raise Ended(NO_DISTANCE if sensor else TOO_LATE)
        if move.result == "obstacle":
            raise Ended("Something is 20 cm in front of the car.")
        if move.result not in ("done", "time_limit") or move.started is None:
            raise Ended(move.message or "The car stopped by itself.")
        if KIND[direction] == "turn":
            self.heading += move.amount * (1 if direction == "right" else -1)
        else:
            self.heading += move.turned_deg or 0.0
        return move

    async def _sensor_back(self) -> None:
        """Wait until the front distance is there."""
        until = now() + SENSOR_WAIT_S
        while self.desk.bot.fresh_distance_mm is None or self.desk.bot.drive_stop:
            if now() >= until:
                raise Ended(NO_DISTANCE)
            await asyncio.sleep(0.1)
            self._check()

    async def _still(self) -> sight.View:
        self._check()
        return await self.mover.picture()

    async def _distance(self) -> float | None:
        """The front distance while the car stands still (mm)."""
        seen = []
        for _ in range(REPEATS):
            self._check()
            if (mm := self.desk.bot.fresh_distance_mm) is not None:
                seen.append(mm)
            await asyncio.sleep(0.11)
        return median(seen) if len(seen) > REPEATS // 2 else None

    async def _look(self, pan: float) -> None:
        self._check()
        if why := await self.mover.look(self.owner, pan, 0):
            raise Ended(why)

    # ---- the camera ----

    async def _camera(self) -> None:
        self._at("The camera")
        found: list[float] = []
        for pan in PANS:
            await self._look(pan)  # left
            a = await self._still()
            await self._look(-pan)
            b = await self._still()
            fit = await self.mover.compute(sight.fit_turn, a, b)
            if fit is not None and fit.turn_deg < -pan:
                raise Ended("The camera turns the wrong way: its left is right.")
            focal = await self.mover.compute(sight.find_focal, a, b, 2 * pan)
            if focal is not None:
                found.append(focal)
            if len(found) == REPEATS:
                break
        else:
            raise Ended(NO_SIGHT)
        self.cal.focal = round(fmean(found), 4)
        self.cal.width_deg = Spread.of([sight.width_deg(f) for f in found])
        await self._look(0)
        late: list[float] = []
        for n in range(TRIES):
            delay = await self._late(8 if n % 2 == 0 else 0, n * 0.02)
            if delay is not None:
                late.append(delay)
            if len(late) == REPEATS:
                break
        else:
            raise Ended(NO_SIGHT)
        self.cal.delay_s = Spread.of(late)
        await self._look(0)

    async def _late(self, pan: float, wait: float) -> float | None:
        """Turn the camera, and see when its picture shows it: between two pictures."""
        self._check()
        first = sent = None
        before = 0.0
        try:
            async with (
                asyncio.timeout(5),
                contextlib.aclosing(self.mover.stream()) as pictures,
            ):
                count = 0
                async for jpeg in pictures:
                    came, count = now(), count + 1
                    view = await self.mover.compute(sight.view, jpeg)
                    if count < 4:
                        continue
                    if first is None:
                        first = view
                        await asyncio.sleep(wait)  # each time at another moment between two
                        sent = now()
                        if why := await self.desk.look(self.owner, pan, 0):
                            raise Ended(why)
                        before = sent
                        continue
                    fit = await self.mover.compute(sight.fit_turn, first, view, self.cal.focal)
                    if fit is None or abs(fit.turn_deg) > 1.5:
                        return max(0.01, (before + came) / 2 - sent)
                    before = came
        except (LookupError, OSError, TimeoutError, aiohttp.ClientError):
            return None
        finally:
            await asyncio.sleep(0.5)  # the servo
        return None

    # ---- the car ----

    async def _lowest(self, pair: tuple[str, str]) -> dict[str, float]:
        """The lowest speed that moves the car REPEATS times out of REPEATS, for each direction."""
        kind, found = KIND[pair[0]], {}
        steps = int(round((self.top - FIRST_SPEED) / SPEED_STEP, 6))
        speeds = [round(FIRST_SPEED + n * SPEED_STEP, 2) for n in range(max(0, steps) + 1)]
        speeds = [s for s in speeds if s < self.top] + [self.top]
        blind = 0
        for speed in speeds:
            tries = {d for d in pair if d not in found}
            for _ in range(REPEATS):
                for d in pair:
                    if d not in found and d not in tries:
                        continue  # it did not move at this speed
                    if not self._room(d, TRY_BEHIND_MM):
                        tries.discard(d)
                        continue
                    move = await self._go(d, max(speed, found.get(d, 0)), seconds=TRY_S, hold=False)
                    blind = 0 if move.seen else blind + 1
                    if blind >= REPEATS:
                        if kind == "side":
                            return {}
                        raise Ended(NO_SIGHT)
                    if d in tries and not (move.seen and move.amount >= MOVES[kind]):
                        tries.discard(d)
                if not tries:
                    break
            found |= dict.fromkeys(tries, speed)
            if len(found) == 2:
                break
        self.cal.lowest |= found
        if len(found) == 2:
            self.speeds[kind] = max(found.values())
            if kind != "turn":  # it can turn back only after it has measured its turns
                await self._home()
        return found

    def _room(self, direction: str, behind: float = BEHIND_MM) -> bool:
        """Is there place for a move forward or back?"""
        mm = self.desk.bot.fresh_distance_mm
        if direction == "forward":
            return mm is None or mm > NEAR_MM
        return direction != "back" or (mm is not None and mm < self.home_mm + behind)

    async def _home(self) -> None:
        """Back to the start: the first picture, and the first distance."""
        for _ in range(6):
            view = await self._still()
            fit = await self.mover.compute(sight.fit_turn, self.home, view, self.cal.focal)
            self.heading = (self.heading + 180) % 360 - 180
            if fit is not None and abs(fit.turn_deg - self.heading) < 60:
                self.heading = fit.turn_deg
            if abs(self.heading) <= 4:
                break
            direction = "left" if self.heading > 0 else "right"
            await self._go(direction, self.speeds["turn"], target=abs(self.heading))
        if abs(self.heading) > 12:
            raise Ended("The car could not turn back to the wall.")
        if "drive" not in self.speeds:
            return
        for _ in range(5):
            mm = await self._distance()
            if mm is None:
                raise Ended("The distance sensor does not see the wall any more.")
            away = (mm - self.home_mm) / 10
            if abs(away) <= 8:
                break
            direction = "forward" if away > 0 else "back"
            await self._go(direction, self.speeds["drive"], target=abs(away))

    async def _pairs(
        self,
        pair: tuple[str, str],
        speed: float,
        good: Callable[[Move], bool],
        hold: bool = False,
        repeats: int = REPEATS,
    ) -> dict[str, list[Move]]:
        """There and back, until each direction has `repeats` good moves (or the tries are over)."""
        kind = KIND[pair[0]]
        moves: dict[str, list[Move]] = {d: [] for d in pair}
        for _ in range(repeats + TRIES - REPEATS):
            for d in pair:
                rate = max(8.0, self.cal.at(d, speed).rate)
                if kind == "drive":
                    seconds = min(3.0, 0.4 + DRIVE_CM / rate)
                else:
                    seconds = TURN_S if kind == "turn" else min(SIDE_S, 0.4 + SIDE_CM / rate)
                move = await self._go(
                    d, speed, seconds=seconds, hold=hold, enough=lambda d=d: not self._room(d)
                )
                if good(move):
                    moves[d].append(move)
            if kind != "turn":
                await self._home()
            if min(len(m) for m in moves.values()) >= repeats:
                break
        return moves

    def _levels_of(self, low: dict[str, float]) -> list[float]:
        """The speeds to measure: from the lowest that works to Max Speed."""
        first = max(low.values())
        if self.top - first < 0.05:
            return [self.top]
        if self.top - first < 0.12:
            return [first, self.top]
        return [first, round((first + self.top) / 2, 2), self.top]

    async def _levels(self, pair: tuple[str, str], low: dict[str, float]) -> None:
        """Each direction at each speed."""
        levels: dict[str, list[Level]] = {d: [] for d in pair}
        for speed in self._levels_of(low):
            moves = await self._pairs(
                pair, speed, lambda m: numbers(m) is not None, hold=pair == DRIVES
            )
            for d in pair:
                if len(moves[d]) < REPEATS:
                    if KIND[d] == "drive":
                        raise Ended("The distance sensor could not follow the car to the wall.")
                    raise Ended(NO_SIGHT)
                levels[d].append(level_of(speed, moves[d]))
            self.cal.levels |= {d: list(v) for d, v in levels.items()}
        self.speeds[KIND[pair[0]]] = levels[pair[0]][min(1, len(levels[pair[0]]) - 1)].speed
        if pair == TURNS:
            await self._home()

    async def _side_levels(self, low: dict[str, float]) -> None:
        """Sideways: the camera must be able to measure it."""
        why = ""
        try:
            await self._levels(SIDES, low)
        except Ended as e:
            if str(e) != NO_SIGHT:
                raise
            why = "The camera could not measure it well enough."
        worst = max(
            (
                v.rate.spread / v.rate.mean
                for d in SIDES
                for v in self.cal.levels.get(d, [])
                if v.rate.mean > 0
            ),
            default=0,
        )
        if worst > WORST_SIDE:
            why = f"It is not exact enough: the speed changes by {worst * 100:.0f} %."
        if why:
            self.cal.no_side = f"{why} The AI does not drive sideways."
            self.cal.levels = {d: v for d, v in self.cal.levels.items() if d not in SIDES}

    async def _circles(self) -> None:
        """Full turns: after 360° the first picture is back, whatever the camera's angle says."""
        saw: list[float] = []
        for n in range(TRIES):
            direction, total, first, last = TURNS[(n + 1) % 2], 0.0, None, None
            seen = True
            for _ in range(8):
                if 360 - total < 12:
                    break
                move = await self._go(
                    direction, self.speeds["turn"], target=min(120.0, 360 - total)
                )
                total += move.amount
                seen = seen and move.seen
                first = first or move.track.first
                last = move.track.last
            fit = None
            if seen and first is not None and last is not None:
                fit = await self.mover.compute(sight.fit_turn, first, last, self.cal.focal)
            if fit is not None:
                past = fit.turn_deg * (1 if direction == "right" else -1)
                saw.append(360 * total / (360 + past))
            if len(saw) == REPEATS or n - len(saw) >= 2:
                break
        await self._home()
        circle = Spread.of(saw) if len(saw) == REPEATS else None
        if circle is None or circle.spread > 8:
            self.cal.notes.append(
                "The full turns could not check the camera's angle: too few things around the car"
            )
            return
        self.cal.circle_deg = circle
        self.cal.turn_factor = factor = round(360 / circle.mean, 4)
        if abs(factor - 1) > 0.1:
            self.cal.notes.append(
                "The full turns and the camera's angle do not agree. The turns use the full turns"
            )
        for d in TURNS:  # they were measured without the factor
            self.cal.levels[d] = [
                Level(
                    v.speed,
                    Spread(v.rate.mean * factor, v.rate.spread * factor, v.rate.count),
                    v.start_s,
                    Spread(v.roll.mean * factor, v.roll.spread * factor, v.roll.count),
                )
                for v in self.cal.levels[d]
            ]

    # ---- the wheels ----

    def _strength(self) -> tuple[float, float]:
        """From the turns: the degrees for each second and each wheel power, and the wheel power
        that does not move the car yet."""
        slopes, dead = [], []
        for d in TURNS:
            levels = self.cal.levels[d]
            a, b = levels[0], levels[-1]
            if b.speed > a.speed and b.rate.mean > a.rate.mean:
                slope = (b.rate.mean - a.rate.mean) / ((b.speed - a.speed) * TURN)
            else:
                slope = b.rate.mean / (b.speed * TURN)
            slopes.append(slope)
            dead.append(min(a.speed * TURN, max(0.0, b.speed * TURN - b.rate.mean / slope)))
        return fmean(slopes), fmean(dead)

    def _trim(self, part: int, value: float) -> None:
        self.trim[part] = value
        self.cal.wheels = wheel_factors(*self.trim)

    def _straight_speeds(self) -> list[float]:
        """The same speeds in the full calibration and in Straight only: 3, up to Max Speed."""
        first = max(STRAIGHT_FROM, *(self.cal.lowest[d] for d in DRIVES))
        if self.top - first < 0.05:
            return [self.top]
        return [first, round((first + self.top) / 2, 2), self.top]

    async def _straight(self, only: bool = False) -> None:
        """The left wheels against the right ones, at each speed: the car must not turn during a
        drive. `only`: each speed starts with the gap that the car has now. Else it starts with the
        one of the speed before it."""
        speeds = self._straight_speeds()
        starts = {s: self.cal.gap(s) for s in speeds}
        response = self.cal.drive_turn if only else self._strength()[0] / 2
        found: list[Straight] = []
        responses: list[float] = []
        for n, speed in enumerate(speeds):
            if only:
                self._at(STRAIGHT_STEPS[n - len(speeds)])
            gap = starts[speed] if only or not found else found[-1].gap
            tries = await self._straight_at(speed, gap, response, only)
            if not tries:
                if only:
                    raise Ended(NO_SIGHT)
                self.cal.notes.append(
                    f"The camera could not see if the car drives straight at {percent(speed)} %"
                )
                continue
            responses += [
                (b[1] - a[1]) / (b[0] - a[0])
                for a, b in zip(tries, tries[1:], strict=False)
                if abs(b[0] - a[0]) >= 0.015
            ]
            rest = tries[-1][1]
            tries.sort(key=lambda t: -abs(t[1]))  # the last correction starts from the best one
            found.append(Straight(speed, self._next_gap(speed, tries, response), round(rest, 2)))
        self.cal.straight = found
        if found:
            self.cal.straight_date = time.strftime("%Y-%m-%d %H:%M")
        if responses := [r for r in responses if 40 <= r <= 400]:
            self.cal.drive_turn = round(median(responses), 1)

    async def _straight_at(
        self, speed: float, gap: float, response: float, only: bool
    ) -> list[tuple[float, float]]:
        """Test drives at one speed. Returns each gap, and how fast the car turned with it: degrees
        for each second, as in a drive forward (right is positive)."""
        tries: list[tuple[float, float]] = []

        def good(m: Move) -> bool:
            return steady(m, m.turns) is not None and (only or numbers(m) is not None)

        repeats = ONLY_REPEATS if only else REPEATS
        earlier = {d: list(self.cal.levels.get(d, [])) for d in DRIVES}
        for _ in range(ONLY_TRIES if only else STRAIGHT_TRIES):
            gap = max(-GAP_PART * speed, min(gap, GAP_PART * speed))
            self.cal.straight = [Straight(speed, gap)]
            moves = await self._pairs(DRIVES, speed, good, repeats=repeats)
            if min(len(m) for m in moves.values()) < repeats:
                break
            if not only:  # for now: the next drives need it
                self.cal.levels |= {d: [*earlier[d], level_of(speed, moves[d])] for d in DRIVES}
            # with weak left wheels, the car turns to the left forward, and to the right back
            turns = [steady(m, m.turns)[0] for m in moves["forward"]]
            turns += [-steady(m, m.turns)[0] for m in moves["back"]]
            tries.append((gap, fmean(turns)))
            log.info(
                "%s: the calibration: straight at %g %%, gap %.3f: %.1f degrees/s",
                self.desk.name,
                percent(speed),
                *tries[-1],
            )
            if abs(tries[-1][1]) <= STRAIGHT_DEG_S:
                break
            gap = self._next_gap(speed, tries, response)
        return tries

    @staticmethod
    def _next_gap(speed: float, tries: list[tuple[float, float]], response: float) -> float:
        """The gap after these tries. A car that turns to the right needs a smaller gap: the gap is
        the opposite of `correct`'s "the left wheels are stronger"."""
        gap = -correct([(-gap, turn) for gap, turn in tries], response)
        most = GAP_PART * speed
        return round(max(-most, min(gap, most)), 4)

    async def _straight_sideways(self, low: dict[str, float]) -> None:
        """The front wheels against the rear ones, and the front left and rear right ones against
        the others: the car must not turn, and not go forward, during a drive sideways."""
        speed = self._levels_of(low)[-2:][0]
        turns, dead = self._strength()
        drive = self.cal.at("forward", speed).rate
        drive_response = drive / max(0.02, speed - min(dead, speed / 2)) * speed
        fronts: list[tuple[float, float]] = []
        diagonals: list[tuple[float, float]] = []
        for _ in range(3):
            moves = await self._pairs(
                SIDES, speed, lambda m: m.ahead_cm is not None and steady(m, m.turns) is not None
            )
            if min(len(m) for m in moves.values()) < REPEATS:
                if not fronts:
                    self.cal.no_side = (
                        "The camera could not measure it well enough. "
                        "The AI does not drive sideways."
                    )
                break
            both = [(1 if d == "strafe-right" else -1, m) for d, ms in moves.items() for m in ms]
            turn = fmean(s * steady(m, m.turns)[0] for s, m in both)
            ahead = fmean(s * m.ahead_cm / (m.ended - m.started) for s, m in both)
            rate = fmean(m.amount / (m.ended - m.started) for _, m in both)
            fronts.append((self.trim[1], turn))
            diagonals.append((self.trim[2], ahead))
            log.info(
                "%s: the calibration: front %.3f: %.1f degrees/s; diagonal %.3f: %.1f cm/s",
                self.desk.name,
                *(*fronts[-1], *diagonals[-1]),
            )
            good = abs(turn) <= STRAIGHT_DEG_S and abs(ahead) <= STRAIGHT_PART * abs(rate)
            if good and len(fronts) > 1:
                break
            self._trim(1, correct(fronts, turns * speed))
            self._trim(2, correct(diagonals, drive_response))
            if good:
                return
        if fronts:
            turn, front = min((abs(t), used) for used, t in fronts)
            if turn > SIDE_DEG_S:
                self._trim(1, 0.0)
                self._trim(2, 0.0)
                self.cal.no_side = (
                    f"The car turns by {turn:.0f}° a second during it. The AI does not drive "
                    "sideways."
                )
                return
            self._trim(1, front)
            self._trim(2, min(diagonals, key=lambda t: abs(t[1]))[0])

    # ---- the test ----

    async def _test(
        self, pair: tuple[str, str], target: float, name: str, words: tuple[str, str]
    ) -> None:
        """What the AI's moves really give."""
        got: dict[str, list[float]] = {d: [] for d in pair}
        for _ in range(TRIES):
            for d in pair:
                exact = KIND[d] == "turn"
                move = await self._go(d, self.speeds[KIND[d]], target=target, exact=exact)
                if move.seen:
                    got[d].append(move.amount)
            await self._home()
            if min(len(v) for v in got.values()) >= REPEATS:
                break
        for d, word in zip(pair, words, strict=True):
            if got[d]:
                ends = [round(min(got[d]), 1), round(max(got[d]), 1)]
                self.cal.tests[name.format(word)] = ends
