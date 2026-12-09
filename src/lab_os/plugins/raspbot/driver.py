"""The Yahboom Raspbot v2 (a small car with four wheels), from the brain's side (quick job 72).

The Raspbot runs one small program, `robots/raspbot/lab_os_raspbot.py` (deployed from this repo,
`lab-os raspbot deploy`). The brain connects to it over TCP and sends one JSON line per command:

    {"key": "<the key>"}       always first: the program refuses a connection without it (#630)
    {"drive": [fl, rl, fr, rr]}  wheel speeds, -1.0 … 1.0 (a fraction of the Raspbot's own cap)
    {"drive": [left, right]}   same speed for both wheels on each side (legacy)
    {"stop": true}             all motors off
    {"look": [pan, tilt]}      the camera's pan-and-tilt servos, degrees from their centre
                               (pan + = left, tilt + = up); the Raspbot keeps their limits

The Raspbot sends hello after the key. New versions advertise their servo limits and answer
{"diagnostics": true} with the ultrasonic distance in mm (or null), and (quick job 135) the Pi's
power, temperature and Wi-Fi. The Raspbot stops
the motors by itself when no command came for WATCHDOG_S, or when the connection drops, so a brain
or network that hangs never leaves the car driving.

`FakeRaspbot` is the same without a car, for tests. `world.RoomRaspbot` is a fake one in a room,
with a camera picture: `lab-os serve` without a Raspbot and the test mode use it (issue #657).
"""

import asyncio
import contextlib
import json
import logging
import math
import os
import secrets
import subprocess
import time
from dataclasses import dataclass, field

import yaml

from lab_os import REPO_ROOT, config, logparts
from lab_os.asker import AI_TOOL
from lab_os.plugins.raspbot import calibration
from lab_os.plugins.raspbot.calibration import KIND

log = logging.getLogger(__name__)

PORT = 8765  # the program on the Raspbot listens here
WATCHDOG_S = 0.5  # the Raspbot stops its motors when no command came for this long
RECONNECT_S = 3.0
DIAGNOSTICS_S = 0.1
LEGACY_DIAGNOSTICS_S = 1.0
DISTANCE_MAX_AGE_S = 0.3  # the AI's drive checks: an older reading counts as no reading
# the page shows the last reading for this long (issue #448: 0.3 s showed "Unavailable" often)
DISTANCE_SHOW_AGE_S = 1.5
OBSTACLE_STOP_MM = 200
AI_START_SPEED = 0.25  # the AI's speed at the start of a task, and at an AI tool's first move
# Max Speed (issue #665): the limit for the pages, the Quest and the AI, a fraction of the onboard
# speed cap. Not in the settings: an AI tool can change those (change_setting).
MAX_SPEED = 0.5  # until a person changes it
MAX_SPEED_FLOOR = 0.01
MAX_SPEED_FILE = "raspbot.yaml"  # in the place's local/
LOOK_MAX = 90.0  # a look command may ask for at most 90 degrees from the centre
LOOK_LIMITS = ((-90.0, 90.0), (-25.0, 85.0))  # factory mount, for older programs
# the Pi's health in a diagnostics answer (quick job 135; newer programs): power ok / low / was_low
PI_KEYS = ("power", "input_v", "temp_c", "wifi_quality", "wifi_dbm")
KEY_NAME = "LAB_OS_RASPBOT_KEY"  # in .env: the brain's key for the program on the Raspbot
DEPLOY_AGAIN = "Deploy the Raspbot program again."


def brain_key() -> str:
    """The brain's key for the program on the Raspbot (issue #630), from .env. The first time, it
    makes a random one and saves it there. `lab-os raspbot deploy` copies it to the Raspbot."""
    if not os.environ.get(KEY_NAME):
        os.environ[KEY_NAME] = secrets.token_urlsafe(32)
        try:
            config.save_env(KEY_NAME, os.environ[KEY_NAME])
            log.info("made the Raspbot's key (%s in %s)", KEY_NAME, config.env_file())
        except OSError as e:  # the brain still starts; this key is gone when it ends
            log.warning("cannot save the Raspbot's key in %s: %s", config.env_file(), e)
    return os.environ[KEY_NAME]


