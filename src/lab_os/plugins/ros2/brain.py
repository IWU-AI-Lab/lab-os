"""The ROS 2 plug-in's hooks (issue #478). The shared code calls them through
`lab_os.plugins.ros2.PLUGIN`."""

from __future__ import annotations

import asyncio
from urllib.parse import quote

from aiohttp import web

from lab_os.plugins.base import Parts
from lab_os.plugins.ros2.driver import Ros2Desk, from_registry
from lab_os.plugins.ros2.fake import fake_desks
from lab_os.plugins.ros2.page import ROS2, add_ros2
from lab_os.plugins.ros2.tools import Ros2Tools, add_ros2_tools

_kept: set[asyncio.Task] = set()


def _fakes() -> list[Ros2Desk]:
    from lab_os import config
    from lab_os.devices import Registry, load_registry

    try:
        registry = load_registry()
    except (config.ConfigError, OSError, ValueError):  # no place: the fake's own settings
        registry = Registry()
    return fake_desks(registry)


def start(app: web.Application, parts: Parts) -> list[Ros2Tools]:
    """Their page's socket, their camera streams and their AI tools. No robot from `lab-os serve`
    (`--fake ros2`): the fake robots, each behind its own fake rosbridge."""
    add_ros2(app, parts.robots or _fakes())
    names = list(app[ROS2])
    tools = [
        Ros2Tools(desk, parts.calls.of(name, names), parts.motion_allowed)
        for name, desk in app[ROS2].items()
    ]
    add_ros2_tools(parts.server, tools)
    return tools


def top_speeds(name: str) -> dict[str, str]:
    """What Speed 100 % means: `max_linear` and `max_angular` of the device."""
    from lab_os.devices import load_registry
    from lab_os.plugins.ros2.driver import FAKE_SETTINGS, Settings

    device = load_registry().devices.get(name)
    s = Settings.from_pairs(device.ros2) if device is not None else FAKE_SETTINGS
    return {"Drive": f"{s.max_linear:g} m/s", "Turn": f"{s.max_angular:g} rad/s"}


def connect(registry) -> list[Ros2Desk]:
    """Every robot of devices.yaml (`lab-os serve`); in the test mode, a fake one for each."""
    return from_registry(registry)


def _desks(app: web.Application) -> list[Ros2Desk]:
    return list(app[ROS2].values()) if ROS2 in app else []


async def stop(app: web.Application, robot: str) -> None:
    mine = [d for d in _desks(app) if robot in ("", d.name)]
    await asyncio.gather(*(d.stop("the brain") for d in mine))


def _card(desk: Ros2Desk) -> dict:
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
    return {
        "id": s["name"],
        "name": s["name"],
        "kind": "robot",
        "connected": s["connected"],
        "what": "",
        "panel": panel,
    }


def diagnostics(app: web.Application) -> list[dict]:
    """A Diagnostics card for each robot: the connection, the stop check, the distance and the
    battery."""
    return [_card(desk) for desk in _desks(app)]


def _real(app: web.Application) -> list[Ros2Desk]:
    """The real robots that are connected now."""
    return [d for d in _desks(app) if not d.is_fake and d.connected]


def cameras(app: web.Application) -> list[dict]:
    """The camera of each real robot on the Cameras page, while it is connected."""
    return [
        {
            "id": f"{desk.name}-cam",
            "names": [desk.name],
            "title": f"{desk.name}'s camera",
            "known": True,
            "stream": f"/api/ros2/camera.mjpg?robot={quote(desk.name)}",
        }
        for desk in _real(app)
        if desk.robot.settings.camera
    ]


def live(app: web.Application, registry) -> list[dict]:
    """The real robots on the live device list, each one while its rosbridge is connected (as the
    Raspbot's: a fake robot is not a device)."""
    out = []
    for desk in _real(app):
        dev = registry.devices.get(desk.name)
        out.append(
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
        )
    return out


def simulate(app: web.Application, unplugged: set[str]) -> None:
    """The test mode: each fake rosbridge answers unless the Simulation page unplugged its robot."""
    for desk in _desks(app):
        fake, off = desk.fake_bridge, desk.name in unplugged
        if fake is None or off == (not fake.up):
            continue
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
