"""The one speed system for every robot (issue #776): what limits a robot's Speed.

Two values for each physical robot, both a fraction of its own top speed (the pages say percent):
- **Speed**: how fast it goes now. Its controller keeps it (`RobotSpeed`; the arms' `TeleopLoop`).
- **Max Speed**: the highest that its Speed can be, for a person and for an AI. 1.0 until a person
  changes it. Kept for each venue and robot in the place's `local/speed.yaml`.

One **Master Max Speed** (`master_max_speed` in place.yaml, ⚙ → Robots) limits every robot, in every
venue. A robot's limit is the lower of the two, never their product. A lower limit takes Speed down
at once; a higher one never raises Speed. One physical robot with two names (raspbot1-ros is
raspbot1 through ROS 2) has one Max Speed, as it has one STOP (`MARKS.body`). `LIMITS` keeps the
limits for the whole brain, as `lab_os.stops.MARKS` keeps the STOPs. The pages' and AI tools' part:
`lab_os.speed_desk`.
"""

import logging
import math
import weakref
from collections.abc import Callable

import yaml

from lab_os import config
from lab_os.stops import MARKS

log = logging.getLogger(__name__)

FILE = "speed.yaml"  # in the place's local/
MASTER = "master_max_speed"  # in place.yaml, in percent
LOWEST_LIMIT = 0.01
START_SPEED = 0.5  # a robot's Speed when the brain starts, if nothing else says it
HEAD = (
    "# Each robot's Max Speed in each venue, in percent (issue #776). The brain writes this file\n"
    "# when a person or an AI changes Max Speed. A robot that is not here has 100.\n"
)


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
    """Each robot's Max Speed in the venue now, and the Master Max Speed."""

    def __init__(self) -> None:
        self.venue = ""
        self._loaded = False
        self._master = 1.0
        self._max: dict[str, dict[str, float]] = {}  # venue → robot → its Max Speed
        self._watchers: list[weakref.WeakMethod] = []

    # ---------- the values ----------

    @property
    def master(self) -> float:
        self._load_once()
        return self._master

    def own(self, robot: str) -> float:
        """The robot's own Max Speed in this venue."""
        self._load_once()
        return self._max.get(self.venue, {}).get(MARKS.body(robot), 1.0)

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
        """The robot's own Max Speed in this venue: valid at once, and kept for the next start."""
        self._load_once()
        value = as_limit(value)
        self._max.setdefault(self.venue, {})[MARKS.body(robot)] = value
        self._tell()
        log.info("%s: Max Speed is %g %%", robot, percent(value))
        self._save()
        return value

    def set_master(self, value: float) -> float:
        """The Master Max Speed. The settings page keeps it in place.yaml."""
        self._load_once()
        self._master = as_limit(value)
        self._tell()
        log.info("Master Max Speed is %g %%", percent(self._master))
        return self._master

    def use_venue(self, venue: str) -> None:
        """Another venue has its own Max Speeds."""
        self._load_once()
        self.venue = venue
        self._tell()

    def adopt_old(self, robot: str, value: float, venues: list[str]) -> bool:
        """A Max Speed from before there was one for each venue: the robot's own in each venue where
        nobody changed it since. False: it is not saved."""
        self._load_once()
        for venue in venues:
            self._max.setdefault(venue, {}).setdefault(MARKS.body(robot), as_limit(value))
        self._tell()
        return self._save()

    # ---------- the files ----------

    def load(self, venue: str) -> None:
        """Read the files (the brain's start). ConfigError names a wrong value: a limit that a
        person set must not go away without a word."""
        master = config.load_yaml("place.yaml").get(MASTER)
        kept = config.load_yaml(FILE).get("max_speed") or {}
        if not isinstance(kept, dict) or not all(isinstance(v or {}, dict) for v in kept.values()):
            raise config.ConfigError(f"{FILE}: max_speed must have a section for each venue")
        self._master = 1.0 if master is None else _from_file(master, f"place.yaml: {MASTER}")
        self._max = {
            str(name): {
                str(robot): _from_file(value, f"{FILE}: max_speed.{name}.{robot}")
                for robot, value in (robots or {}).items()
            }
            for name, robots in kept.items()
        }
        self.venue, self._loaded = venue, True
        self._tell()

    def _load_once(self) -> None:
        if not self._loaded:
            self.load(self.venue)

    def _save(self) -> bool:
        path = config.local_dir() / FILE
        tmp = path.with_suffix(".tmp")
        data = {v: {r: percent(m) for r, m in robots.items()} for v, robots in self._max.items()}
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(HEAD + yaml.safe_dump({"max_speed": data}))
            tmp.replace(path)
        except OSError as e:  # the new limit is valid; the next start has the old one
            log.warning("cannot save Max Speed in %s: %s", path, e)
            return False
        return True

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