class KeyProblem(Exception):
    """The program on the Raspbot refused the brain's key, or it is from before the key."""


@dataclass
class FakeRaspbot:
    """A Raspbot without a car: keeps the last command, for tests and the page without a car."""

    name: str = "fake-raspbot"
    connected: bool = True
    camera_port: int = 0
    sent: list = field(default_factory=list)
    looked: tuple = (0.0, 0.0)  # the camera's last look
    distance_mm: int | None = None
    look_limits = LOOK_LIMITS
    obstacle_stop_mm = OBSTACLE_STOP_MM
    drive_stop = ""
    mecanum = True
    host = ""
    round_trip_ms = 0
    # the diagnostics panel shows the same readings as a real car's (quick job 135)
    pi = {"power": "ok", "input_v": 5.1, "temp_c": 45.0, "wifi_quality": 70, "wifi_dbm": -40}

    @property
    def is_fake(self) -> bool:
        return True

    async def run(self) -> None:
        await asyncio.Event().wait()  # nothing to connect to

    @property
    def fresh_distance_mm(self) -> int | None:
        return self.distance_mm if self.connected else None

    @property
    def distance_at(self) -> float:
        return time.monotonic()

    @property
    def shown_distance_mm(self) -> int | None:
        return self.fresh_distance_mm

    async def drive(self, wheels: tuple[float, ...], *, require_clear: bool = False) -> None:
        self.sent.append(("drive", *(round(speed, 3) for speed in wheels)))

    async def stop(self) -> None:
        self.sent.append(("stop",))

    async def look(self, pan: float, tilt: float) -> None:
        self.looked = (round(pan, 1), round(tilt, 1))

    @property
    def last(self) -> tuple:
        return self.sent[-1] if self.sent else ("stop",)


