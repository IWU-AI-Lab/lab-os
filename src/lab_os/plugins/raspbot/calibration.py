"""What one Raspbot really does (issue #657): its camera's angle of view, how late its picture is,
the lowest speed that moves it, how fast it goes at each speed, and what makes it drive straight.

**Straight** (issue #705): raspbot1's left motors need about the same extra power at each speed, not
a percentage more. So the calibration keeps the gap: how much more power the left wheels need than
the right ones, at each measured speed (`Straight`). The wheels' factors are for sideways only.

`calibrate.py` measures it. The brain keeps it for each car in the place's local files
(FILE, not in git). A car with no calibration uses the estimates here (`Calibration()`), and the
answers say "estimate"."""

import logging
import math
from dataclasses import asdict, dataclass, field
from statistics import fmean, stdev

import numpy as np
import yaml

from lab_os import config
from lab_os.plugins.raspbot.sight import DEFAULT_FOCAL

log = logging.getLogger(__name__)

FILE = "raspbot-calibration.yaml"  # in the place's local/: {car: calibration}
TURNS = ("left", "right")
DRIVES = ("forward", "back")
SIDES = ("strafe-left", "strafe-right")
KIND = dict.fromkeys(TURNS, "turn") | dict.fromkeys(DRIVES, "drive") | dict.fromkeys(SIDES, "side")
# the estimates at 100 %: degrees or cm for each second (wheels that turn 1.5 times a second)
DEFAULT_RATE = {"turn": 85.0, "drive": 30.0, "side": 25.0}
DEFAULT_START_S = 0.1
DEFAULT_DELAY_S = 0.3  # the camera's picture
# How fast a drive turns: degrees for each second, for each wheel power that the left wheels have
# more than the right ones. raspbot1 on 2026-12-08: 95 to 156 (the brain's log of 3 calibrations).
DEFAULT_DRIVE_TURN = 100.0
GAP_PART = 0.5  # the gap is never more than this part of the drive's power
UNRELIABLE = 0.2  # a speed whose rate changes by more than this part is not for the AI


@dataclass(frozen=True)
class Spread:
    """A value that was measured more than once."""

    mean: float
    spread: float = 0.0  # the standard deviation
    count: int = 0

    @classmethod
    def of(cls, values: list[float]) -> "Spread":
        spread = stdev(values) if len(values) > 1 else 0.0
        return cls(round(fmean(values), 4), round(spread, 4), len(values))


@dataclass(frozen=True)
class Level:
    """One direction at one speed. Degrees for a turn, else cm."""

    speed: float  # 0 … 1, as the Speed slider
    rate: Spread  # for each second
    start_s: Spread  # the delay at the start
    roll: Spread  # how far it still goes after the stop


@dataclass(frozen=True)
class Straight:
    """What makes the car drive straight at one speed, forward and back."""

    speed: float
    gap: float  # the power of the left wheels minus the power of the right ones
    rest: float | None = None  # degrees for each second in its last test drives; None: not measured


def wheel_factors(left: float, front: float, diagonal: float) -> tuple[float, ...]:
    """The factor for each wheel, from how much stronger the left wheels, the front wheels, and the
    front left and rear right wheels are (0.05: 5 % over the mean)."""
    strong = (
        left + front + diagonal,
        left - front - diagonal,
        -left + front - diagonal,
        -left - front + diagonal,
    )
    return tuple(round(min(1.3, max(0.7, 1 / (1 + s))), 3) for s in strong)


@dataclass(frozen=True)
class Numbers:
    """What a direction does at a speed. `measured`: False for an estimate."""

    rate: float
    start_s: float
    roll: float
    measured: bool


