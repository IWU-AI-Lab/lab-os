"""The ROS 2 Control page (issue #478): drive a robot with a ROS 2 driver from a browser.

GET /ros2                   the page: Drive (hold a button), Speed, STOP, the camera, the readings
WS  /ws/ros2                the page's buttons → lab_os.plugins.ros2.driver.Ros2Desk; status at 5 Hz
GET /api/ros2/camera.mjpg   the robot's camera topic as MJPEG (the page needs no route to the robot)
GET /api/ros2/status        the status once (the 3D model reads its URDF from it)

Messages (docs/dev/protocol.md → "The ROS 2 Control page"): {"type": "drive", "dir": "forward" |
"back" | "left" | "right"} again every 100 ms while a button is held, {"type": "release"},
{"type": "set_speed", "speed": 0 … 1}. The brain sends {"type": "ros2_status",
...} and {"type": "error", "message": ...}.

More than one robot (issue #781): `?robot=<name>` in each address says which one, as for the Raspbot
(`plugins/robot_pages.py`). The status's "robots" lists them for the page's Robot list.

Who may drive: the same rule as the Raspbot. A page on this computer, or on a screen that may drive
this robot, drives the real robot; any other page watches. An open page follows a change of
May drive at once (issue #624). While the venue does not permit motion, no page drives.
The fake robot may be driven from anywhere. STOP and Resume come over /ws, as from every page
(`lab_os.stop_desk`, issue #750).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging

from aiohttp import WSMsgType, web

from lab_os.plugins.base import NO_MOTION, WhichRobot
from lab_os.plugins.robot_pages import http_robot, no_robot, page_robot, robot_list
from lab_os.plugins.ros2.driver import Ros2Desk
from lab_os.teleop.server import (
    MOTION_ALLOWED,
    SPEED_DESK,
    add_robot_page,
    remove_robot_page,
    robot_may_drive,
)

log = logging.getLogger(__name__)

ROS2 = web.AppKey("ros2", dict)  # every ROS 2 robot's Ros2Desk by its name
STATUS_S = 0.2


async def ros2_ws(request: web.Request) -> web.WebSocketResponse:
    try:
        desk = page_robot(request.app[ROS2], request)
    except WhichRobot as e:
        return await no_robot(request, request.app[ROS2], e)
    ws = web.WebSocketResponse(heartbeat=5.0)
    await ws.prepare(request)

    def may_drive() -> bool:
        return robot_may_drive(request, desk.name, desk.is_fake)

    async def check_drive() -> None:
        if not may_drive():
            await desk.hold(ws)

    async def send_status():
        while not ws.closed:
            msg = desk.status(ws) | {"may_drive": may_drive()}
            msg["robots"] = robot_list(request.app[ROS2])  # the Robot list
            msg["speeds"] = [request.app[SPEED_DESK].state(desk.name)]  # the slider and the box
            if not msg["may_drive"]:
                msg["page_address"] = request.remote or ""
            await ws.send_json(msg)
            await asyncio.sleep(STATUS_S)

    status = asyncio.create_task(send_status())
    add_robot_page(request, ws, check_drive)
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                raw = json.loads(msg.data)
                kind = raw.get("type")
                if kind == "set_speed" and may_drive():
                    desk.set_speed(float(raw["speed"]))
                elif kind == "release":  # also from a page that just became view-only
                    await desk.release(ws)
                elif kind == "drive":
                    desk.held.add(ws)  # also when it is refused below: STOP needs a new press
                    if not may_drive():
                        why = "View only."
                    elif not request.app[MOTION_ALLOWED]():
                        await desk.hold(ws)
                        why = NO_MOTION
                    else:
                        why = await desk.press(ws, str(raw.get("dir")))
                    if why:
                        await ws.send_json({"type": "error", "message": why})
            except (ValueError, TypeError, AttributeError, KeyError) as e:
                log.warning("%s: the page: ignored a bad message: %s", desk.name, e)
    finally:
        remove_robot_page(request.app, ws)
        status.cancel()
        await desk.release(ws)  # the driver's page closed: a zero velocity
    return ws


async def ros2_camera(request: web.Request) -> web.StreamResponse:
    """The robot's camera topic as MJPEG: each new picture that rosbridge sends."""
    robot = http_robot(request.app[ROS2], request).robot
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
    return web.json_response(http_robot(request.app[ROS2], request).status())


async def _end(desk: Ros2Desk) -> None:
    with contextlib.suppress(Exception):
        await desk.stop("the brain")


async def _close(desk: Ros2Desk) -> None:
    with contextlib.suppress(Exception):
        await desk.robot.bridge.close()
    if desk.fake_bridge is not None:
        await desk.fake_bridge.close()


async def _tasks(app: web.Application):
    desks = list(app[ROS2].values())
    for desk in desks:
        if desk.fake_bridge is not None:
            desk.robot.bridge.url = desk.robot.url = await desk.fake_bridge.start()
    tasks = [asyncio.create_task(w) for d in desks for w in (d.run(), d.robot.run())]
    yield
    await asyncio.gather(*map(_end, desks))  # no robot waits for another one
    for t in tasks:
        t.cancel()
    await asyncio.gather(*map(_close, desks))


def add_ros2(app: web.Application, robots: list[Ros2Desk]) -> None:
    app[ROS2] = {desk.name: desk for desk in robots}
    app.router.add_get("/ws/ros2", ros2_ws)
    app.router.add_get("/api/ros2/camera.mjpg", ros2_camera)
    app.router.add_get("/api/ros2/status", ros2_status)
    app.cleanup_ctx.append(_tasks)
