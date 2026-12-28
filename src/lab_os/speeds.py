"""The one speed system for every robot (issue #776): what limits a robot's Speed.

Two values for each physical robot, both a fraction of its own top speed (the pages say percent):
- **Speed**: how fast it goes now. Its controller keeps it (`RobotSpeed`; the arms' `TeleopLoop`).
- **Max Speed**: the highest that its Speed can be, for a person and for an AI. 1.0 until a person
  changes it. Kept for each robot in the place's `local/speed.yaml`, or in the venue in use, when it
  is different there (issue #806).

One **Master Max Speed** (`master_max_speed` in place.yaml, ⚙ → Robots) limits every robot. A
robot's limit is the lower of the two, never their product. A lower limit takes Speed down at once;
a higher one never raises Speed. One physical robot with two names (raspbot1-ros is raspbot1 through
ROS 2) has one Max Speed, as it has one STOP (`MARKS.body`). `LIMITS` keeps the
limits for the whole brain, as `lab_os.stops.MARKS` keeps the STOPs. The pages' and AI tools' part:
`lab_os.speed_desk`.
"""

import logging
import math
import weakref
from collections.abc import Callable

from lab_os import config
from lab_os.stops import MARKS

log = logging.getLogger(__name__)

FILE = "speed.yaml"  # in the place's local/: `max_speed`, a robot's name → percent (else 100)
MASTER = "master_max_speed"  # in place.yaml, in percent
LOWEST_LIMIT = 0.01
START_SPEED = 0.5  # a robot's Speed when the brain starts, if nothing else says it


def finite(value) -> float:
    """`value` as a number. ValueError for a text, on/off, infinity and "not a number"."""
    if isinstance(value, bool) or not math.isfinite(number := float(value)):
        raise ValueError(f"expected a number, not {value!r}")
    return number


def as_limit(value) -> float:
    """A Max Speed: 0.01 … 1."""
    return round(max(LOWEST_LIMIT, min(finite(value), 1.0)), 3)


def percent(speed: float) -> float:
    """A speed for a sentence, a file or an AI tool: 0.25 → 25."""
    pct = round(speed * 100, 1)
    return int(pct) if pct == int(pct) else pct


def _from_file(value, where: str) -> float:
    try:
        return as_limit(finite(value) / 100)
    except (TypeError, ValueError):
        raise config.ConfigError(f"{where} must be a number from 1 to 100, not {value!r}") from None