class TcpRaspbot:
    """The real Raspbot: one TCP connection to its program, made again when it drops."""

    def __init__(self, name: str, host: str, port: int = PORT, key: str = "") -> None:
        self.name = name
        self.key = key  # the program refuses a connection without it (brain_key)
        self.host = host
        self.port = port
        self.camera_port = 0
        self.distance_mm: int | None = None
        self.look_limits = LOOK_LIMITS
        self.obstacle_stop_mm: int | None = None
        self.drive_stop = ""
        self.mecanum = False
        self._distance_at = 0.0
        self._writer: asyncio.StreamWriter | None = None
        self.said = ""  # why it isn't connected, for the page
        self.round_trip_ms: int | None = (
            None  # a diagnostics question and its answer (quick job 135)
        )
        self.pi: dict = {}  # the Pi's power, temperature and Wi-Fi, from newer programs

    @property
    def is_fake(self) -> bool:
        return False

    @property
    def connected(self) -> bool:
        return self._writer is not None and not self._writer.is_closing()

    async def run(self) -> None:
        """Keep the connection: connect, wait until it drops, try again every RECONNECT_S."""
        while True:
            writer = None
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=RECONNECT_S
                )
                writer.write((json.dumps({"key": self.key}) + "\n").encode())
                hello = json.loads(await asyncio.wait_for(reader.readline(), timeout=RECONNECT_S))
                if "refused" in hello:
                    raise KeyProblem("refused the brain's key")
                if hello.get("key") is not True:
                    raise KeyProblem("is from before the key")
                self.camera_port = int(hello.get("camera_port") or 0)
                self.look_limits = hello.get("look_limits", LOOK_LIMITS)
                stop_mm = hello.get("obstacle_stop_mm")
                self.obstacle_stop_mm = stop_mm if type(stop_mm) is int and stop_mm > 0 else None
                self.mecanum = hello.get("mecanum") is True
                self._writer = writer
                self.said = ""
                log.info("%s connected (%s:%s)", self.name, self.host, self.port)
                if hello.get("diagnostics"):
                    await self._read_diagnostics(reader)
                else:
                    await reader.read()  # older programs send nothing else
                log.info("%s disconnected", self.name)
            except KeyProblem as e:
                if self.said != DEPLOY_AGAIN:  # once, not at every try
                    log.warning("%s's program %s. %s", self.name, e, DEPLOY_AGAIN)
                self.said = DEPLOY_AGAIN
            except (OSError, TimeoutError, ValueError) as e:
                self.said = f"{self.name} does not answer. Is it on, and is its program running?"
                log.debug("%s: %s", self.name, e)
            finally:
                if writer:
                    writer.close()
                self._writer = None
                self.distance_mm = None
                self.obstacle_stop_mm = None
                self.drive_stop = ""
                self.mecanum = False
                self._distance_at = 0.0
                self.round_trip_ms, self.pi = None, {}
            await asyncio.sleep(RECONNECT_S)

    async def _read_diagnostics(self, reader: asyncio.StreamReader) -> None:
        while self.connected:
            asked = time.monotonic()
            await self._send({"diagnostics": True})
            line = await asyncio.wait_for(reader.readline(), timeout=RECONNECT_S)
            if not line:
                return
            report = json.loads(line)
            self.round_trip_ms = round((time.monotonic() - asked) * 1000)
            pi = report.get("pi")
            self.pi = {k: v for k, v in pi.items() if k in PI_KEYS} if isinstance(pi, dict) else {}
            distance = report.get("distance_mm")
            self.distance_mm = distance if type(distance) is int and 0 < distance < 0xFFFF else None
            reason = report.get("drive_stop")
            self.drive_stop = (
                reason if reason in ("obstacle", "sensor_unavailable", "input_timeout") else ""
            )
            self._distance_at = time.monotonic()
            await asyncio.sleep(DIAGNOSTICS_S if self.obstacle_stop_mm else LEGACY_DIAGNOSTICS_S)

    async def _send(self, msg: dict) -> None:
        if not self.connected:
            return
        writer = self._writer
        try:
            writer.write((json.dumps(msg) + "\n").encode())
            await asyncio.wait_for(writer.drain(), timeout=WATCHDOG_S)
        except (OSError, TimeoutError):  # the Raspbot's watchdog stops it; reconnect
            writer.close()

    @property
    def distance_at(self) -> float:
        """When the last distance came."""
        return self._distance_at

    @property
    def fresh_distance_mm(self) -> int | None:
        if self.connected and time.monotonic() - self._distance_at <= DISTANCE_MAX_AGE_S:
            return self.distance_mm
        return None

    @property
    def shown_distance_mm(self) -> int | None:
        """The distance the page shows: the last reading, for up to DISTANCE_SHOW_AGE_S."""
        if self.connected and time.monotonic() - self._distance_at <= DISTANCE_SHOW_AGE_S:
            return self.distance_mm
        return None

    async def drive(self, wheels: tuple[float, ...], *, require_clear: bool = False) -> None:
        msg = {"drive": wheels if self.mecanum else wheels[::2]}
        if require_clear:
            msg["require_clear"] = True
        await self._send(msg)

    async def stop(self) -> None:
        await self._send({"stop": True})

    async def look(self, pan: float, tilt: float) -> None:
        await self._send({"look": [round(pan, 1), round(tilt, 1)]})


# Each button → (forward, sideways right, turn right) before the speed cap.
DIRECTIONS = {
    "forward": (1.0, 0.0, 0.0),
    "back": (-1.0, 0.0, 0.0),
    "left": (0.0, 0.0, -1.0),
    "right": (0.0, 0.0, 1.0),
    "strafe-left": (0.0, -1.0, 0.0),
    "strafe-right": (0.0, 1.0, 0.0),
    "forward-left": (1.0, -1.0, 0.0),
    "forward-right": (1.0, 1.0, 0.0),
    "back-left": (-1.0, -1.0, 0.0),
    "back-right": (-1.0, 1.0, 0.0),
}
TURN = 0.6  # keep the existing slower turn speed
STOPPED_WHEELS = (0.0, 0.0, 0.0, 0.0)
SLOWER_PART = 0.75  # to steer a drive, one side's wheels lose this part of their power at most
SIDE_CLEAR_MM = 150  # a drive sideways nearer to the front stop has no wheel factors
INPUT_STOPPED = "The drive input stopped."
NO_READING = "The ultrasonic sensor has no current distance."
CALIBRATES = "The car calibrates itself now. STOP ends it."


