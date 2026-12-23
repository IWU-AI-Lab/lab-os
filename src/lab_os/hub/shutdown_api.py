"""Shut down and restart from the hub (/api/shutdown, /api/restart, quick job 6), and what every
page hears when the brain stops.
"""

import asyncio
import logging

from aiohttp import web

from lab_os.hub.app_state import BRAIN, RESTART
from lab_os.hub.hub_devices import HUB_DEVICES, DeviceError, clean_name
from lab_os.hub.live import LIVE_MODE
from lab_os.teleop.loop import TeleopLoop
from lab_os.teleop.server import (
    LOOP,
    OFF_TELL_S,
    OFF_TOLD,
    OUTBOX,
    SHUTDOWN,
    brain_off_message,
    close_sockets,
    is_local,
)

log = logging.getLogger(__name__)


# ---------- shut down from the hub (quick job 6) ----------
SHUTDOWN_DELAY_S = 0.5  # time for "lab-os is off" to reach every page before the sockets close


def _shutdown_check(request: web.Request) -> str | None:
    """Why this page may not shut lab-os down, or None."""
    if not is_local(request):
        return "lab-os can be shut down only from the brain's computer."
    return None


def _limp_arms(loop: TeleopLoop) -> list[str]:
    """The arms that go limp when lab-os lets go (an SO-101: its torque switches off)."""
    return [
        each.arm.name
        for each in (loop, loop.left)
        if each and each.arm_connected and getattr(each.arm, "limp_on_close", False)
    ]


def _shutdown_warning(loop: TeleopLoop) -> str | None:
    """What happens to the arms, when it matters: an SO-101 goes limp (its torque switches off)."""
    limp = _limp_arms(loop)
    if not limp:
        return None
    if len(limp) == 1:
        return (
            f"{limp[0]} goes limp: if it's lifted, it drops. Put it down (home) or hold it first."
        )
    return (
        f"{' and '.join(limp)} go limp: if one is lifted, it drops. "
        "Put them down (home) or hold them first."
    )


async def api_shutdown_get(request: web.Request) -> web.Response:
    why = _shutdown_check(request)
    loop = request.app[LOOP]
    return web.json_response(
        {
            "allowed": why is None,
            "why_not": why,
            "warning": _shutdown_warning(loop),
            "limp": _limp_arms(loop),  # the confirmation names them on its button too
        }
    )


async def api_shutdown(request: web.Request) -> web.Response:
    """Shut down: stop any move now, tell every page lab-os is off, then stop the server the way
    Ctrl+C does; `lab-os serve`'s cleanup then lets go of the arm (lab_os.cli)."""
    return await _stop_brain(request, restart=False)


async def api_restart(request: web.Request) -> web.Response:
    """Restart (quick job 38): as a shutdown, then `lab-os serve` starts again with the same
    options (lab_os.cli), so settings that apply on a restart take effect. Pages reload by
    themselves once it's back."""
    return await _stop_brain(request, restart=True)


async def _stop_brain(request: web.Request, restart: bool) -> web.Response:
    why = _shutdown_check(request)
    if why:
        raise web.HTTPForbidden(text=why)
    try:
        body = await request.json()
        by = clean_name(str(body.get("from") or ""))
    except (ValueError, AttributeError, DeviceError):
        by = ""
    return web.json_response(await stop_brain(request.app, restart, by))


async def stop_brain(app: web.Application, restart: bool, by: str = "", asker: str = "") -> dict:
    """Shut down or restart (the hub's buttons, and the MCP tools, quick job 80)."""
    what = "restarting" if restart else "shutting down"
    log.warning("%s: asked %s (%s)", what, asker or "from the hub", by or "no device name")
    app[LOOP].shut_down(f"lab-os is {what}")  # and nothing moves again (quick job 44)
    app[RESTART]["asked"] = restart
    await _tell_off(app, brain_off_message(by, restart))
    asyncio.get_running_loop().call_later(SHUTDOWN_DELAY_S, app[SHUTDOWN].set)
    return {"ok": True, "message": f"lab-os is {what}."}


async def _tell_off(app: web.Application, msg: dict) -> None:
    """Tell every page lab-os is off (or restarting): teleop, monitor, AI Control and the hubs."""
    app[OFF_TOLD]["told"] = True
    app[OUTBOX].put_nowait(msg)
    await app[HUB_DEVICES].tell_all(msg)


async def _tell_off_on_stop(app: web.Application) -> None:
    """The server stops without Shut down (Ctrl+C in the brain's terminal): the pages say "lab-os
    is off" as for Shut down, not only a grey core (quick job 64). Runs before the sockets close."""
    if not app[OFF_TOLD]["told"]:
        log.warning("stopping (Ctrl+C): telling every page lab-os is off")
        await _tell_off(app, brain_off_message())
        await asyncio.sleep(OFF_TELL_S)


async def _close_hub_pages(app: web.Application) -> None:
    """The server stops: close the hub pages', the voice's and the live mode's WebSockets at once
    (quick job 44), as the teleop server does with its own."""
    hub = [w.ws for w in app[HUB_DEVICES].windows.values()]
    voice = [link.ws for link in app[BRAIN].voice.links]
    await close_sockets(hub + voice + list(app[LIVE_MODE].sockets))


def add_routes(app: web.Application) -> None:
    app.router.add_get("/api/shutdown", api_shutdown_get)
    app.router.add_post("/api/shutdown", api_shutdown)
    app.router.add_post("/api/restart", api_restart)
