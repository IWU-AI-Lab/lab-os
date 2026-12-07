"""The ROS 2 Control page (issue #478): drive a robot with a ROS 2 driver from a browser.

GET /ros2                   the page: Drive (hold a button), Speed, STOP, the camera, the readings
WS  /ws/ros2                the page's buttons → lab_os.plugins.ros2.driver.Ros2Desk; status at 5 Hz
GET /api/ros2/camera.mjpg   the robot's camera topic as MJPEG (the page needs no route to the robot)
GET /api/ros2/status        the status once (the 3D model reads its URDF from it)

Messages (docs/dev/protocol.md → "The ROS 2 Control page"): {"type": "drive", "dir": "forward" |
"back" | "left" | "right"} again every 100 ms while a button is held, {"type": "release"},
{"type": "stop"}, {"type": "set_speed", "speed": 0 … 1}. The brain sends {"type": "ros2_status",
...} and {"type": "error", "message": ...}.

Who may drive: the same rule as the Raspbot. A page on this computer, or from an address in
`drive_from`, drives the real robot; any other page watches and can STOP. An open page follows a
change of May drive at once (issue #624). While the venue does not permit motion, no page drives.
The fake robot may be driven from anywhere.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging

from aiohttp import WSMsgType, web

from lab_os.activity import note
from lab_os.plugins.base import NO_MOTION
from lab_os.plugins.ros2.driver import Ros2Desk
from lab_os.plugins.ros2.fake import FakeRosbridge
from lab_os.teleop.server import (
    DRIVE_FROM,
    MOTION_ALLOWED,
    ROBOT_PAGES,
    is_local,
    stop_programs,
)

log = logging.getLogger(__name__)

ROS2 = web.AppKey("ros2", Ros2Desk)
FAKE = web.AppKey("ros2_fake", FakeRosbridge)
STATUS_S = 0.2


def may_drive(request: web.Request) -> bool:
    desk = request.app[ROS2]
    return desk.robot.is_fake or is_local(request) or request.remote in request.app[DRIVE_FROM]


async def ros2_ws(request: web.Request) -> web.WebSocketResponse:
    desk = request.app[ROS2]
    ws = web.WebSocketResponse(heartbeat=5.0)
    await ws.prepare(request)

    async def check_drive() -> None:
        if not may_drive(request):
            await desk.hold(ws)

    async def send_status():
        while not ws.closed:
            msg = desk.status(ws) | {"may_drive": may_drive(request)}
            if not msg["may_drive"]:
                msg["page_address"] = request.remote or ""
            await ws.send_json(msg)
            await asyncio.sleep(STATUS_S)

    status = asyncio.create_task(send_status())
    request.app[ROBOT_PAGES][ws] = check_drive
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                raw = json.loads(msg.data)
                kind = raw.get("type")
                if kind == "stop":  # any page, watchers too
                    who = str(raw.get("device") or "")[:32]
                    stop_programs(request.app, who)  # first: it never waits for this robot
                    await desk.stop(who)
                    note(
                        request.app,
                        f"STOP pressed for {desk.name} on {who or request.remote}",
                        "stop",
                    )
                elif kind == "set_speed" and may_drive(request):
                    desk.set_speed(float(raw["speed"]))
                elif kind == "release":  # also from a page that just became view-only
                    await desk.release(ws)
                elif kind == "drive":
                    desk.held.add(ws)  # also when it is refused below: STOP needs a new press
                    if not may_drive(request):
                        why = "View only."
                    elif not request.app[MOTION_ALLOWED]():
                        await desk.hold(ws)
                        why = NO_MOTION
                    else:
                        why = await desk.press(ws, str(raw.get("dir")))
                    if why:
                        await ws.send_json({"type": "error", "message": why})
            except (ValueError, TypeError, AttributeError, KeyError) as e:
                log.warning("ros2 page: ignored a bad message: %s", e)
    finally:
        request.app[ROBOT_PAGES].pop(ws, None)
        status.cancel()
        await desk.release(ws)  # the driver's page closed: a zero velocity
    return ws


async def ros2_camera(request: web.Request) -> web.StreamResponse:
    """The robot's camera topic as MJPEG: each new picture that rosbridge sends."""
    robot = request.app[ROS2].robot
    if not robot.settings.camera or not robot.connected:
        raise web.HTTPNotFound(text=f"{robot.name}'s camera is not there now.")
    try:
        jpeg, seq = await robot.next_jpeg(0, 3.0)
    except LookupError as e:
        raise web.HTTPBadGateway(text=str(e)) from None
    resp = web.StreamResponse(
        headers={
            "Content-Type": "multipart/x-mixed-replace; boundary=frame",
            "Cache-Control": "no-store",
        }
    )
    await resp.prepare(request)
    head = b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n"
    with contextlib.suppress(LookupError, ConnectionError, OSError):  # the page left, or no picture
        while True:
            await resp.write(head % len(jpeg) + jpeg + b"\r\n")
            jpeg, seq = await robot.next_jpeg(seq, 3.0)
    return resp


async def ros2_status(request: web.Request) -> web.Response:
    return web.json_response(request.app[ROS2].status())


async def _tasks(app: web.Application):
    desk = app[ROS2]
    fake = app.get(FAKE)
    if fake is not None:
        desk.robot.bridge.url = desk.robot.url = await fake.start()
    tasks = [asyncio.create_task(desk.run()), asyncio.create_task(desk.robot.run())]
    yield
    with contextlib.suppress(Exception):
        await desk.stop("the brain")
    for t in tasks:
        t.cancel()
    with contextlib.suppress(Exception):
        await desk.robot.bridge.close()
    if fake is not None:
        await fake.close()


def add_ros2(app: web.Application, desk: Ros2Desk, fake: FakeRosbridge | None = None) -> None:
    app[ROS2] = desk
    if fake is not None:
        app[FAKE] = fake
    app.router.add_get("/ws/ros2", ros2_ws)
    app.router.add_get("/api/ros2/camera.mjpg", ros2_camera)
    app.router.add_get("/api/ros2/status", ros2_status)
    app.cleanup_ctx.append(_tasks)
