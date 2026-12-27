"""AI tools for a ROS 2 robot (issue #478), through the same desk as the ROS 2 Control page.

They read the robot profile config/robots/ros2.yaml: ros2_status lists its skills, and a tool it
has no skill for is refused. `Ros2Tools` is the robot for `run_program` and AI tasks too (it has
`name`, `profile`, `call`, `ai_tools` and `robot_arg`, as the Raspbot's tools have).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Annotated, Literal

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from lab_os.permissions import PERMISSIONS
from lab_os.plugins.base import NO_MOTION, ROBOT_FIELD, WhichRobot, which_robot
from lab_os.plugins.ros2.driver import Ros2Desk
from lab_os.robots.profiles import profile_for
from lab_os.speeds import LIMITS
from lab_os.stops import MARKS
from lab_os.tools.calllog import CallLog
from lab_os.tools.mcp_server import MOVE, READ, STOP
from lab_os.tools.shots import Shot

Direction = Literal["forward", "back", "left", "right"]
DriveSeconds = Annotated[float, Field(gt=0, le=1, allow_inf_nan=False)]
RobotName = Annotated[str | None, Field(description=ROBOT_FIELD)]
TOOLS = ("status", "camera", "drive", "stop")
SKILL_TOOLS = {"camera": "ros2_camera", "drive": "ros2_drive", "turn": "ros2_drive"}
CHECK_WAIT_S = 3.0  # a drive waits this long for the stop check before the first move


class Refused(Exception):
    """The message says why."""


class Ros2Tools:
    def __init__(self, desk: Ros2Desk, calls: CallLog, may_move: Callable[[], bool]) -> None:
        self.desk, self.calls, self.may_move = desk, calls, may_move
        self.profile = profile_for("ros2")

    @property
    def name(self) -> str:
        return self.desk.name

    @property
    def connected(self) -> bool:
        return self.desk.robot.connected

    robot_arg = "robot"  # its MCP tools' argument that names it (issue #781)
    look_tools = frozenset(("ros2_status", "ros2_camera"))

    def look_now(self) -> list[tuple[str, dict]]:
        """The tool call for a new picture, for an AI that takes over a task (issue #711)."""
        return [("ros2_camera", {})] if self.profile.has("camera") else []

    def ai_tools(self) -> list[str]:
        out = ["ros2_status"]
        for skill, tool in SKILL_TOOLS.items():
            if self.profile.has(skill) and tool not in out:
                out.append(tool)
        return out

    def _need(self, skill: str, tool: str, args: dict) -> None:
        if not self.profile.has(skill):
            why = (
                f"{self.name} ({self.profile.title}) has no {skill} skill; its skills are "
                f"{', '.join(self.profile.skills) or 'none'}."
            )
            self.calls.write(tool, args, "refused", why)
            raise Refused(f"Refused: {why}")

    async def status(self) -> dict:
        status = self.desk.status() | self.profile.summary() | LIMITS.for_ai(self.name)
        return self.calls.write("ros2_status", {}, "ok", status)["result"]

    async def camera(self) -> dict:
        self._need("camera", "ros2_camera", {})
        try:
            jpeg = await self.desk.robot.snapshot()
        except LookupError as e:
            self.calls.write("ros2_camera", {}, "refused", str(e))
            raise Refused(str(e)) from e
        self.calls.write("ros2_camera", {}, "ok", {"bytes": len(jpeg)})
        return {"camera": self.name, "image_jpeg": jpeg}

    async def _move(self, direction: str, seconds: float) -> dict:
        desk = self.desk
        owner = object()
        stops = desk.stops  # a STOP during the stop check ends it too (issue #625)
        result, message, started = "done", "", False
        until = 0.0
        check_until = time.monotonic() + CHECK_WAIT_S
        try:
            while True:
                if not self.may_move():
                    result, message = "refused", NO_MOTION
                    break
                if why := PERMISSIONS.why_ended(desk.name):  # issues #653 and #777
                    result, message = "stopped", why
                    break
                ended = desk.stops != stops or MARKS.ended(desk.name)
                if ended or (started and desk.driver is not owner):
                    result, message = "stopped", "STOP ended the drive."
                    break
                if started and time.monotonic() >= until:
                    break
                message = await desk.press(owner, direction, ai=True)
                if message.startswith("Checking") and time.monotonic() < check_until:
                    await asyncio.sleep(desk.TICK_S)  # the stop check runs before the first move
                    continue
                if message:
                    result = "refused"
                    break
                if not started:
                    started, until = True, time.monotonic() + seconds
                await asyncio.sleep(min(desk.TICK_S, max(0, until - time.monotonic())))
        finally:
            await desk.release(owner)
        return {"result": result, "distance_mm": desk.robot.distance_mm, "message": message}

    async def drive(self, direction: str, seconds: float = 0.5) -> dict:
        args = {"direction": direction, "seconds": seconds}
        if direction not in ("forward", "back", "left", "right"):
            raise Refused(f"direction {direction!r}: give forward, back, left or right")
        if not isinstance(seconds, int | float) or not 0 < seconds <= 1:
            raise Refused(f"seconds {seconds!r}: give more than 0 and at most 1")
        self._need("turn" if direction in ("left", "right") else "drive", "ros2_drive", args)
        out = await self._move(direction, seconds)
        return self.calls.write("ros2_drive", args, out["result"], out)["result"]

    async def stop(self) -> dict:
        await self.desk.stop("AI tool")
        return self.calls.write("ros2_stop", {}, "ok", self.desk.status())["result"]

    async def call(self, tool: str, **args) -> dict:
        if tool not in TOOLS:
            raise Refused(f"{self.name} has no {tool} tool; its tools are {', '.join(TOOLS)}")
        with MARKS.request():  # an AI's request: a STOP ends it
            return await getattr(self, tool)(**args)


def add_ros2_tools(server: MCPServer, robots: list[Ros2Tools]) -> None:
    """Register the tools, one set for every ROS 2 robot: `robot` says which (issue #781)."""
    by_name = {r.name: r for r in robots}

    async def run(tool: str, robot: str | None, **args) -> dict:
        try:
            return await by_name[which_robot(by_name, robot, "ROS 2")].call(tool, **args)
        except WhichRobot as e:
            raise ToolError(f"Refused: {e}") from e
        except Refused as e:
            raise ToolError(str(e)) from e

    @server.tool(annotations=READ)
    async def ros2_status(robot: RobotName = None) -> dict:
        """Read the ROS 2 robot: its connection, control, motion, front distance in mm, battery
        in volts, whether it stops when the commands stop (stop_check), and its skills."""
        return await run("status", robot)

    @server.tool(annotations=READ)
    async def ros2_camera(robot: RobotName = None) -> Image:
        """See one JPEG picture from the ROS 2 robot's camera. Keep the robot still while
        looking."""
        r = await run("camera", robot)
        return Shot(r["image_jpeg"], r["camera"])

    @server.tool(annotations=MOVE)
    async def ros2_drive(
        direction: Direction, seconds: DriveSeconds = 0.5, robot: RobotName = None
    ) -> dict:
        """Drive the ROS 2 robot forward or back, or turn it left or right on the spot, for up to
        one second, then stop. Check the camera and the distance first."""
        return await run("drive", robot, direction=direction, seconds=seconds)

    @server.tool(annotations=STOP)
    async def ros2_stop(robot: RobotName = None) -> dict:
        """Stop the ROS 2 robot now, whoever has control. Only this robot stops. It does not press
        a person's STOP button, and it cannot press a Resume."""
        return await run("stop", robot)