def wheel_speeds(forward: float, sideways: float, turn: float) -> tuple[float, ...]:
    """Mix the three axes in motor order (front left, rear left, front right, rear right)."""
    if not all(math.isfinite(axis) for axis in (forward, sideways, turn)):
        raise ValueError("drive axes must be finite")
    forward, sideways, turn = (max(-1.0, min(axis, 1.0)) for axis in (forward, sideways, turn))
    turn *= TURN
    sideways_plus_turn, sideways_minus_turn = sideways + turn, sideways - turn
    wheels = (
        forward + sideways_plus_turn,
        forward - sideways_minus_turn,
        forward - sideways_plus_turn,
        forward + sideways_minus_turn,
    )
    peak = max(1.0, *(abs(speed) for speed in wheels))
    return tuple(speed / peak for speed in wheels)


def _max_speed(value) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("Max Speed must be a number")
    return round(max(MAX_SPEED_FLOOR, min(value, 1.0)), 3)


def load_max_speed() -> float:
    """The Max Speed that a person set (kept by the brain), else MAX_SPEED."""
    path = config.local_dir() / MAX_SPEED_FILE
    try:
        return _max_speed(config.parse_yaml(path.read_text())["max_speed"])
    except FileNotFoundError:
        return MAX_SPEED
    except (OSError, yaml.YAMLError, ValueError, TypeError, KeyError) as e:
        log.warning("%s: %r; Max Speed is %g %%", path, e, percent(MAX_SPEED))
        return MAX_SPEED


def percent(speed: float) -> float:
    """A speed for a sentence or an AI tool: 0.25 → 25."""
    pct = round(speed * 100, 1)
    return int(pct) if pct == int(pct) else pct


