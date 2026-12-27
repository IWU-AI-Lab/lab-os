"""The hub devices' endpoints (/ws/hub-device, /api/hub-devices, /api/room/setup): open a module on
another screen (the data: hub/hub_devices.py).
"""

import asyncio
import logging

from aiohttp import web

from lab_os import simulation
from lab_os.hub.app_state import BRAIN
from lab_os.hub.hub_devices import (
    ADDRESS_PREFIX,
    HUB_DEVICES,
    UNNAMED_SETTINGS,
    DeviceError,
    screen_of,
)
from lab_os.hub.room import set_up as set_up_room
from lab_os.teleop.server import json_object

log = logging.getLogger(__name__)


async def api_hub_device_ws(request: web.Request) -> web.WebSocketResponse:
    return await request.app[HUB_DEVICES].connection(request)


async def api_hub_devices(request: web.Request) -> web.Response:
    devices = request.app[HUB_DEVICES]
    listing = devices.listing()
    links = request.app[BRAIN].voice.links
    own = {lk.device for lk in links if lk.own}
    try:
        kept = await asyncio.to_thread(devices.settings.all)
    except OSError:
        kept = {}
    for d in listing:  # the Quest's page keeps its own sound (quick job 166)
        d["own_sound"] = d["name"] in own
        # no page of the device can use a microphone: why (issue #457), else None
        whys = [getattr(lk, "no_mic", None) for lk in links if lk.key == d["name"]]
        d["no_mic"] = whys[0] if whys and all(whys) else None
        if d.get("simulated") and not simulation.mic_of(d["name"]):  # unplugged (issue #564)
            d["no_mic"] = "No microphone is plugged in."
        # each named device's own settings, so the Command Center shows them with no wait
        # (issue #445: a second request for each device was late when many devices changed)
        d["settings"] = kept.get(d["name"], {}) if d["named"] else {}
    return web.json_response({"devices": listing, "sent": devices.sent()})


def _refused(e: DeviceError) -> web.Response:
    return web.json_response({"ok": False, "message": str(e)}, status=400)


async def api_hub_devices_open(request: web.Request) -> web.Response:
    """Open a module on another device's hub ("open on…"). Any hub page may, unless a screen lock
    says no (issue #782): it only changes what that screen shows, and only on a device that has
    the hub open."""
    b = await json_object(request)
    try:
        r = await request.app[HUB_DEVICES].open_on(
            str(b.get("module", "")),
            str(b.get("device", "")),
            window=str(b.get("window") or ""),
            sender=str(b.get("from") or "")[:32],
            sender_window=str(b.get("from_window") or ""),
            asker=screen_of(request, str(b.get("from") or "")),
        )
    except DeviceError as e:
        return _refused(e)
    if r["ok"]:
        log.info("open on: %s → %s (from %s)", b.get("module"), r["device"], b.get("from") or "?")
    return web.json_response(r)


async def api_room_setup(request: web.Request) -> web.Response:
    """Set up the room (quick job 71): each page of `room.yaml` on its device, as "Open on…"
    does; any page may ask (it only changes what the screens show)."""
    return web.json_response(await set_up_room(request.app[HUB_DEVICES], screen_of(request)))


async def api_hub_devices_start(request: web.Request) -> web.Response:
    """Start the start screen on every device, or on the windows given (the Command Center, quick
    job 139). A window that has already started does not change. Any page may: it only starts
    the hub there."""
    b = await json_object(request)
    windows = b.get("windows")
    windows = [str(w) for w in windows] if isinstance(windows, list) else None
    hub = request.app[HUB_DEVICES]
    left_out = hub.left_out("start", windows)
    try:
        n = await hub.start(sender="the Command Center", windows=windows, asker=screen_of(request))
    except DeviceError as e:
        return _refused(e)
    message = (
        f"Started {n} screen{'' if n == 1 else 's'}."
        if n
        else "No screen started."
        if left_out
        else "No screen shows the start screen."
    )
    return web.json_response({"ok": True, "started": n, "message": message + left_out})


