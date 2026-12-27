"""A robot with a ROS 2 driver, from the brain's side (issue #478), through rosbridge.

devices.yaml gives the robot's rosbridge address (`host`, `port`) and its `ros2:` settings
(`Settings`): the topics, the URDF and the top speeds. The brain publishes
`geometry_msgs/msg/Twist` on the drive topic (`cmd_vel`) and reads the camera
(`sensor_msgs/msg/CompressedImage`), the range (`sensor_msgs/msg/Range`), the battery
(`sensor_msgs/msg/BatteryState` or `std_msgs/msg/Float32`) and the odometry
(`nav_msgs/msg/Odometry`).

The safety layer stays the shared one (`Ros2Desk`, like the Raspbot's desk): one page drives at a
time, a page drives only while it sends its button again and again, the brain sends a zero velocity
when that input stops for INPUT_TIMEOUT_S, and STOP sends a zero velocity at once.

The robot's own driver must stop when the commands stop (a `cmd_vel` timeout): when the brain or
the Wi-Fi goes, nobody sends the zero. `Ros2Robot.stop_check` checks it before the first drive:
- with an `odom` topic: a short slow pulse, then no command. The odometry must show the motion
  and then the stop within `cmd_vel_timeout_s` (1 s when not given).
- with no `odom` topic: `cmd_vel_timeout_s` in devices.yaml says the lab checked it (a lab step).
- neither: lab-os does not drive the robot, and the page says why.
The check moves the robot, so it obeys the same rules as a drive (issue #629): letting go of the
button, closing the page and STOP cancel it with a zero velocity. The next press checks again.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import dataclasses
import logging
import math
import time
from dataclasses import dataclass

from lab_os import logparts
from lab_os.plugins.desk import Desk
from lab_os.plugins.ros2.rosbridge import Rosbridge
from lab_os.speeds import percent

log = logging.getLogger(__name__)

PORT = 9090  # rosbridge_server's default port
TWIST = "geometry_msgs/msg/Twist"
CAMERA_THROTTLE_MS = 100
RANGE_THROTTLE_MS = 100
BATTERY_THROTTLE_MS = 1000
ODOM_THROTTLE_MS = 50
FRESH_S = 1.5  # a reading older than this counts as no reading
# the stop check: a slow pulse (this part of the caps), then no command
CHECK_SPEED = 0.2  # not faster than the robot's speed limit (issue #776)
CHECK_PULSE_S = 0.4
CHECK_DEFAULT_TIMEOUT_S = 1.0
CHECK_MARGIN_S = 0.5
MOVING = 0.01  # m/s or rad/s: the odometry shows motion above this
DIRECTIONS = {"forward": (1, 0), "back": (-1, 0), "left": (0, 1), "right": (0, -1)}


@dataclass(frozen=True)
class Settings:
    """A ROS 2 robot's `ros2:` settings in devices.yaml. A topic "" = the robot has none."""

    cmd_vel: str = "/cmd_vel"
    camera: str = ""  # a sensor_msgs/msg/CompressedImage topic (JPEG)
    range: str = ""  # a sensor_msgs/msg/Range topic (the distance ahead)
    battery: str = ""  # a BatteryState (`voltage`) or Float32 (`data`) topic, in volts
    odom: str = ""  # a nav_msgs/msg/Odometry topic: the stop check measures with it
    urdf: str = ""  # the 3D model, a file in models/ ("models/raspbot/Raspbot-V2.urdf")
    max_linear: float = 0.2  # m/s at Speed 100 %
    max_angular: float = 1.0  # rad/s at Speed 100 %
    cmd_vel_timeout_s: float = 0.0  # the driver stops this long after the last command (0: unknown)

    @classmethod
    def from_pairs(cls, pairs: tuple[tuple[str, str], ...]) -> Settings:
        raw = dict(pairs)
        unknown = set(raw) - set(cls.__dataclass_fields__)
        if unknown:
            raise ValueError(f"unknown ros2 settings: {', '.join(sorted(unknown))}")
        out = {}
        for key, value in raw.items():
            kind = cls.__dataclass_fields__[key].type
            out[key] = float(value) if kind == "float" else str(value)
        s = cls(**out)
        for key in ("max_linear", "max_angular", "cmd_vel_timeout_s"):
            v = getattr(s, key)
            if not math.isfinite(v) or v < 0:
                raise ValueError(f"ros2 setting {key} must be a number of 0 or more")
        if s.urdf and (not s.urdf.startswith("models/") or ".." in s.urdf):
            raise ValueError("ros2 setting urdf must be a file in models/")
        return s

    @property
    def urdf_url(self) -> str:
        return f"/{self.urdf}" if self.urdf else ""


