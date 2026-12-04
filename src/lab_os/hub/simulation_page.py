"""The Simulation page (`/simulation`, issue #564): only while the brain runs in the test mode
(`lab-os serve --simulate`). The builder chooses the fake devices and their screens, unplugs a
fake microphone or speaker, plugs the simulated robots and cameras in or out, and opens each fake
screen in a tab (`/simulation/screen?device=…&screen=…`) at its size. The fake devices:
lab_os.simulation.

GET  /simulation                 the page
GET  /simulation/screen          one fake screen: the hub as that device, at the screen's size
GET  /api/simulation             the presets, the fake devices, the robots and cameras
POST /api/simulation/devices     {"devices": [{name, screens: [{width, height}], mic, speaker}]}
POST /api/simulation/plug        {"name", "plugged"}: a robot or camera
POST /api/simulation/reset       clear the test mode's folder; start again from the real config
"""

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from aiohttp import web

from lab_os import config, simulation
from lab_os.devices import load_registry
from lab_os.hub.hub_devices import HUB_DEVICES
from lab_os.hub.live_devices import simulated_devices
from lab_os.hub.raspbot_page import RASPBOT
from lab_os.robots.fake import FakeArm
from lab_os.robots.raspbot import FakeRaspbot
from lab_os.teleop.server import LOOP

log = logging.getLogger(__name__)

PAGE = ("/simulation", "Simulation", "The test mode's fake devices, screen sizes and switches.")
WEB = "simulation.html"
SCREEN_WEB = "simulation-screen.html"
WEB_DIR = web.AppKey("simulation_web", Path)
REFRESH = web.AppKey("simulation_refresh", Callable)  # the live device list, looked at again


def apply(app: web.Application) -> None:
    """Make the brain match the page: a window for each fake screen, and each simulated arm and
    Raspbot plugged in or not (the teleop loop notices an unplugged arm as a real one)."""
    st = simulation.state()
    app[HUB_DEVICES].simulate(st.devices)
    loop = app[LOOP]
    for each in (loop, loop.left):
        arm = each.arm if each is not None else None
        if isinstance(arm, FakeArm):
            arm.plugged = arm.name not in st.unplugged
    desk = app.get(RASPBOT)
    if desk is not None and isinstance(desk.bot, FakeRaspbot):
        desk.bot.connected = desk.bot.name not in st.unplugged


def _robots(st: simulation.State) -> list[dict]:
    try:
        registry = load_registry()
    except (
        config.ConfigError,
        OSError,
        ValueError,
    ) as e:  # a broken devices.yaml: the page says so, the screens still work
        log.warning("simulation: %s", e)
        return []
    return [
        {"name": d.name, "kind": d.kind, "plugged": d.name not in st.unplugged}
        for d in simulated_devices(registry)
    ]


def _state(st: simulation.State) -> dict:
    return {
        "ok": True,
        "presets": list(simulation.PRESETS),
        "devices": [d.as_dict() for d in st.devices],
        "robots": _robots(st),
        "folder": str(simulation.path().parent),
    }


async def _changed(app: web.Application) -> None:
    apply(app)
    await app[HUB_DEVICES].broadcast()
    await app[REFRESH]()


async def _json(request: web.Request) -> dict:
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest(text="send a JSON object")
    return body


async def page(request: web.Request) -> web.FileResponse:
    return web.FileResponse(request.app[WEB_DIR] / WEB)


async def screen_page(request: web.Request) -> web.FileResponse:
    return web.FileResponse(request.app[WEB_DIR] / SCREEN_WEB)


async def api_state(request: web.Request) -> web.Response:
    return web.json_response(_state(simulation.state()))


async def api_devices(request: web.Request) -> web.Response:
    body = await _json(request)
    try:
        st = simulation.set_devices(body.get("devices"))
    except simulation.SimulationError as e:
        return web.json_response({"ok": False, "message": str(e)}, status=400)
    await _changed(request.app)
    return web.json_response(_state(st))


async def api_plug(request: web.Request) -> web.Response:
    body = await _json(request)
    name = str(body.get("name") or "")
    st = simulation.state()
    if name not in {r["name"] for r in _robots(st)}:
        return web.json_response({"ok": False, "message": f"{name} is not simulated."}, status=400)
    st = simulation.plug(name, body.get("plugged") is not False)
    log.info("simulation: %s %s", name, "plugged in" if name not in st.unplugged else "unplugged")
    await _changed(request.app)
    return web.json_response(_state(st))


async def api_reset(request: web.Request) -> web.Response:
    try:
        folder = simulation.reset()
    except simulation.SimulationError as e:
        return web.json_response({"ok": False, "message": str(e)}, status=400)
    await _changed(request.app)
    out = _state(simulation.state())
    out["message"] = f"Reset: {folder} is cleared. The test mode starts again from the real config."
    return web.json_response(out)


def add_routes(app: web.Application, hub_web_dir: Path, refresh: Callable[[], Awaitable]) -> None:
    """The page and its endpoints; call only in the test mode. `refresh` looks at the devices
    again (the hub's Devices panel and the Command Center get the change at once)."""
    app[WEB_DIR] = hub_web_dir
    app[REFRESH] = refresh
    app.router.add_get(PAGE[0], page)
    app.router.add_get("/simulation/screen", screen_page)
    app.router.add_get("/api/simulation", api_state)
    app.router.add_post("/api/simulation/devices", api_devices)
    app.router.add_post("/api/simulation/plug", api_plug)
    app.router.add_post("/api/simulation/reset", api_reset)
    apply(app)
