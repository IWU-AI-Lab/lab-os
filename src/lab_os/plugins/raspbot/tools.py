"""AI tools for the Raspbot, through the same controller and camera as the Raspbot Control page.
They read the Raspbot's robot profile (config/robots/raspbot.yaml, issue #565): raspbot_status
lists its skills, and a tool it has no skill for is refused. raspbot_find_object finds an object
by its name in the car's camera picture (issue #568): picture places only (no table map).

`RaspbotTools` is the car as a program's robot too (issue #566): `call("drive", ...)` does what
raspbot_drive does, with the same checks and the same log entry, so `run_program` drives it. A
drive takes a camera picture before and after (in the AI tool log).

The AI chooses its speed, up to Max Speed and a person's Speed slider (issue #665). No tool here
changes Max Speed: only a person does, on a page."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Annotated, Literal

from mcp.server.mcpserver import Context, Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from lab_os.asker import DRIVE_TAKEN, drive_taken
from lab_os.object_labels import shared_detector
from lab_os.plugins.base import NO_MOTION
from lab_os.plugins.raspbot.driver import RaspbotDesk, percent
from lab_os.robots.profiles import profile_for
from lab_os.tools import find_object as finder
from lab_os.tools.calllog import CallLog
from lab_os.tools.mcp_server import MOVE, READ, STOP, mark_ai_tool

Direction = Literal["forward", "back", "left", "right"]
DriveSeconds = Annotated[float, Field(gt=0, le=1, allow_inf_nan=False)]
SpeedPct = Annotated[float, Field(ge=1, le=100, allow_inf_nan=False)]
APPROACH_TIMEOUT_S = 10.0
PICTURE_WAIT_S = 3.0  # a drive's before and after picture: left out after this long
TOOLS = ("status", "camera", "find_object", "drive", "approach", "stop")
# each skill's MCP tool (config/robots/raspbot.yaml)
SKILL_TOOLS = {
    "camera": "raspbot_camera",
    "drive": "raspbot_drive",
    "turn": "raspbot_drive",
    "approach": "raspbot_approach",
}


class Refused(Exception):
    """The camera gave no picture, or the arguments are wrong: the message says why."""


class NoSkill(Refused):
    """A tool the car has no skill for (its profile)."""


class RaspbotTools:
    """The car's tools: status, camera, drive, approach, stop. Each call is logged."""

    def __init__(
        self,
        desk: RaspbotDesk,
        snapshot: Callable[[], Awaitable[bytes]],
        calls: CallLog,
        may_move: Callable[[], bool],
    ):
        self.desk, self.snapshot, self.calls, self.may_move = desk, snapshot, calls, may_move
        self.profile = profile_for(getattr(desk.bot, "model", "raspbot"))
        self.detector: Callable[[], object] = shared_detector  # find_object's (tests replace it)

    @property
    def name(self) -> str:
        return self.desk.bot.name

    max_speed_api = "/api/raspbot/max-speed"  # for the Max Speed box in AI Control's Task panel

    def start_task(self) -> None:
        """An AI task starts on the car."""
        self.desk.start_ai_task()

    robot_arg = None  # its MCP tools take no robot name: there is one car (issue #567)
    # The tools that only look (nothing moves): an AI task's recovery doesn't check them (#569)
    look_tools = frozenset(("raspbot_status", "raspbot_camera", "raspbot_find_object"))

    def ai_tools(self) -> list[str]:
        """The MCP tools for this car: its status, and one for each of its skills (its
        profile). An AI task offers only these (stop is the person's: STOP)."""
        out = ["raspbot_status"]
        for skill, tool in SKILL_TOOLS.items():
            if self.profile.has(skill) and tool not in out:
                out.append(tool)
        if self.profile.has("camera"):
            out.insert(out.index("raspbot_camera") + 1, "raspbot_find_object")
        return out

    def _need(self, skill: str, tool: str, args: dict) -> None:
        """Refuse a tool the Raspbot has no skill for (its profile)."""
        if not self.profile.has(skill):
            why = (
                f"{self.name} ({self.profile.title}) has no {skill} skill; its skills are "
                f"{', '.join(self.profile.skills) or 'none'}."
            )
            self.calls.write(tool, args, "refused", why)
            raise NoSkill(why)

    async def _move(
        self,
        direction: str,
        seconds: float,
        stops: int,
        *,
        approach: bool = False,
        speed_pct: float | None = None,
    ) -> dict:
        """`stops`: the car's STOP count when the call began. After a new STOP, nothing drives."""
        desk = self.desk
        speed = None if speed_pct is None else speed_pct / 100
        limit_before = desk.person_limit
        owner = object()
        until = time.monotonic() + seconds
        result = "time_limit" if approach else "done"
        message = ""
        started = False
        try:
            while True:
                now = time.monotonic()
                if not self.may_move():
                    result, message = "refused", NO_MOTION
                    break
                if drive_taken():  # issue #653
                    result, message = "stopped", DRIVE_TAKEN
                    break
                if desk.stops != stops or (started and desk.driver is not owner):
                    result, message = "stopped", "STOP ended the drive."
                    break
                if not desk.bot.connected:
                    result, message = "disconnected", desk.status()["message"]
                    break
                if started and desk.bot.drive_stop:
                    result = desk.bot.drive_stop
                    break
                if direction == "forward":
                    distance, limit = desk.bot.fresh_distance_mm, desk.bot.obstacle_stop_mm
                    if limit is not None and distance is not None and distance <= limit:
                        result = "obstacle"
                        break
                if now >= until:
                    break
                if desk.driver is owner and not desk.moving:
                    result, message = "stopped", "The drive input stopped."
                    break
                message = await desk.press(owner, direction, ai=True, speed=speed)
                if message:
                    result = "refused"
                    break
                started = True
                await asyncio.sleep(min(desk.TICK_S, max(0, until - time.monotonic())))
        finally:
            await desk.release(owner)
        out = {
            "result": result,
            "distance_mm": desk.bot.fresh_distance_mm,
            "message": message,
            "speed_pct": percent(desk.speed),
        }
        if started and (note := self._speed_note(speed, desk.person_limit != limit_before)):
            out["speed_note"] = note
        return out

    def _speed_note(self, asked: float | None, person_moved: bool) -> str:
        """Why the car did not drive at the speed that the AI chose, or ""."""
        desk = self.desk
        if not person_moved and (asked is None or asked <= desk.ai_limit):
            return ""
        limit = f"{percent(desk.ai_limit)} %"
        if desk.ai_limit < desk.max_speed:
            return (
                f"A person set the Speed slider to {limit}: you can't drive faster. If the task "
                "needs more speed, ask the person to raise the slider."
            )
        return (
            f"Max Speed is {limit}: you can't drive faster. If the task needs more speed, ask the "
            "person to raise Max Speed."
        )

    async def _picture(self) -> dict[str, bytes]:
        """The camera's picture for the log ({car: JPEG}), or none: it never holds a drive up."""
        if not self.profile.has("camera"):
            return {}
        try:
            return {self.name: await asyncio.wait_for(self.snapshot(), PICTURE_WAIT_S)}
        except (LookupError, TimeoutError, OSError):
            return {}

    async def _logged_move(self, tool: str, args: dict, direction: str, seconds: float, **kw):
        stops = self.desk.stops  # a STOP during the first picture ends it too (issue #625)
        before = await self._picture()
        out = await self._move(direction, seconds, stops, **kw)
        after = await self._picture()
        pictures = {}
        if before or after:
            pictures = {
                "before": self.calls.save_pictures("before", before),
                "after": self.calls.save_pictures("after", after),
            }
        self.calls.write(tool, args, out["result"], out, pictures)
        if pictures:
            out = out | {
                "pictures": {
                    when: [self.calls.picture_path(n) for n in names.values()]
                    for when, names in pictures.items()
                }
            }
        return out

    def _status(self) -> dict:
        """The car's status, with the speeds in percent, as the move tools take them."""
        status = self.desk.status()
        limit = status.pop("person_limit")
        return status | {
            "speed_pct": percent(status.pop("speed")),
            "max_speed_pct": percent(status.pop("max_speed")),
            "person_set_limit": limit is not None,
            "person_limit_pct": None if limit is None else percent(limit),
        }

    async def status(self) -> dict:
        status = self._status() | self.profile.summary()
        return self.calls.write("raspbot_status", {}, "ok", status)["result"]

    async def camera(self) -> dict:
        self._need("camera", "raspbot_camera", {})
        try:
            jpeg = await self.snapshot()
        except LookupError as e:
            self.calls.write("raspbot_camera", {}, "refused", str(e))
            raise Refused(str(e)) from e
        self.calls.write("raspbot_camera", {}, "ok", {"bytes": len(jpeg)})
        return {"camera": self.name, "image_jpeg": jpeg}

    async def find_object(self, label: str, camera: str | None = None) -> dict:
        """Find an object by its name in the car's camera picture: picture places only."""
        args = {"label": label}
        self._need("camera", "raspbot_find_object", args)
        try:
            if camera not in (None, self.name):
                raise Refused(f"{self.name} has one camera, its own: leave out camera")
            finder.check_label(label)
            jpeg = await self.snapshot()
            detector = await asyncio.to_thread(self.detector)
            out = await asyncio.to_thread(finder.look, detector, jpeg, label, self.name, None)
        except (LookupError, FileNotFoundError, finder.NotFound, Refused) as e:
            self.calls.write("raspbot_find_object", args, "refused", str(e))
            raise Refused(str(e)) from e
        return self.calls.write("raspbot_find_object", args, "ok", out)["result"]

    @staticmethod
    def _speed_arg(speed_pct: float | None) -> dict:
        """The speed as an argument ({} without one). Refused when it is wrong."""
        if speed_pct is None:
            return {}
        if not isinstance(speed_pct, int | float) or not 1 <= speed_pct <= 100:
            raise Refused(f"speed_pct {speed_pct!r}: give 1 to 100")
        return {"speed_pct": speed_pct}

    async def drive(
        self, direction: str, seconds: float = 0.5, speed_pct: float | None = None
    ) -> dict:
        speed = self._speed_arg(speed_pct)
        args = {"direction": direction, "seconds": seconds} | speed
        if direction not in ("forward", "back", "left", "right"):
            raise Refused(f"direction {direction!r}: give forward, back, left or right")
        if not isinstance(seconds, int | float) or not 0 < seconds <= 1:
            raise Refused(f"seconds {seconds!r}: give more than 0 and at most 1")
        self._need("turn" if direction in ("left", "right") else "drive", "raspbot_drive", args)
        return await self._logged_move("raspbot_drive", args, direction, seconds, **speed)

    async def approach(self, speed_pct: float | None = None) -> dict:
        speed = self._speed_arg(speed_pct)
        self._need("approach", "raspbot_approach", speed)
        return await self._logged_move(
            "raspbot_approach", speed, "forward", APPROACH_TIMEOUT_S, approach=True, **speed
        )

    async def stop(self) -> dict:
        await self.desk.stop("AI tool")
        return self.calls.write("raspbot_stop", {}, "ok", self._status())["result"]

    async def call(self, tool: str, **args) -> dict:
        """A tool by its name (status, camera, drive, approach, stop), for a program."""
        if tool not in TOOLS:
            raise Refused(f"{self.name} has no {tool} tool; its tools are {', '.join(TOOLS)}")
        return await getattr(self, tool)(**args)