async def api_hub_devices_idle(request: web.Request) -> web.Response:
    """Put the windows given back on their start screen (the Command Center, quick job 168)."""
    b = await json_object(request)
    windows = b.get("windows")
    if not isinstance(windows, list) or not windows:
        return web.json_response({"ok": False, "message": "Name the screens."}, status=400)
    hub, windows = request.app[HUB_DEVICES], [str(w) for w in windows]
    left_out = hub.left_out("hub", windows)
    try:
        n = await hub.to_start(windows, asker=screen_of(request))
    except DeviceError as e:
        return _refused(e)
    message = (
        f"{n} screen{'' if n == 1 else 's'} on the start screen."
        if n
        else "No screen changed."
        if left_out
        else "Those screens already show the start screen."
    )
    return web.json_response({"ok": True, "idle": n, "message": message + left_out})


async def api_hub_devices_close(request: web.Request) -> web.Response:
    b = await json_object(request)
    try:
        r = await request.app[HUB_DEVICES].close_on(
            str(b.get("device", "")), str(b.get("window", "")), asker=screen_of(request)
        )
    except DeviceError as e:
        return _refused(e)
    return web.json_response(r)


async def api_hub_device_settings_get(request: web.Request) -> web.Response:
    devices = request.app[HUB_DEVICES]
    try:
        values = await asyncio.to_thread(devices.settings.get, request.match_info["name"])
    except DeviceError as e:
        return _refused(e)
    return web.json_response({"ok": True, "settings": values})


async def api_hub_device_settings_post(request: web.Request) -> web.Response:
    """Change a device's own settings; every window of that device gets them at once. Any page
    may (they were per browser before, so any screen could change its own)."""
    name = request.match_info["name"]
    b = await json_object(request)
    status, out = await device_settings(request.app, name, b)
    return web.json_response(out, status=status)


async def device_settings(app: web.Application, name: str, changes: dict) -> tuple[int, dict]:
    """Change a device's own settings ("This device", and the MCP tool, quick job 80)."""
    devices = app[HUB_DEVICES]
    try:
        name = devices.resolve(name)  # the assistant may give a display name (quick job 132)
        # a page with no name keeps only its sound (quick job 169)
        if name.startswith(ADDRESS_PREFIX) and set(changes or {}) - set(UNNAMED_SETTINGS):
            raise DeviceError("a device with no name keeps only its sound: give it a name")
        values = await asyncio.to_thread(devices.settings.update, name, changes)
    except DeviceError as e:
        return 400, {"ok": False, "message": str(e)}
    except OSError as e:
        return 500, {"ok": False, "message": f"Couldn't save: {e}"}
    await devices.push_settings(name, values)
    if isinstance(changes, dict) and "display_name" in changes:
        await devices.broadcast()  # Open on… shows the new name at once
    return 200, {"ok": True, "settings": values}


async def api_hub_device_rename(request: web.Request) -> web.Response:
    """Another device name for a device (⚙ → This device): its settings move along, and its
    windows open again under the new name. Any page may (each device changes its own)."""
    b = await json_object(request)
    try:
        values = await request.app[HUB_DEVICES].rename(
            request.match_info["name"], str(b.get("to", ""))
        )
    except DeviceError as e:
        return _refused(e)
    except OSError as e:
        return web.json_response({"ok": False, "message": f"Couldn't save: {e}"}, status=500)
    return web.json_response({"ok": True, "settings": values})


def add_routes(app: web.Application) -> None:
    app.router.add_get("/ws/hub-device", api_hub_device_ws)
    app.router.add_get("/api/hub-devices", api_hub_devices)
    app.router.add_post("/api/hub-devices/open", api_hub_devices_open)
    app.router.add_post("/api/hub-devices/close", api_hub_devices_close)
    app.router.add_post("/api/hub-devices/start", api_hub_devices_start)
    app.router.add_post("/api/hub-devices/idle", api_hub_devices_idle)
    app.router.add_post("/api/room/setup", api_room_setup)
    app.router.add_get("/api/hub-devices/{name}/settings", api_hub_device_settings_get)
    app.router.add_post("/api/hub-devices/{name}/settings", api_hub_device_settings_post)
    app.router.add_post("/api/hub-devices/{name}/rename", api_hub_device_rename)
