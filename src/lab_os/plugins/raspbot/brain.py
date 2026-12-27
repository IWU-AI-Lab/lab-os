"""The Raspbot plug-in's hooks (issue #477): what it adds to the brain, the setup and the command
line. The shared code calls them through `lab_os.plugins.raspbot.PLUGIN`."""

from aiohttp import web

from lab_os.plugins.base import Parts
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk, from_registry
from lab_os.plugins.raspbot.page import CAMERA, RASPBOT, add_raspbot
from lab_os.plugins.raspbot.tools import RaspbotTools, add_raspbot_tools

CAMERA_ID = "raspbot1-cam"  # the Cameras page's name for the Raspbot's camera


def start(app: web.Application, parts: Parts) -> RaspbotTools:
    """Its pages, its camera relay and its AI tools. No robot from `lab-os serve`: the fake."""
    desk = parts.robot or RaspbotDesk(FakeRaspbot())
    add_raspbot(app, desk)
    return add_raspbot_tools(
        parts.server,
        desk,
        app[CAMERA].snapshot,
        parts.calls,
        parts.motion_allowed,
        app[CAMERA].stream,
    )


def connect(registry) -> RaspbotDesk:
    """The car of devices.yaml (`lab-os serve`)."""
    return from_registry(registry)


def top_speeds(_name: str) -> dict[str, str]:
    """What Speed 100 % means."""
    return {"Drive and turn": "the car program's own cap"}


async def stop(app: web.Application) -> None:
    desk = app.get(RASPBOT)
    if desk is not None:
        await desk.stop("the brain")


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
    """Its Diagnostics card: the connection, the Pi's power, the distance and the control."""
    desk = app.get(RASPBOT)
    if desk is None:
        return []
    panel = _panel(desk)
    name = desk.bot.name
    return [
        {
            "id": name,
            "name": name,
            "kind": "robot",
            "connected": panel["connected"],
            "what": "",
            "panel": panel,
        }
    ]


def cameras(app: web.Application) -> list[dict]:
    """Its camera on the Cameras page, while the car is connected: a stream through the brain."""
    desk = app.get(RASPBOT)
    bot = desk.bot if desk is not None else None
    if bot is None or not bot.connected or not getattr(bot, "camera_port", 0):
        return []
    return [
        {
            "id": CAMERA_ID,
            "names": [bot.name],
            "title": f"{bot.name}'s camera",
            "known": True,
            "stream": "/api/raspbot/camera.mjpg",
        }
    ]


def live(app: web.Application, registry) -> list[dict]:
    """The real car on the live device list while it is connected."""
    desk = app.get(RASPBOT)
    bot = desk.bot if desk is not None else None
    if bot is None or bot.is_fake or not bot.connected:
        return []
    dev = registry.devices.get(bot.name)
    return [
        {
            "id": bot.name,
            "name": bot.name,
            "kind": "robot",
            "known": dev is not None,
            "what": " ".join((dev.notes if dev else "").split())[:140] or "Raspbot",
            "via": "network",
            "camera": bool(getattr(bot, "camera_port", 0)),
            "model": "raspbot",
        }
    ]


def simulate(app: web.Application, unplugged: set[str]) -> None:
    """The test mode: the fake car is connected unless the Simulation page unplugged it."""
    desk = app.get(RASPBOT)
    if desk is not None and isinstance(desk.bot, FakeRaspbot):
        desk.bot.connected = desk.bot.name not in unplugged


def setup(registry, extras: bool = True) -> list:
    """`lab-os setup`: `ssh <name>` reaches each car of devices.yaml."""
    from lab_os.plugins.raspbot.checks import check_raspbot_ssh

    lines = []
    for d in registry.devices.values():
        if d.kind == "raspbot":
            lines += check_raspbot_ssh(d.name, d.host)
    return lines


def commands(sub) -> dict:
    """`lab-os raspbot deploy`."""
    rb = sub.add_parser(
        "raspbot",
        help="deploy: copy lab-os's program to the Raspbot and (re)start it there; the car does "
        "not move (docs/guides/raspbot.md)",
    )
    rb.add_argument("action", choices=["deploy"])
    rb.add_argument("--to", default="raspbot1", help="the Raspbot's ssh name (default raspbot1)")
    rb.add_argument("--config", help="the place's config folder (docs/dev/places.md)")

    def run(args) -> int:
        from lab_os.plugins.raspbot.driver import deploy
        from lab_os.teleop.cli import use_config

        use_config(args)  # the place's .env has the brain's key
        return deploy(args.to)

    return {"raspbot": run}