class RaspbotDesk:
    """Drives one Raspbot for the pages and AI tools. They share control, STOP, the freeze,
    and one speed: the Speed slider (0 … Max Speed, fractions of the program's cap).

    The AI moves the slider too (issue #665): it starts at AI_START_SPEED and chooses its speed up
    to Max Speed. Once the AI has driven, a person's slider value is the AI's limit, until the
    person moves the slider again or a new AI task starts.

    A page drives by sending its button again and again while it is held (every 100 ms). The
    first page to drive while nobody does has control, until it lets go or closes. When the
    driver's input stops for INPUT_TIMEOUT_S (a page that hangs, a lost Wi-Fi), the car stops.
    STOP stops the car and frees control. Every page that holds a button or a stick then, also one
    that was refused, must let go before it drives (a held button never starts the car again after
    STOP; issue #647)."""

    INPUT_TIMEOUT_S = 0.3
    TICK_S = 0.1

    def __init__(self, bot, speed: float = 0.5) -> None:
        self.bot = bot
        self.calibration = calibration.load(bot.name)  # what this car really does (issue #657)
        self.reserved = None  # the calibration, while it runs: only it drives and looks
        self.max_speed = load_max_speed()
        self.speed = round(max(0.0, min(float(speed), self.max_speed)), 3)
        self.person_limit: float | None = None  # a person's slider value: the AI's limit
        self._ai_tools: set[str] = set()  # the AI tools that drove so far (AI_TOOL)
        self.driver = None  # the page that drives, or None
        self.moving = ""  # the direction now, "" = stopped
        self._last_input = 0.0
        self.held: set = set()  # pages whose button or stick is held now, also the refused ones
        self._blocked: set = set()  # pages that held a button at STOP: they must let go first
        self._look = (0.0, 0.0)
        self._wheels = STOPPED_WHEELS
        self._changed = asyncio.Event()  # set when the wheels or a speed change (issue #460)
        self.stopped_by = ""  # the last STOP's page, for the status line
        self.stops = 0  # STOPs so far

    def status(self, page=None) -> dict:
        has = self.driver or self.reserved
        control = "free" if has is None else "you" if has is page else "other"
        msg = {
            "type": "raspbot_status",
            "name": self.bot.name,
            "fake": self.bot.is_fake,
            "connected": self.bot.connected,
            "moving": self.moving,
            "control": control,
            "camera": bool(self.bot.camera_port),
            "speed": self.speed,
            "max_speed": self.max_speed,
            "person_limit": self.person_limit,
            "pan_deg": round(self._look[0], 1),
            "tilt_deg": round(self._look[1], 1),
            "wheel_speeds": (
                self._wheels if self.bot.connected and not self.bot.drive_stop else STOPPED_WHEELS
            ),
            "distance_mm": (
                self.bot.distance_mm
                if self.bot.connected and not self.bot.obstacle_stop_mm
                else self.bot.shown_distance_mm
            ),
            "obstacle_stop_mm": self.bot.obstacle_stop_mm if self.bot.connected else None,
        }
        if not self.bot.connected:
            msg["message"] = getattr(self.bot, "said", "") or f"{self.bot.name} is not connected."
        return msg

    async def press(
        self,
        page,
        direction: str,
        stick: tuple[float, ...] | None = None,
        *,
        ai: bool = False,
        speed: float | None = None,
        steer: float = 0.0,
        most: float = 1.0,
    ) -> str:
        """Drive from a held button or stick. Return an empty string on success. `speed`: what the
        AI chose for the move that starts now (None: the speed as it is). `steer`: a turn during
        the move, to hold the direction: the wheel power that the left wheels get more than the
        right ones. So right is positive, forward and back. `steer_room` gives the limits.
        `most`: not faster than this now, and the Speed slider stays where it is."""
        if direction == "stick" and stick is not None:
            if len(stick) not in (2, 3):
                raise ValueError("expected two or three drive axes")
            forward, turn = stick[0], stick[-1]
            sideways = stick[1] if len(stick) == 3 else 0.0
        elif direction in DIRECTIONS:
            forward, sideways, turn = DIRECTIONS[direction]
        else:
            raise ValueError(f"unknown direction {direction!r}")
        wheel_speeds(forward, sideways, turn)  # a wrong number is refused before anything else
        self.held.add(page)
        if page in self._blocked:
            return "Let go of the button after STOP, then press again."
        if self.reserved not in (None, page):
            return CALIBRATES
        if self.driver is not None and self.driver is not page:
            return "Another page has control."
        if not self.bot.connected:
            return self.status()["message"]
        if sideways and not self.bot.mecanum:
            await self._halt()
            return "Deploy the current Raspbot program to drive sideways or diagonally."
        limit = self.bot.obstacle_stop_mm
        if ai and limit is None:
            return "Deploy the current Raspbot program before driving with AI."
        if (
            ai
            and self.driver is page
            and time.monotonic() - self._last_input > self.INPUT_TIMEOUT_S
        ):
            await self._halt()
            return INPUT_STOPPED
        if forward > 0:
            distance = self.bot.fresh_distance_mm
            if limit is not None and distance is not None and distance <= limit:
                await self._halt()
                return "The ultrasonic sensor sees an obstacle ahead."
            if ai and distance is None:
                await self._halt()
                return NO_READING
        if ai and self.driver is None:  # its move starts now; later only a person changes it
            self._start_ai_move(speed)
        if ai and self.speed == 0:
            await self._halt()
            return (
                "A person set the Speed slider to 0 %, so the Raspbot stands still. Only a person "
                "can raise it: ask for it."
            )
        if self.driver is None:
            self.driver = page
            log.info("raspbot: control taken by %s", "an AI tool" if ai else "a page")
        self._last_input = time.monotonic()
        self.moving = direction
        self._set_wheels(self._power(forward, sideways, turn, steer, min(self.speed, most)))
        await self.bot.drive(self._wheels, require_clear=ai)
        return ""

    def _power(
        self, forward: float, sideways: float, turn: float, steer: float, speed: float
    ) -> tuple[float, ...]:
        """Each wheel's power, with the car's calibration. No wheel gets more than the speed: to
        drive straight and to steer, one side gets less (issue #705)."""
        if sideways and not forward and speed:
            turn += steer / (2 * TURN * speed)
        wheels = wheel_speeds(forward, sideways, turn)
        if sideways:
            wheels = self._even_out(wheels, forward)
        power = tuple(wheel * speed for wheel in wheels)
        if not forward:
            return power  # a turn on the spot has no correction, as near an object in _even_out
        # How much more power the left wheels need than the right ones, in the drive's direction.
        # In a drive back, the car turns to the right when its left wheels are the slower ones.
        more = self.calibration.gap(max(abs(p) for p in power))
        more += steer if forward > 0 else -steer
        slower = (2, 3) if more > 0 else (0, 1)  # the right wheels, or the left ones
        even = tuple(
            p - math.copysign(min(abs(more), SLOWER_PART * abs(p)), p) if n in slower else p
            for n, p in enumerate(power)
        )
        if forward < 0 and math.fsum(even) > -0.02:
            return power  # a sharp curve back: it must not look like a drive forward to the car
        return even

    def steer_room(self, direction: str, speed: float) -> tuple[float, float]:
        """The lowest and the highest `steer` that a drive can do at this speed."""
        if KIND[direction] == "side":
            return -0.4 * speed, 0.4 * speed
        most, gap = SLOWER_PART * speed, self.calibration.gap(speed)
        return (-most - gap, most - gap) if direction == "forward" else (gap - most, gap + most)

    def _even_out(self, wheels: tuple[float, ...], forward: float) -> tuple[float, ...]:
        """A drive sideways with the calibration's factor for each wheel, never faster than 1. Near
        an object it has none: it could look like a drive forward to the program on the car, which
        then stops it."""
        if not forward:
            mm, limit = self.bot.fresh_distance_mm, self.bot.obstacle_stop_mm
            if mm is None or mm <= (limit or 0) + SIDE_CLEAR_MM:
                return wheels
        even = [w * f for w, f in zip(wheels, self.calibration.wheels, strict=True)]
        peak = max(1.0, *(abs(w) for w in even))
        return tuple(w / peak for w in even)

    @property
    def looks(self) -> tuple[float, float]:
        """Where the camera looks: left and up, degrees from the car's front."""
        return self._look

    async def look(self, page, pan: float, tilt: float, *, relative: bool = False) -> str:
        """Turn the camera (degrees from its centre). Any page that may drive, while no other page
        has control. It never takes control, and the freeze is for the wheels only: the camera
        stays where it was looking. Returns "" when sent, else why not."""
        if page in self._blocked:
            return "Let go of the stick after STOP, then move it again."
        if self.reserved not in (None, page):
            return CALIBRATES
        if self.driver is not None and self.driver is not page:
            return "Another page has control."
        if not self.bot.connected:
            return self.status()["message"]
        if relative:
            pan += self._look[0]
            tilt += self._look[1]
        else:
            pan, tilt = (max(-LOOK_MAX, min(float(value), LOOK_MAX)) for value in (pan, tilt))
        limited = tuple(
            max(low, min(float(value), high))
            for value, (low, high) in zip((pan, tilt), self.bot.look_limits, strict=True)
        )
        if relative and limited == self._look:
            return ""
        self._look = limited
        await self.bot.look(*limited)
        return ""

    def set_speed(self, speed: float) -> float:
        """A person moved the Speed slider: 0 (none) … Max Speed. A held button and an AI move take
        it at their next repeat (100 ms). Once the AI has driven, it is the AI's limit too."""
        self._change_speed(min(float(speed), self.max_speed))
        if self._ai_tools:
            self.person_limit = self.speed
        return self.speed

    def set_max_speed(self, max_speed: float) -> float:
        """A person set Max Speed, the limit for everyone (issue #665). The slider jumps down to it.
        Valid at once, and kept for the next start. No AI tool calls this."""
        self.max_speed = _max_speed(max_speed)
        self._change_speed(min(self.speed, self.max_speed))
        self._tell()
        log.info("raspbot: Max Speed is %g %%", percent(self.max_speed))
        path = config.local_dir() / MAX_SPEED_FILE
        tmp = path.with_suffix(".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(yaml.safe_dump({"max_speed": self.max_speed}))
            tmp.replace(path)
        except OSError as e:  # the new limit is valid; the next start has the old one
            log.warning("cannot save the Raspbot's Max Speed in %s: %s", path, e)
        return self.max_speed

    @property
    def ai_limit(self) -> float:
        """The fastest that the AI may drive now."""
        person = 1.0 if self.person_limit is None else self.person_limit
        return min(self.max_speed, person)

    def start_ai_task(self) -> None:
        """A new AI task: the AI starts slow, and a person's limit from before ends."""
        self.person_limit = None
        self._ai_tools.add(AI_TOOL.get())
        self._change_speed(min(AI_START_SPEED, self.ai_limit))

    def next_ai_speed(self) -> float:
        """The speed of this AI tool's next move when it chooses none."""
        speed = self.speed if AI_TOOL.get() in self._ai_tools else AI_START_SPEED
        return min(speed, self.ai_limit)

    def _start_ai_move(self, speed: float | None) -> None:
        tool = AI_TOOL.get()
        if tool not in self._ai_tools:
            self._ai_tools.add(tool)
            speed = AI_START_SPEED if speed is None else speed
        if speed is not None:
            self._change_speed(min(speed, self.ai_limit))

    def _change_speed(self, speed: float) -> None:
        speed = round(max(0.0, speed), 3)
        if speed != self.speed:
            self.speed = speed
            self._tell()

    async def release(self, page) -> None:
        """The page let go of every button (or closed): stop, and free control."""
        self.held.discard(page)
        self._blocked.discard(page)
        if self.driver is page:
            self.driver = None
            await self._halt()

    async def hold(self, page) -> None:
        """The page may not drive any more (May drive, the venue's motion rule; issue #624): if it
        drives, the robot holds still. It must let go of the button before it drives again."""
        if self.driver is page:
            self._blocked.add(page)
            self.driver = None
            await self._halt(always=True)

    async def stop(self, by: str = "") -> None:
        """STOP, from any page: the car stops now; every page that holds a button must let go
        and press again, not only the driver (issue #647)."""
        self._blocked |= self.held
        self.driver = self.reserved = None
        self.stopped_by = by
        self.stops += 1  # an AI task watches it: STOP on any page ends the task (issue #567)
        log.info("raspbot: STOP pressed%s", f" ({by})" if by else "")
        await self._halt(always=True)

    async def _halt(self, always: bool = False) -> None:
        if self.moving or always:
            self.moving = ""
            self._set_wheels(STOPPED_WHEELS)
            await self.bot.stop()

    def _set_wheels(self, wheels: tuple[float, ...]) -> None:
        if wheels != self._wheels:
            self._wheels = wheels
            self._tell()

    def _tell(self) -> None:
        """Something that the pages show changed: they get the status at once."""
        self._changed.set()
        self._changed = asyncio.Event()

    async def wait_change(self, timeout: float) -> None:
        """Wait until the wheel speeds, the speed or Max Speed change, or `timeout` seconds. The
        pages send the status at once, so the 3D wheels start and stop with the real ones (issue
        #460), and the Speed slider moves with the AI's speed (issue #665)."""
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._changed.wait(), timeout)

    async def tick(self) -> None:
        """The freeze: the driver's input stopped coming, so the car stops (it keeps control)."""
        if self.moving and time.monotonic() - self._last_input > self.INPUT_TIMEOUT_S:
            log.info("raspbot: input stopped, the car stops")
            await self._halt()

    async def run(self) -> None:
        while True:
            await asyncio.sleep(self.TICK_S)
            await self.tick()