class Ros2Robot:
    """One robot through rosbridge: its drive topic, its readings and the stop check."""

    def __init__(self, name: str, url: str, settings: Settings, *, fake: bool = False) -> None:
        self.name, self.url, self.settings, self.is_fake = name, url, settings, fake
        self.bridge = Rosbridge(url)
        self.bridge.advertise(settings.cmd_vel, TWIST)
        self.jpeg, self.jpeg_at, self.jpeg_seq = b"", 0.0, 0
        self._jpeg_new = asyncio.Event()
        self.range_m: float | None = None
        self.range_at = 0.0
        self.battery_v: float | None = None
        self.battery_at = 0.0
        self.odom: tuple[float, float] | None = None  # (linear m/s, angular rad/s)
        self.odom_at = 0.0
        # the stop check: "" not done yet, "ok", or why the robot may not drive
        self.stop_check = ""
        # it failed because the robot's speed limit made the pulse too slow: a new limit clears it
        self.check_too_slow = False
        self._was_connected = False
        s = settings
        if s.camera:
            self.bridge.subscribe(s.camera, self._on_image, CAMERA_THROTTLE_MS)
        if s.range:
            self.bridge.subscribe(s.range, self._on_range, RANGE_THROTTLE_MS)
        if s.battery:
            self.bridge.subscribe(s.battery, self._on_battery, BATTERY_THROTTLE_MS)
        if s.odom:
            self.bridge.subscribe(s.odom, self._on_odom, ODOM_THROTTLE_MS)

    # ---- readings ----
    def _on_image(self, msg: dict) -> None:
        data = msg.get("data")
        if not isinstance(data, str):
            return
        with contextlib.suppress(ValueError):
            jpeg = base64.b64decode(data, validate=True)
            if jpeg[:2] == b"\xff\xd8":
                self.jpeg, self.jpeg_at, self.jpeg_seq = jpeg, time.monotonic(), self.jpeg_seq + 1
                self._jpeg_new.set()
                self._jpeg_new = asyncio.Event()

    def _on_range(self, msg: dict) -> None:
        r = msg.get("range")
        if isinstance(r, int | float) and math.isfinite(r):
            self.range_m, self.range_at = float(r), time.monotonic()

    def _on_battery(self, msg: dict) -> None:
        v = msg.get("voltage", msg.get("data"))
        if isinstance(v, int | float) and math.isfinite(v):
            self.battery_v, self.battery_at = float(v), time.monotonic()

    def _on_odom(self, msg: dict) -> None:
        try:
            twist = msg["twist"]["twist"]
            self.odom = (float(twist["linear"]["x"]), float(twist["angular"]["z"]))
            self.odom_at = time.monotonic()
        except (KeyError, TypeError, ValueError):
            return

    @property
    def connected(self) -> bool:
        now = self.bridge.connected
        if now != self._was_connected:
            self._was_connected = now
            if not now and self.stop_check == "ok":
                self.stop_check = ""  # another driver may run after the reconnect: check again
        return now

    def fresh(self, at: float) -> bool:
        return at > 0 and time.monotonic() - at <= FRESH_S

    @property
    def distance_mm(self) -> int | None:
        if self.range_m is None or not self.fresh(self.range_at):
            return None
        return round(self.range_m * 1000)

    @property
    def battery(self) -> float | None:
        return (
            self.battery_v if self.battery_v is not None and self.fresh(self.battery_at) else None
        )

    @property
    def camera(self) -> bool:
        return bool(self.settings.camera) and self.fresh(self.jpeg_at)

    async def next_jpeg(self, after: int, timeout: float) -> tuple[bytes, int]:
        """A camera picture newer than `after` (its number), or LookupError after `timeout`."""
        end = time.monotonic() + timeout
        while self.jpeg_seq <= after or not self.jpeg:
            left = end - time.monotonic()
            if left <= 0:
                raise LookupError(f"{self.name}'s camera sends no picture.")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._jpeg_new.wait(), left)
        return self.jpeg, self.jpeg_seq

    async def snapshot(self) -> bytes:
        if not self.settings.camera:
            raise LookupError(f"{self.name} has no camera topic in devices.yaml.")
        if self.camera:
            return self.jpeg
        return (await self.next_jpeg(self.jpeg_seq, 2.0))[0]

    # ---- driving ----
    async def drive(self, linear: float, angular: float) -> bool:
        msg = {
            "linear": {"x": float(linear), "y": 0.0, "z": 0.0},
            "angular": {"x": 0.0, "y": 0.0, "z": float(angular)},
        }
        return await self.bridge.publish(self.settings.cmd_vel, msg)

    async def stop(self) -> bool:
        return await self.drive(0.0, 0.0)

    async def check_stops(self, direction: str = "forward", limit: float = 1.0) -> str:
        """The stop check (see the module's text), with a slow pulse in the pressed direction, never
        above the robot's speed limit (`limit`). Sets and returns `stop_check`."""
        s, pulse = self.settings, min(CHECK_SPEED, limit)
        self.check_too_slow = False
        if not s.odom:
            self.stop_check = (
                "ok"
                if s.cmd_vel_timeout_s > 0
                else (
                    f"lab-os does not know if {self.name} stops when the commands stop. Give it "
                    "an odom topic, or check it in the lab and set cmd_vel_timeout_s in "
                    "devices.yaml (docs/dev/add-a-robot.md)."
                )
            )
            return self.stop_check
        wait_s = (s.cmd_vel_timeout_s or CHECK_DEFAULT_TIMEOUT_S) + CHECK_MARGIN_S
        try:
            start = time.monotonic()
            while not self.fresh(self.odom_at) and time.monotonic() - start < 1.0:
                await asyncio.sleep(0.05)
            if not self.fresh(self.odom_at):
                self.stop_check = f"No odometry comes on {s.odom}: lab-os cannot check the stop."
                return self.stop_check
            lin, ang = DIRECTIONS[direction]
            moved = False
            end = time.monotonic() + CHECK_PULSE_S
            while time.monotonic() < end:  # the pulse: slow, sent again and again
                await self.drive(lin * pulse * s.max_linear, ang * pulse * s.max_angular)
                await asyncio.sleep(0.1)
                moved = moved or max(map(abs, self.odom)) > MOVING
            # no command now: the robot's driver must stop by itself
            end = time.monotonic() + wait_s
            stopped = False
            while time.monotonic() < end:
                await asyncio.sleep(0.05)
                moved = moved or max(map(abs, self.odom)) > MOVING
                if moved and self.fresh(self.odom_at) and max(map(abs, self.odom)) <= MOVING:
                    stopped = True
                    break
            if not moved:
                self.stop_check = (
                    f"The odometry on {s.odom} showed no motion: lab-os cannot check the stop."
                )
                if pulse < CHECK_SPEED:
                    self.check_too_slow = True
                    self.stop_check += (
                        f" The speed limit of {percent(limit)} % can be too low for the check."
                    )
            elif not stopped:
                self.stop_check = (
                    f"{self.name}'s ROS 2 driver did not stop when the commands stopped. "
                    "lab-os does not drive it. Give the driver a cmd_vel timeout."
                )
            else:
                self.stop_check = "ok"
            if self.stop_check != "ok":
                log.warning("ros2: %s", self.stop_check)
            else:
                log.info("ros2: %s stops when the commands stop", self.name)
            return self.stop_check
        finally:
            await self.stop()  # the check always ends with a zero velocity

    async def run(self) -> None:
        await self.bridge.run()


