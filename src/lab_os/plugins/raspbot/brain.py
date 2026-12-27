"""The Raspbot plug-in's hooks (issue #477): what it adds to the brain, the setup and the command
line. The shared code calls them through `lab_os.plugins.raspbot.PLUGIN`."""

import asyncio
from urllib.parse import quote

from aiohttp import web

from lab_os.plugins.base import Parts, devices_of
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk, from_registry
from lab_os.plugins.raspbot.page import CARS, add_raspbots
from lab_os.plugins.raspbot.tools import RaspbotTools, add_raspbot_tools


def start(app: web.Application, parts: Parts) -> list[RaspbotTools]:
    """Their pages, their camera relays and their AI tools. No robot from `lab-os serve`: the
    fake."""
    add_raspbots(app, parts.robots or [RaspbotDesk(FakeRaspbot())])
    names = list(app[CARS])
    tools = [
        RaspbotTools(
            car.desk,
            car.camera.snapshot,
            parts.calls.of(name, names),
            parts.motion_allowed,
            car.camera.stream,
        )
        for name, car in app[CARS].items()
    ]
    add_raspbot_tools(parts.server, tools)
    return tools


def connect(registry) -> list[RaspbotDesk]:
    """Every car of devices.yaml (`lab-os serve`)."""
    return from_registry(registry)


def top_speeds(_name: str) -> dict[str, str]:
    """What Speed 100 % means."""
    return {"Drive and turn": "the car program's own cap"}


def _desks(app: web.Application) -> list[RaspbotDesk]:
    return [car.desk for car in app[CARS].values()] if CARS in app else []


async def stop(app: web.Application, robot: str) -> None:
    mine = [d for d in _desks(app) if robot in ("", d.name)]
    await asyncio.gather(*(d.stop("the brain") for d in mine))


def _panel(desk: RaspbotDesk) -> dict:
    bot = desk.bot
    status = desk.status()
    return {
        "fake": bot.is_fake,
        "connected": bot.connected,
        "address": getattr(bot, "host", ""),
        "round_trip_ms": getattr(bot, "round_trip_ms", None),
        "message": status.get("message", ""),
        "pi": dict(getattr(bot, "pi", {}) or {}),
        "distance_mm": status.get("distance_mm"),
        "moving": status.get("moving", ""),
        "control": status.get("control", ""),
        "camera": status.get("camera", False),
        "speed": status.get("speed"),
    }


def diagnostics(app: web.Application) -> list[dict]:
    """A Diagnostics card for each car: the connection, the Pi's power, the distance and the
    control."""
    return [
        {
            "id": desk.name,
            "name": desk.name,
            "kind": "robot",
            "connected": desk.connected,
            "what": "",
            "panel": _panel(desk),
        }
        for desk in _desks(app)
    ]


def cameras(app: web.Application) -> list[dict]:
    """The camera of each connected car on the Cameras page: a stream through the brain."""
    return [
        {
            "id": f"{desk.name}-cam",
            "names": [desk.name],
            "title": f"{desk.name}'s camera",
            "known": True,
            "stream": f"/api/raspbot/camera.mjpg?robot={quote(desk.name)}",
        }
        for desk in _desks(app)
        if desk.connected and getattr(desk.bot, "camera_port", 0)
    ]


def live(app: web.Application, registry) -> list[dict]:
    """The real cars on the live device list, each one while it is connected."""
    out = []
    for desk in _desks(app):
        if desk.is_fake or not desk.connected:
            continue
        dev = registry.devices.get(desk.name)
        out.append(
            {
                "id": desk.name,
                "name": desk.name,
                "kind": "robot",
                "known": dev is not None,
                "what": " ".join((dev.notes if dev else "").split())[:140] or "Raspbot",
                "via": "network",
                "camera": bool(getattr(desk.bot, "camera_port", 0)),
                "model": "raspbot",
            }
        )
    return out


def simulate(app: web.Application, unplugged: set[str]) -> None:
    """The test mode: each fake car is connected unless the Simulation page unplugged it."""
    for desk in _desks(app):
        if isinstance(desk.bot, FakeRaspbot):
            desk.bot.connected = desk.name not in unplugged


def setup(registry, extras: bool = True) -> list:
    """`lab-os setup`: `ssh <name>` reaches each car of devices.yaml."""
    from lab_os.plugins.raspbot.checks import check_raspbot_ssh

    lines = []
    for d in devices_of(registry, "raspbot"):
        lines += check_raspbot_ssh(d.name, d.host)
    return lines


def which_car(registry, name: str | None) -> str:
    """The car that `lab-os raspbot deploy` is for. ValueError: it needs a name, or this one is not
    in devices.yaml (issue #781)."""
    names = [d.name for d in devices_of(registry, "raspbot")]
    if not names:
        raise ValueError("There is no Raspbot in devices.yaml. Add it first.")
    listed = "\n".join(f"  lab-os raspbot deploy {n}" for n in names)
    if name and name not in names:
        raise ValueError(
            f"There is no Raspbot called {name} in devices.yaml. Run one of:\n{listed}"
        )
    if name or len(names) == 1:
        return name or names[0]
    raise ValueError(f"Which Raspbot? Run one of:\n{listed}")


def commands(sub) -> dict:
    """`lab-os raspbot deploy`."""
    rb = sub.add_parser(
        "raspbot",
        help="deploy: copy lab-os's program to the Raspbot and (re)start it there; the car does "
        "not move (docs/guides/raspbot.md)",
    )
    rb.add_argument("action", choices=["deploy"])
    rb.add_argument(
        "name",
        nargs="?",
        help="the Raspbot's name in devices.yaml (raspbot2), which is also its ssh name; not "
        "needed when there is only one",
    )
    rb.add_argument("--config", help="the place's config folder (docs/dev/places.md)")

    def run(args) -> int:
        from lab_os.devices import load_registry
        from lab_os.plugins.raspbot.driver import deploy
        from lab_os.teleop.cli import use_config

        use_config(args)  # the place's .env has the brain's key
        try:
            car = which_car(load_registry(), args.name)
        except ValueError as e:
            print(e)
            return 1
        return deploy(car)

    return {"raspbot": run}