def from_registry(registry) -> RaspbotDesk:
    """The first `kind: raspbot` device in devices.yaml, or the fake one when there is none (only
    with `lab-os serve --fake raspbot`: the plug-in is off without a device). The
    test mode (`lab-os serve --simulate`, issue #563): a fake one with that device's name."""
    from lab_os.plugins.raspbot.world import RoomRaspbot

    for d in registry.devices.values():
        if d.kind == "raspbot" and config.simulating():
            return RaspbotDesk(RoomRaspbot(d.name), d.speed)
        if d.kind == "raspbot":
            bot = TcpRaspbot(d.name, d.host or d.name, d.port or PORT, brain_key())
            return RaspbotDesk(bot, d.speed)
    return RaspbotDesk(RoomRaspbot())


def _summary(start: logparts.Start) -> logparts.Line | None:
    """The Raspbot's line in the startup summary (issue #593). None while its plug-in is off."""
    from lab_os.plugins.raspbot.page import RASPBOT

    if RASPBOT not in start.app:
        return None
    bot = start.app[RASPBOT].bot
    if isinstance(bot, TcpRaspbot):
        return logparts.Line("ok", "Raspbot", f"{bot.name} at {bot.host}:{bot.port}")
    if config.simulating():
        return logparts.Line("ok", "Raspbot", f"{bot.name} (simulated)")
    return logparts.Line("off", "Raspbot", "The fake one (--fake raspbot).")