class Ros2Desk(Desk):
    """Drives one ROS 2 robot for the pages and AI tools: control, STOP, the freeze and the Speed
    slider (0 … its limit, a fraction of the top speeds), also for an AI. The same rules as the
    Raspbot's desk: the first page to drive has control until it lets go or closes; a held
    button sends again every 100 ms; when the input stops for INPUT_TIMEOUT_S, the brain sends a
    zero velocity; after STOP, every page that holds a button then, also one that was refused,
    must let go before it drives or starts the stop check (issue #647)."""

    INPUT_TIMEOUT_S = 0.3
    TICK_S = 0.1

    def __init__(self, robot: Ros2Robot, speed: float = 0.5) -> None:
        self.robot = robot
        super().__init__(speed)
        self.moving = ""
        self._last_input = 0.0
        self._check: asyncio.Task | None = None
        # the page (or AI tool) whose press started the check, until it lets go: also after the
        # check ended, because its held button drives next
        self._check_by = None
        self.message = ""  # the last refusal, for the status

    @property
    def name(self) -> str:
        return self.robot.name

    @property
    def is_fake(self) -> bool:
        return self.robot.is_fake

    @property
    def mover(self) -> object | None:
        """The stop check moves the robot too, before anybody drives it."""
        checking = self._check is not None and not self._check.done()
        return self.driver or (self._check_by if checking else None)

    def status(self, page=None) -> dict:
        r = self.robot
        control = "free" if self.driver is None else "you" if self.driver is page else "other"
        connected = r.connected
        msg = {
            "type": "ros2_status",
            "name": r.name,
            "fake": r.is_fake,
            "connected": connected,
            "address": r.url,
            "moving": self.moving,
            "control": control,
            "speed": self.speed,
            "camera": r.camera,
            "distance_mm": r.distance_mm if connected else None,
            "battery_v": r.battery if connected else None,
            "stop_check": (
                "checking"
                if self._check and not self._check.done()
                else "ok"
                if r.stop_check == "ok"
                else "failed"
                if r.stop_check
                else "not_yet"
            ),
            "urdf": r.settings.urdf_url,
        }
        if not connected:
            msg["message"] = r.bridge.error or f"{r.name} is not connected."
        elif r.stop_check not in ("", "ok"):
            msg["message"] = r.stop_check
        return msg

    def _limit_changed(self) -> None:
        super()._limit_changed()
        if self.robot.check_too_slow:  # the next press checks again, with the new limit
            self.robot.stop_check, self.robot.check_too_slow = "", False

    async def press(self, page, direction: str, *, ai: bool = False) -> str:
        """Drive from a held button. Returns "" when it sent the command, else why not."""
        if direction not in DIRECTIONS:
            raise ValueError(f"unknown direction {direction!r}")
        r = self.robot
        self.held.add(page)
        if page in self._blocked:
            return "Let go of the button after STOP, then press again."
        if self.driver is not None and self.driver is not page:
            return "Another page has control."
        if not r.connected:
            return self.status()["message"]
        if r.stop_check != "ok":
            if self._check is None or self._check.done():
                if r.stop_check:  # failed before: it stays failed until a reconnect
                    return r.stop_check
                self._check = asyncio.create_task(r.check_stops(direction, self.limit))
                self._check_by = page
            return f"Checking that {r.name} stops when the commands stop…"
        speed = self.speed
        if speed == 0:
            return f"Set the {r.name} Speed above zero."
        if self.driver is None:
            self.driver = page
            log.info("ros2: control of %s taken by %s", r.name, "an AI tool" if ai else "a page")
        self._last_input = time.monotonic()
        self.moving = direction
        lin, ang = DIRECTIONS[direction]
        await r.drive(lin * speed * r.settings.max_linear, ang * speed * r.settings.max_angular)
        return ""

    async def release(self, page) -> None:
        """The page let go of every button (or closed): a zero velocity, and control is free. A
        stop check that its press started ends too."""
        self.held.discard(page)
        self._blocked.discard(page)
        checking = self._check_by is page and self._end_check()
        if self.driver is page:
            self.driver = None
        elif not checking:
            return
        await self._halt(always=checking)

    async def hold(self, page) -> None:
        """The page may not drive any more (May drive, the venue's motion rule; issue #624): if it
        drives, the robot holds still. It must let go of the button before it drives again."""
        checked = self._check_by is page
        if checked:
            self._end_check()
        if self.driver is page:
            self.driver = None
        elif not checked:
            return
        self._blocked.add(page)
        await self._halt(always=True)

    async def stop(self, by: str = "") -> bool | None:
        """A STOP button, or an AI's own stop: a zero velocity at once; every page that holds a
        button must let go first, not only the one that drove or started the stop check (issue
        #647)."""
        self.driver = None
        self._end_check()
        log.info("ros2: STOP pressed for %s%s", self.robot.name, f" ({by})" if by else "")
        return await self._halt(always=True)

    def _end_check(self) -> bool:
        """Cancel the stop check, which moves the robot too. Returns whether it still ran. The
        caller sends the zero velocity (the check's own end sends one too)."""
        self._check_by = None
        if self._check is None or self._check.done():
            return False
        self._check.cancel()
        return True

    async def _halt(self, always: bool = False) -> bool | None:
        """False: it was connected, and the zero velocity did not go out."""
        if self.moving or always:
            self.moving = ""
            connected = self.robot.connected
            return await self.robot.stop() or (False if connected else None)
        return None

    async def tick(self) -> None:
        """The freeze: the driver's input stopped coming, so the brain sends a zero velocity."""
        if self.moving and time.monotonic() - self._last_input > self.INPUT_TIMEOUT_S:
            log.info("ros2: input stopped, %s stops", self.robot.name)
            await self._halt()

    async def run(self) -> None:
        while True:
            await asyncio.sleep(self.TICK_S)
            await self.tick()


