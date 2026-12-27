"""The ROS 2 plug-in's hooks (issue #478). The shared code calls them through
`lab_os.plugins.ros2.PLUGIN`."""

from __future__ import annotations

import asyncio

from aiohttp import web

from lab_os.plugins.base import Parts
from lab_os.plugins.ros2.driver import Ros2Desk, Ros2Robot, device_settings, from_registry
from lab_os.plugins.ros2.fake import FakeRosbridge
from lab_os.plugins.ros2.page import FAKE, ROS2, add_ros2
from lab_os.plugins.ros2.tools import Ros2Tools, add_ros2_tools

_kept: set[asyncio.Task] = set()


def fake_desk(registry=None) -> tuple[Ros2Desk, FakeRosbridge]:
    """A fake robot behind a fake rosbridge, with the first ROS 2 device's name and topics (or the
    fake's own). Its address is set when the brain starts the fake rosbridge."""
    if registry is None:
        from lab_os import config
        from lab_os.devices import Registry, load_registry

        try:
            registry = load_registry()
        except (config.ConfigError, OSError, ValueError):  # no place: the fake's own settings
            registry = Registry()
    name, settings, speed = device_settings(registry)
    fake = FakeRosbridge(settings)
    return Ros2Desk(Ros2Robot(name, "", settings, fake=True), speed), fake


def start(app: web.Application, parts: Parts) -> Ros2Tools:
    """Its page's socket, its camera stream and its AI tools. No robot from `lab-os serve`
    (`--fake ros2`, the test mode): the fake robot behind the fake rosbridge."""
    if parts.robot is not None:
        add_ros2(app, parts.robot)
    else:
        desk, fake = fake_desk()
        add_ros2(app, desk, fake)
    return add_ros2_tools(parts.server, app[ROS2], parts.calls, parts.motion_allowed)


def top_speeds(name: str) -> dict[str, str]:
    """What Speed 100 % means: `max_linear` and `max_angular` of the device."""
    from lab_os.devices import load_registry
    from lab_os.plugins.ros2.driver import FAKE_SETTINGS, Settings

    device = load_registry().devices.get(name)
    s = Settings.from_pairs(device.ros2) if device is not None else FAKE_SETTINGS
    return {"Drive": f"{s.max_linear:g} m/s", "Turn": f"{s.max_angular:g} rad/s"}


def connect(registry) -> Ros2Desk | None:
    """The robot of devices.yaml (`lab-os serve`); None in the test mode (then the fake)."""
    return from_registry(registry)


async def stop(app: web.Application) -> None:
    desk = app.get(ROS2)
    if desk is not None:
        await desk.stop("the brain")


def diagnostics(app: web.Application) -> list[dict]:
    """Its Diagnostics card: the connection, the stop check, the distance and the battery."""
    desk = app.get(ROS2)
    if desk is None:
        return []
    s = desk.status()
    panel = {
        "fake": s["fake"],
        "connected": s["connected"],
        "address": s["address"],
        "message": s.get("message", ""),
        "pi": {},  # the shared robot card (diagnostics.js) shows the robot's connection
        "ros2": {"stop_check": s["stop_check"], "battery_v": s["battery_v"]},
        "distance_mm": s["distance_mm"],
        "moving": s["moving"],
        "control": s["control"],
        "camera": s["camera"],
    }
    return [
        {
            "id": s["name"],
            "name": s["name"],
            "kind": "robot",
            "connected": s["connected"],
            "what": "",
            "panel": panel,
        }
    ]


def cameras(app: web.Application) -> list[dict]:
    """The real robot's camera on the Cameras page, while it is connected."""
    desk = app.get(ROS2)
    if desk is None or desk.robot.is_fake or not desk.robot.connected:
        return []
    if not desk.robot.settings.camera:
        return []
    return [
        {
            "id": f"{desk.name}-cam",
            "names": [desk.name],
            "title": f"{desk.name}'s camera",
            "known": True,
            "stream": "/api/ros2/camera.mjpg",
        }
    ]


def live(app: web.Application, registry) -> list[dict]:
    """The real robot on the live device list while rosbridge is connected (as the Raspbot's:
    the fake robot is not a device)."""
    desk = app.get(ROS2)
    if desk is None or desk.robot.is_fake or not desk.robot.connected:
        return []
    dev = registry.devices.get(desk.name)
    return [
        {
            "id": desk.name,
            "name": desk.name,
            "kind": "robot",
            "known": dev is not None,
            "what": " ".join((dev.notes if dev else "").split())[:140] or "ROS 2 robot",
            "via": "network",
            "camera": bool(desk.robot.settings.camera),
            "model": "ros2",
        }
    ]


def simulate(app: web.Application, unplugged: set[str]) -> None:
    """The test mode: the fake rosbridge answers unless the Simulation page unplugged the robot."""
    fake, desk = app.get(FAKE), app.get(ROS2)
    if fake is None or desk is None:
        return
    off = desk.name in unplugged
    if off != (not fake.up):
        task = asyncio.get_event_loop().create_task(fake.unplug(off))
        _kept.add(task)
        task.add_done_callback(_kept.discard)


def setup(registry, extras: bool = True) -> list:
    """`lab-os setup`: each ROS 2 device's `ros2:` settings in devices.yaml read without an error.
    The robot itself is checked on the ROS 2 Control page (its connection and its stop check)."""
    from lab_os.brain_setup import OK, TODO, Line
    from lab_os.plugins.ros2.driver import Settings

    lines = []
    for d in registry.devices.values():
        if d.kind != "ros2":
            continue
        try:
            Settings.from_pairs(d.ros2)
        except ValueError as e:
            lines.append(Line(TODO, f"ROS 2 robot {d.name}", f"devices.yaml: {e}"))
        else:
            lines.append(Line(OK, f"ROS 2 robot {d.name}", "its ros2 settings in devices.yaml"))
    return lines