# The Raspbot's part of the terminal log: its tag, colour and summary line (issue #593)
logparts.add_part(
    "RASPBOT",
    "fg_75",
    "lab_os.plugins.raspbot",  # every module of the plug-in (brain.py, checks.py too: issue #604)
    "lab_os.object_labels",
    basic="blue",
    summary=_summary,
)

ONBOARD_DIR = REPO_ROOT / "robots" / "raspbot"
SERVICE = "lab-os-raspbot"
HEALTH = "lab-os-health"  # the health log (lab_os_health.py), for raspbot1's stops
WIFI_FILES = ("lab-os-wifi.sh", "lab-os-wifi.service", "install-wifi.sh")


# Puts the brain's line (on stdin: a key never shows in a list of processes) into the keys file that
# lab_os_raspbot.py reads (KEYS_FILE). The other devices' lines stay. Only the user can read it.
KEY_SCRIPT = (
    "umask 077; f=~/.config/lab-os/raspbot-keys; mkdir -p ~/.config/lab-os && touch $f && "
    "read -r line && { grep -v '^brain ' $f; echo \"$line\"; } > $f.new && mv $f.new $f "
    "|| { echo fail key; exit 1; }"
)


def key_command(host: str) -> tuple[list[str], str]:
    """Copy the brain's key to the Raspbot: the command, and its stdin. Before deploy_commands."""
    return ["ssh", host, KEY_SCRIPT], f"brain {brain_key()}\n"