def add_raspbot_tools(
    server: MCPServer,
    desk: RaspbotDesk,
    snapshot: Callable[[], Awaitable[bytes]],
    calls: CallLog,
    may_move: Callable[[], bool],
) -> RaspbotTools:
    """Register tools that share the page's controller and stream; returns the car's tools."""
    car = RaspbotTools(desk, snapshot, calls, may_move)

    async def run(tool: str, **args) -> dict:
        try:
            return await car.call(tool, **args)
        except NoSkill as e:
            raise ToolError(f"Refused: {e}") from e
        except Refused as e:
            raise ToolError(str(e)) from e

    @server.tool(annotations=READ)
    async def raspbot_status() -> dict:
        """Read the Raspbot's connection, control, motion, camera and front distance in mm,
        and its skills (drive, turn, approach, camera): a tool it has no skill for is refused.
        Also the speed (speed_pct), Max Speed (max_speed_pct: your limit, only a person changes
        it), and whether a person set your limit with the Speed slider (person_set_limit,
        person_limit_pct)."""
        return await run("status")

    @server.tool(annotations=READ)
    async def raspbot_camera() -> Image:
        """See one JPEG picture from the Raspbot's camera. Keep the robot still while looking."""
        return Image(data=(await run("camera"))["image_jpeg"], format="jpeg")

    @server.tool(annotations=READ)
    async def raspbot_find_object(label: str) -> dict:
        """Find an object by its name ("cup", "blue cube") in the Raspbot's camera picture, with
        the brain's object detector. Returns each match, the surest first, with its place in the
        picture ("picture_px", the box's middle, and "box_px"): this camera has no table map. A
        name the detector has no word for is refused with its words."""
        return await run("find_object", label=label)

    @server.tool(annotations=MOVE)
    async def raspbot_drive(
        ctx: Context,
        direction: Direction,
        seconds: DriveSeconds = 0.5,
        speed_pct: SpeedPct | None = None,
    ) -> dict:
        """Drive forward, back, left or right for up to one second, then stop.
        Check the camera and distance first. Back and turns need a person to check clearance.
        speed_pct: the speed, from 1 (slow) to Max Speed (raspbot_status). Without it, the speed
        stays as it is; you start at 25. A person can change the speed at any time, also during a
        move. You can't change Max Speed: when the task needs more speed, say so in words ("Please
        raise Max Speed to 60 %.")."""
        mark_ai_tool(ctx)
        return await run("drive", direction=direction, seconds=seconds, speed_pct=speed_pct)

    @server.tool(annotations=MOVE)
    async def raspbot_approach(ctx: Context, speed_pct: SpeedPct | None = None) -> dict:
        """Drive straight toward an object already aligned ahead. Stop at the front sensor's
        20 cm threshold, on loss of the reading, or after at most 10 seconds. Inspect the camera
        first. An obstacle result means the sensor saw an object, which may be a different one.
        speed_pct: as for raspbot_drive."""
        mark_ai_tool(ctx)
        return await run("approach", speed_pct=speed_pct)

    @server.tool(annotations=STOP)
    async def raspbot_stop() -> dict:
        """Press the Raspbot Control page's STOP, whoever has control."""
        return await run("stop")

    return car