def from_registry(registry) -> Ros2Desk | None:
    """The first `kind: ros2` device in devices.yaml. The test mode (`lab-os serve --simulate`):
    None, so the plug-in starts its fake rosbridge with that device's name."""
    from lab_os import config

    for d in registry.devices.values():
        if d.kind == "ros2" and not d.off_limits:
            if config.simulating():
                return None
            url = f"ws://{d.host or d.name}:{d.port or PORT}"
            try:
                settings = Settings.from_pairs(d.ros2)
            except ValueError as e:
                raise ValueError(f"devices.yaml, {d.name}: {e}") from None
            return Ros2Desk(Ros2Robot(d.name, url, settings), d.speed)
    return None


def device_settings(registry) -> tuple[str, Settings, float]:
    """The fake's name, settings and speed: the first ROS 2 device's, or the fake's own. The fake
    driver always has odometry (on /odom when the device has none), so the stop check measures
    the fake driver's cmd_vel timeout."""
    for d in registry.devices.values():
        if d.kind == "ros2" and not d.off_limits:
            s = Settings.from_pairs(d.ros2)
            return d.name, dataclasses.replace(s, odom=s.odom or "/odom"), d.speed
    return "fake-ros2", FAKE_SETTINGS, 0.5


FAKE_SETTINGS = Settings(
    cmd_vel="/cmd_vel",
    camera="/image_raw/compressed",
    range="/ultrasonic",
    battery="/battery",
    odom="/odom",
    urdf="models/raspbot/Raspbot-V2.urdf",
    max_linear=0.2,
    max_angular=1.0,
    cmd_vel_timeout_s=0.5,
)


def _summary(start: logparts.Start) -> logparts.Line | None:
    """The ROS 2 robot's line in the startup summary (issue #604). None while its plug-in is off."""
    from lab_os import config
    from lab_os.plugins.ros2.page import ROS2

    if start.app is None or ROS2 not in start.app:
        return None
    robot = start.app[ROS2].robot
    if not robot.is_fake:
        return logparts.Line("ok", "ROS 2", f"{robot.name} at {robot.url}")
    if config.simulating():
        return logparts.Line("ok", "ROS 2", f"{robot.name} (simulated)")
    return logparts.Line("off", "ROS 2", "The fake one (--fake ros2).")


# The ROS 2 plug-in's part of the terminal log: its tag, colour and summary line (issue #604).
# The package's name covers every module of the plug-in.
logparts.add_part("ROS2", "fg_73", "lab_os.plugins.ros2", basic="cyan", summary=_summary)