def deploy_commands(host: str) -> list[list[str]]:
    """rsync the program, the health log and their services to the Raspbot, then (re)start both
    services there. The program only listens: starting it never moves the car."""
    units = f"{SERVICE} {HEALTH}"
    start = (
        "mkdir -p ~/.config/systemd/user && "
        f"mv ~/lab-os/{SERVICE}.service ~/lab-os/{HEALTH}.service ~/.config/systemd/user/ && "
        "systemctl --user daemon-reload && "
        f"systemctl --user enable {units} && systemctl --user restart {units} && "
        f"sleep 1 && systemctl --user is-active {units}"
    )
    # the Wi-Fi files are only copied: install-wifi.sh needs sudo, once (docs/guides/raspbot.md)
    names = ["lab_os_raspbot.py", f"{SERVICE}.service", "lab_os_health.py", f"{HEALTH}.service"]
    names += WIFI_FILES
    files = [str(ONBOARD_DIR / n) for n in names]
    return [
        ["ssh", host, "mkdir -p ~/lab-os"],
        ["rsync", "-t", *files, f"{host}:lab-os/"],
        ["ssh", host, start],
    ]


def deploy(host: str = "raspbot1") -> int:
    """`lab-os raspbot deploy`: 0 when the program runs on the Raspbot."""
    key_cmd, key_line = key_command(host)
    for cmd, stdin in [(key_cmd, key_line), *((c, None) for c in deploy_commands(host))]:
        if subprocess.run(cmd, input=stdin, text=True).returncode != 0:
            print(f"Failed: {' '.join(cmd[:2])} … (docs/guides/raspbot.md)")
            return 1
    print(f"lab-os's program runs on {host}. Open the Raspbot Control page: /raspbot")
    return 0