@dataclass
class Calibration:
    """One car's numbers. Without arguments: the estimates."""

    date: str = ""  # when it was measured; "" = not measured
    focal: float = DEFAULT_FOCAL  # a part of the picture's width
    width_deg: Spread | None = None
    circle_deg: Spread | None = None  # what the camera saw for a full turn
    turn_factor: float = (
        1.0  # the camera is not in the car's middle: degrees of the car for each seen
    )
    delay_s: Spread = Spread(DEFAULT_DELAY_S)
    lowest: dict[str, float] = field(default_factory=dict)  # the lowest speed that moves the car
    wheels: tuple[float, ...] = (
        1.0,
        1.0,
        1.0,
        1.0,
    )  # front left, rear left, front right, rear right; only for a drive sideways
    straight: list[Straight] = field(default_factory=list)  # slow to fast
    straight_date: str = ""  # when it was measured; "" = made from an older calibration
    drive_turn: float = DEFAULT_DRIVE_TURN
    levels: dict[str, list[Level]] = field(default_factory=dict)  # each direction, slow to fast
    no_side: str = ""  # why it has no sideways numbers
    # the test at the end: what a 90° turn and a 50 cm drive really gave, as [lowest, highest]
    tests: dict[str, list[float]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    @property
    def measured(self) -> bool:
        return bool(self.date)

    @property
    def sideways(self) -> bool:
        """The AI may drive sideways."""
        return self.measured and all(self.levels.get(d) for d in SIDES)

    def top(self, direction: str) -> float:
        """The fastest speed that was measured."""
        levels = self.levels.get(direction)
        return levels[-1].speed if levels else 0.0

    def gap(self, power: float) -> float:
        """How much more power the left wheels need than the right ones, for a straight drive with
        this power. Between two measured speeds: between their gaps. Past them: the nearest one."""
        if not self.straight:
            return 0.0
        speeds, gaps = [s.speed for s in self.straight], [s.gap for s in self.straight]
        most = GAP_PART * power
        return max(-most, min(float(np.interp(power, speeds, gaps)), most))

    def reliable(self, direction: str) -> float:
        """The lowest speed at which the car moves the same way each time: the lowest for the AI
        (issue #705). 0: not known."""
        lowest, levels = self.lowest.get(direction, 0.0), self.levels.get(direction) or []
        for n, level in enumerate(levels):
            if level.rate.spread <= UNRELIABLE * level.rate.mean:
                return max(lowest, level.speed) if n else lowest
        return max(lowest, levels[-1].speed) if levels else lowest

    def at(self, direction: str, speed: float) -> Numbers:
        """The numbers at this speed: between the two nearest measured speeds, or past the last
        one (then an estimate)."""
        levels = self.levels.get(direction) or []
        if not levels:
            return Numbers(DEFAULT_RATE[KIND[direction]] * speed, DEFAULT_START_S, 0.0, False)
        low = high = levels[0]
        if len(levels) > 1:
            n = next((i for i, v in enumerate(levels[1:], 1) if v.speed >= speed), len(levels) - 1)
            low, high = levels[n - 1], levels[n]
        part = (speed - low.speed) / (high.speed - low.speed) if high is not low else 0.0

        def between(a: Spread, b: Spread, least: float = 0.0) -> float:
            return max(least, a.mean + (b.mean - a.mean) * part)

        rate = between(low.rate, high.rate)
        if len(levels) == 1:
            rate = low.rate.mean * speed / low.speed
        measured = speed <= levels[-1].speed + 0.005
        return Numbers(
            rate, between(low.start_s, high.start_s), between(low.roll, high.roll), measured
        )

    def words(self) -> list[str]:
        """The result in plain words, one line each."""
        if not self.measured:
            return []
        out = []
        for name, (low, high) in self.tests.items():
            unit = "°" if name.startswith("Turn") else " cm"
            out.append(f"{name}: {low:.0f}{unit} to {high:.0f}{unit}")
        names = (("a turn", TURNS), ("forward", DRIVES[:1]), ("back", DRIVES[1:]))
        low = [(n, max(self.reliable(d) for d in ds)) for n, ds in names]
        if self.sideways:
            low.append(("sideways", max(self.reliable(d) for d in SIDES)))
        out.append("Lowest speed for the AI: " + ", ".join(f"{n} {s * 100:.0f} %" for n, s in low))
        out += self._straight_words()
        for what, pair, unit in (("a turn", TURNS, "°"), ("a drive", DRIVES, " cm")):
            rolls = []
            for levels in zip(*(self.levels[d] for d in pair), strict=True):
                roll = max(v.roll.mean for v in levels)
                rolls.append(f"{roll:.0f}{unit} at {levels[0].speed * 100:.0f} %")
            out.append(f"After a stop, {what} still goes on: {', '.join(rolls)}")
        if self.width_deg:
            out.append(
                f"The camera sees {self.width_deg.mean:.0f}°, and its picture is "
                f"{self.delay_s.mean:.1f} s late"
            )
        if self.circle_deg:
            out.append(f"For a full turn of 360°, the camera saw {self.circle_deg.mean:.0f}°")
        out.append(
            "Sideways: the AI can use it" if self.sideways else f"Sideways: no. {self.no_side}"
        )
        return out + self.notes

    def _straight_words(self) -> list[str]:
        if not self.straight:
            return []
        if not self.straight_date:
            return ["Straight: an estimate from one speed. Straight only measures it"]
        rests = [
            f"{abs(s.rest):.1f}° a second at {s.speed * 100:.0f} %"
            for s in self.straight
            if s.rest is not None
        ]
        return [f"Straight, measured {self.straight_date}: the car turned {', '.join(rests)}"]


def _spread(raw) -> Spread | None:
    return None if raw is None else Spread(float(raw["mean"]), float(raw["spread"]), raw["count"])


def _from_factors(
    wheels: tuple[float, ...], levels: list[Level]
) -> tuple[tuple[float, ...], list[Straight]]:
    """A calibration from before issue #705 has one factor for each wheel, also for a straight
    drive, from one speed: the second fastest. Returns the factors for sideways, and the gap.

    The gap is the factors' difference at that speed. The test drives had a little less, because the
    fastest wheel was made 1 again: raspbot1 still turned to the left by 1.4° a second. The log's
    three measurements meet 0 at a gap of 0.077, and the factors' difference is 0.075."""
    fl, rl, fr, rr = (1 / w - 1 for w in wheels)  # how much stronger each wheel is
    left = (fl + rl - fr - rr) / 4
    front, diagonal = (fl - rl + fr - rr) / 4, (fl - rl - fr + rr) / 4
    speed = levels[-2:][0].speed
    gap = speed * (1 / (1 + left) - 1 / (1 - left))
    return wheel_factors(0.0, front, diagonal), [Straight(speed, round(gap, 4))]


def parse(raw: dict) -> Calibration:
    """A calibration from its file. ValueError, TypeError, KeyError: it cannot be used."""
    cal = Calibration(
        date=str(raw["date"]),
        focal=float(raw["focal"]),
        width_deg=_spread(raw["width_deg"]),
        circle_deg=_spread(raw["circle_deg"]),
        turn_factor=float(raw["turn_factor"]),
        delay_s=_spread(raw["delay_s"]),
        lowest={d: float(raw["lowest"][d]) for d in KIND if d in raw["lowest"]},
        wheels=tuple(float(w) for w in raw["wheels"]),
        levels={
            d: [
                Level(
                    float(v["speed"]),
                    _spread(v["rate"]),
                    _spread(v["start_s"]),
                    _spread(v["roll"]),
                )
                for v in raw["levels"][d]
            ]
            for d in KIND
            if d in raw["levels"]
        },
        straight=[
            Straight(
                float(s["speed"]), float(s["gap"]), None if s["rest"] is None else float(s["rest"])
            )
            for s in raw.get("straight", [])
        ],
        straight_date=str(raw.get("straight_date", "")),
        drive_turn=float(raw.get("drive_turn", DEFAULT_DRIVE_TURN)),
        no_side=str(raw["no_side"]),
        tests={str(k): [float(n) for n in v] for k, v in raw["tests"].items()},
        notes=[str(n) for n in raw["notes"]],
    )
    numbers = [cal.focal, cal.turn_factor, cal.delay_s.mean, *cal.wheels, *cal.lowest.values()]
    numbers.append(cal.drive_turn)
    numbers += [v.rate.mean for levels in cal.levels.values() for v in levels]
    if len(cal.wheels) != 4 or not all(math.isfinite(n) and n > 0 for n in numbers):
        raise ValueError("a number is missing or wrong")
    if not all(cal.levels.get(d) and d in cal.lowest for d in (*TURNS, *DRIVES)):
        raise ValueError("a direction is missing")
    if "straight" not in raw:
        cal.wheels, cal.straight = _from_factors(cal.wheels, cal.levels["forward"])
    if not all(math.isfinite(s.gap) and s.speed > 0 for s in cal.straight):
        raise ValueError("a number for a straight drive is wrong")
    return cal


def _file() -> dict:
    try:
        raw = config.parse_yaml((config.local_dir() / FILE).read_text())
    except FileNotFoundError:
        return {}
    return raw if isinstance(raw, dict) else {}


def load(car: str) -> Calibration:
    """The car's calibration, or the estimates."""
    try:
        raw = _file().get(car)
        return Calibration() if raw is None else parse(raw)
    except (OSError, yaml.YAMLError, ValueError, TypeError, KeyError, AttributeError) as e:
        log.warning("%s: %r; %s has no calibration", FILE, e, car)
        return Calibration()


def save(car: str, cal: Calibration) -> None:
    """Keep the car's calibration. OSError: the file cannot be written."""
    try:
        cars = _file()
    except yaml.YAMLError:
        cars = {}
    raw = asdict(cal) | {"wheels": list(cal.wheels)}
    path = config.local_dir() / FILE
    tmp = path.with_suffix(".tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(yaml.safe_dump(cars | {car: raw}, allow_unicode=True, sort_keys=False))
    tmp.replace(path)