class SpeedLimits:
    """Each robot's Max Speed, and the Master Max Speed, as they are valid now."""

    def __init__(self) -> None:
        self._loaded = False
        self._master = 1.0
        self._max: dict[str, float] = {}  # robot → its Max Speed
        self._watchers: list[weakref.WeakMethod] = []

    # ---------- the values ----------

    @property
    def master(self) -> float:
        self._load_once()
        return self._master

    def own(self, robot: str) -> float:
        """The robot's own Max Speed."""
        self._load_once()
        return self._max.get(MARKS.body(robot), 1.0)

    def limit(self, robot: str) -> float:
        """The highest that the robot's Speed can be now."""
        return min(self.own(robot), self.master)

    def by_master(self, robot: str) -> bool:
        """The Master Max Speed is what limits the robot."""
        return self.master < self.own(robot)

    def limit_name(self, robot: str) -> str:
        """The value that a person raises when the robot needs more speed."""
        return "Master Max Speed" if self.by_master(robot) else "Max Speed"

    def for_ai(self, robot: str) -> dict:
        """The part of a robot's status that tells an AI its limits."""
        return {
            "max_speed_pct": percent(self.own(robot)),
            "master_max_speed_pct": percent(self.master),
            "speed_limit_pct": percent(self.limit(robot)),
        }

    # ---------- the changes ----------

    def set_max(self, robot: str, value: float) -> float:
        """The robot's own Max Speed: valid at once, and kept for the next start (in a venue: only
        there)."""
        from lab_os import settings

        self._load_once()
        value, robot = as_limit(value), MARKS.body(robot)
        self._max[robot] = value
        self._tell()
        log.info("%s: Max Speed is %g %%", robot, percent(value))
        try:
            settings.save_value("speed", (config.MAX_SPEED, robot), percent(value), default=100)
        except (OSError, config.ConfigError) as e:  # valid now; the next start has the old one
            log.warning("cannot save the Max Speed of %s: %s", robot, e)
        return value

    def set_master(self, value: float) -> float:
        """The Master Max Speed. The settings page keeps it in place.yaml."""
        self._load_once()
        self._master = as_limit(value)
        self._tell()
        log.info("Master Max Speed is %g %%", percent(self._master))
        return self._master

    # ---------- the files ----------

    def read(self) -> tuple[float, dict[str, float]]:
        """The Master Max Speed and each robot's Max Speed in the files. ConfigError names a wrong
        value: a limit that a person set must not go away without a word."""
        master = config.load_yaml("place.yaml").get(MASTER)
        kept = config.load_yaml(FILE).get(config.MAX_SPEED) or {}
        if not isinstance(kept, dict):
            raise config.ConfigError(f"{config.MAX_SPEED} must hold `robot: percent` lines")
        return (
            1.0 if master is None else _from_file(master, f"place.yaml: {MASTER}"),
            {
                str(robot): _from_file(value, f"{config.MAX_SPEED}.{robot}")
                for robot, value in kept.items()
                if value is not None
            },
        )

    def use(self, values: tuple[float, dict[str, float]]) -> None:
        """These limits (of `read`) are valid from now on, all at once."""
        master, own = values
        self._master, self._max, self._loaded = master, dict(own), True
        self._tell()

    def load(self) -> None:
        self.use(self.read())

    def _load_once(self) -> None:
        if not self._loaded:
            self.load()

    # ---------- the controllers ----------

    def watch(self, method: Callable[[], None]) -> None:
        """Call this bound method when a limit may have changed, as long as its object lives."""
        self._watchers.append(weakref.WeakMethod(method))

    def _tell(self) -> None:
        self._watchers = [w for w in self._watchers if w() is not None]
        for watcher in self._watchers:
            if (method := watcher()) is not None:
                try:
                    method()
                except Exception:  # the other robots must still get the new limit
                    log.exception("a robot did not take the new speed limit")


LIMITS = SpeedLimits()


class RobotSpeed:
    """One robot's Speed: 0 … its limit. A robot's controller (`lab_os.plugins.desk.Desk`) is one;
    `KeptSpeed` is for a plug-in with no controller."""

    LOWEST_SPEED = 0.0  # the slider's lowest value

    def __init__(self, speed: float = START_SPEED) -> None:
        self._speed = round(max(0.0, min(finite(speed), 1.0)), 3)
        LIMITS.watch(self._limit_changed)

    @property
    def name(self) -> str:
        raise NotImplementedError

    @property
    def is_fake(self) -> bool:
        """No real robot: every screen may drive it."""
        return False

    @property
    def limit(self) -> float:
        return LIMITS.limit(self.name)

    @property
    def speed(self) -> float:
        self._speed = min(self._speed, self.limit)  # never above it, and not up again after it
        return self._speed

    def set_speed(self, speed: float) -> float:
        """The Speed slider, or an AI that chooses its speed. Returns what was set."""
        self._change_speed(speed)
        return self.speed

    def _change_speed(self, speed: float) -> None:
        speed = round(max(self.LOWEST_SPEED, finite(speed)), 3)
        before, self._speed = self._speed, min(speed, self.limit)
        if self._speed != before:
            self._tell()

    def _limit_changed(self) -> None:
        self._change_speed(self.speed)  # `speed` came down to the limit
        self._tell()

    def _tell(self) -> None:
        """Something that the pages show changed."""


class KeptSpeed(RobotSpeed):
    """The Speed of a plug-in robot that has no `Desk`."""

    def __init__(self, name: str, speed: float = START_SPEED) -> None:
        super().__init__(speed)
        self._name = name

    @property
    def name(self) -> str:
        return self._name
