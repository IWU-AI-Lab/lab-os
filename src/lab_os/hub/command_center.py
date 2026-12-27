"""The Command Center (quick job 134, spec: docs/design/command-center.md): a page on the brain's
own computer that shows every connected device and screen in one 2D workspace.

The page reads the lists that already exist (the hub's devices and their windows, the live device
list) and changes the real devices through the endpoints that already exist (Open on…, back to the
hub, each device's settings). Two things are its own:

- **The workspace's layout**: where each item sits, which items are hidden, and which screens a
  person grouped under another device. It is only the picture in the workspace: it never changes a
  real device. Kept in the place's `local/command-center.yaml` (not in git).
- **May drive** (issue #777): the robots that each device may drive, All Robots or some
  (`drive_from` in `place.yaml`; `lab_os.permissions`). A change applies at once, also to open
  pages and AI requests, and is kept in the place's `local/place.yaml`.
- **The start permission** (issue #531): which devices may start lab-os from their own start
  screen. Every device may, unless its address is in `start_off` (the place's `local/place.yaml`).
  A change applies at once: the brain tells that device's hub pages.

- **The lock** (issue #785, `hub/center_lock.py`): with a PIN set, every endpoint here answers only
  after the unlock.
- **The screen locks** (issue #782, `hub/screen_locks.py`): keep a device on its activity.

The endpoints answer only to the brain's own computer: another screen can't give itself the right
to drive an arm or to start lab-os, and can't unlock itself. No AI tool locks or unlocks.
`GET /api/activity` (the Phone Remote's recent actions, quick job 173) is the one read-only list
for any computer.
"""

import asyncio
import logging
import re
import socket
from collections.abc import Callable
from pathlib import Path

import yaml
from aiohttp import web

from lab_os import config, settings
from lab_os.activity import ACTIVITY, public_text
from lab_os.devices import load_registry
from lab_os.hub.hub_devices import HUB_DEVICES, DeviceError, on_this_computer
from lab_os.hub.screen_locks import MODES
from lab_os.permissions import ALL_ROBOTS
from lab_os.stops import MARKS
from lab_os.teleop.server import (
    DRIVE_FROM,
    ROBOT_PLUGINS,
    STOP_DESK,
    check_drivers,
    json_object,
)

log = logging.getLogger(__name__)

FILE_NAME = "command-center.yaml"
KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:#-]{0,120}$")  # an item of the workspace
MAX_ITEMS = 400
LIMIT = 100_000  # a place in the workspace, in its own units
ADDRESS = re.compile(r"^[0-9A-Fa-f.:]{2,45}$")


def layout_file() -> Path:
    return config.local_dir() / FILE_NAME


class LayoutStore:
    """The workspace's layout: `places` (item → [x, y]), `hidden` (items), `groups` (a screen →
    the device it was grouped under). Read and written whole; a broken file starts empty."""

    def __init__(self, path: Callable[[], Path] | None = None):
        self._path = path or layout_file

    def read(self) -> dict:
        p = self._path()
        try:
            raw = config.parse_yaml(p.read_text()) if p.is_file() else None
        except (OSError, yaml.YAMLError) as e:
            log.warning("%s: %s; starting from an empty workspace", p, e)
            raw = None
        return clean_layout(raw if isinstance(raw, dict) else {})

    def write(self, layout: dict) -> dict:
        layout = clean_layout(layout)
        p = self._path()
        head = (
            "# The Command Center's workspace (quick job 134): where each item sits, what is\n"
            "# hidden and which screens are grouped under another device. Only the picture: it\n"
            "# changes no device. Written by the Command Center; delete this file to start again.\n"
        )
        tmp = p.with_suffix(".tmp")
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(head + yaml.safe_dump(layout, sort_keys=True, allow_unicode=True))
        tmp.replace(p)
        return layout


def clean_layout(raw: dict) -> dict:
    """Only what the layout may hold: valid item keys, places as two numbers in range."""
    places = {}
    for k, v in (raw.get("places") or {}).items() if isinstance(raw.get("places"), dict) else ():
        if KEY.match(str(k)) and isinstance(v, (list, tuple)) and len(v) == 2:
            try:
                x, y = (max(-LIMIT, min(LIMIT, round(float(n), 1))) for n in v)
            except (TypeError, ValueError):
                continue
            places[str(k)] = [x, y]
    hidden = raw.get("hidden") if isinstance(raw.get("hidden"), list) else []
    groups = raw.get("groups") if isinstance(raw.get("groups"), dict) else {}
    return {
        "places": dict(list(places.items())[:MAX_ITEMS]),
        "hidden": sorted({str(k) for k in hidden if KEY.match(str(k))})[:MAX_ITEMS],
        "groups": {
            str(k): str(v)
            for k, v in list(groups.items())[:MAX_ITEMS]
            if KEY.match(str(k)) and KEY.match(str(v))
        },
    }


# ---------- the teleop permission ----------
def _resolve(name: str) -> str:
    try:
        return socket.gethostbyname(name)
    except OSError:
        return ""


def place_drive_from() -> dict[str, str | tuple[str, ...]]:
    """place.yaml's `drive_from` as it is now (every layer): names or addresses → "all" or the
    robots' names."""
    try:
        return dict(config.load_place().drive_from)
    except (config.ConfigError, OSError):
        return {}


def robots_to_choose(app: web.Application) -> list[str]:
    """The robots that a person can choose for a screen: those of the brain now, and the place's
    others (devices.yaml), also while they are not connected. A robot with two names: once."""
    names = app[STOP_DESK].names()
    try:
        devices = load_registry().devices.values()
    except (config.ConfigError, OSError):
        devices = []
    for p in app[ROBOT_PLUGINS]:
        kinds = set(p.kinds) - set(p.leader_kinds)
        names += [d.name for d in devices if d.kind in kinds and not d.off_limits]
    return list(dict.fromkeys(MARKS.body(n) for n in names))


def with_robot(app: web.Application, address: str, robot: str, allowed: bool):
    """The robots of the screen at `address` after one switch: `robot` is a name, or "all"."""
    now = app[DRIVE_FROM].of(address)
    if robot == ALL_ROBOTS:
        return ALL_ROBOTS if allowed else frozenset()
    if now == ALL_ROBOTS:  # All Robots without this one: the others that there are now
        if allowed:
            return now
        now = frozenset(robots_to_choose(app))
    return now | {robot} if allowed else frozenset(r for r in now if MARKS.body(r) != robot)


def keep_drive_from(app: web.Application, address: str) -> None:
    """Keep the robots of the screen at `address` in local/place.yaml. A name in place.yaml that
    stands for this address goes: its own line takes its place."""
    listed, mine = place_drive_from(), app[DRIVE_FROM].of(address)
    robots = mine if mine == ALL_ROBOTS else tuple(sorted(mine))
    keep = {n: r for n, r in listed.items() if n == address or _resolve(n) != address}
    if robots:
        if address not in keep and any(
            _resolve(n) == address and r == robots for n, r in listed.items()
        ):
            keep = listed  # the name says the same already
        else:
            keep[address] = robots
    else:
        keep.pop(address, None)
    if keep != listed:
        lines = [n if r == ALL_ROBOTS else {n: list(r)} for n, r in keep.items()]
        settings.write_value("place", "drive_from", lines, flow=True)
    said = "every robot" if robots == ALL_ROBOTS else ", ".join(robots) or "no robot"
    log.info("command center: %s may drive %s", address, said)


# ---------- the start permission (issue #531) ----------
def place_start_off() -> list[str]:
    """place.yaml's `start_off` as it is now (every layer): the addresses that may not start."""
    try:
        return list(config.load_place().start_off)
    except (config.ConfigError, OSError):
        return []


def set_start_off(off: set[str], address: str, allowed: bool) -> list[str]:
    """Let the device at `address` start lab-os from its start screen, or not: at once (`off`, the
    brain's set) and kept (local/place.yaml). Returns the addresses that may not start now."""
    listed = place_start_off()
    if allowed:
        off.discard(address)
        keep = [n for n in listed if n != address]
    else:
        off.add(address)
        keep = listed if address in listed else [*listed, address]
    if keep != listed:
        settings.write_value("place", "start_off", keep, flow=True)
    log.info("command center: %s %s start lab-os", address, "may" if allowed else "may not")
    return sorted(off)


# ---------- the endpoints ----------
STORE = web.AppKey("command_center_layout", LayoutStore)


def _brain_only(request: web.Request) -> web.Response | None:
    if on_this_computer(request):
        return None
    return web.json_response(
        {"ok": False, "message": "The Command Center works only on the brain's own computer."},
        status=403,
    )


async def api_state(request: web.Request) -> web.Response:
    """The layout, the addresses that may drive now and the ones that may not start."""
    if (no := _brain_only(request)) is not None:
        return no
    layout = await asyncio.to_thread(request.app[STORE].read)
    return web.json_response(
        {
            "layout": layout,
            "drive_from": request.app[DRIVE_FROM].listing(),
            "robots": await asyncio.to_thread(robots_to_choose, request.app),
            "start_off": sorted(request.app[HUB_DEVICES].start_off),
        }
    )


async def api_layout(request: web.Request) -> web.Response:
    if (no := _brain_only(request)) is not None:
        return no
    body = await json_object(request)
    try:
        layout = await asyncio.to_thread(request.app[STORE].write, body)
    except OSError as e:
        return web.json_response({"ok": False, "message": f"Couldn't save: {e}"}, status=500)
    return web.json_response({"ok": True, "layout": layout})


async def _addresses_body(request: web.Request) -> tuple[list[str], bool, dict] | web.Response:
    """{"addresses": [...], "allowed": bool}, checked, and the whole body; a Response when no
    address is right."""
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict) or not isinstance(body.get("allowed"), bool):
        raise web.HTTPBadRequest(text='send {"addresses": [...], "allowed": true or false}')
    addresses = [str(a) for a in body.get("addresses") or [] if ADDRESS.match(str(a))]
    if not addresses:
        return web.json_response({"ok": False, "message": "No device address."}, status=400)
    return addresses, body["allowed"], body


async def api_drive(request: web.Request) -> web.Response:
    """{"addresses": [...], "allowed": bool, "robot": name}: those devices may (or may not) drive
    this robot; "robot" left out or "all": every robot."""
    if (no := _brain_only(request)) is not None:
        return no
    got = await _addresses_body(request)
    if isinstance(got, web.Response):
        return got
    addresses, allowed, body = got
    app, robot = request.app, str(body.get("robot") or ALL_ROBOTS)
    if robot != ALL_ROBOTS and robot not in robots_to_choose(app):
        return web.json_response({"ok": False, "message": f"No robot called {robot}."}, status=404)
    # the open pages first (issue #624): the saving looks names up, which can take seconds
    for a in addresses:
        app[DRIVE_FROM].add(a, with_robot(app, a, robot, allowed))
    await check_drivers(app)
    try:
        for a in addresses:
            await asyncio.to_thread(keep_drive_from, app, a)
    except (config.ConfigError, OSError) as e:
        return web.json_response({"ok": False, "message": f"Couldn't save: {e}"}, status=500)
    return web.json_response({"ok": True, "drive_from": app[DRIVE_FROM].listing()})


async def api_may_start(request: web.Request) -> web.Response:
    """{"addresses": [...], "allowed": bool}: those devices may (or may not) start lab-os from
    their own start screen (issue #531). Their hub pages hear it at once."""
    if (no := _brain_only(request)) is not None:
        return no
    got = await _addresses_body(request)
    if isinstance(got, web.Response):
        return got
    addresses, allowed, _ = got
    hub = request.app[HUB_DEVICES]
    try:
        for a in addresses:
            now = await asyncio.to_thread(set_start_off, hub.start_off, a, allowed)
    except (config.ConfigError, OSError) as e:
        return web.json_response({"ok": False, "message": f"Couldn't save: {e}"}, status=500)
    for a in addresses:
        await hub.tell_address(a, {"type": "may_start", "on": allowed})
    return web.json_response({"ok": True, "start_off": now})


async def api_lock(request: web.Request) -> web.Response:
    """{"devices": [name, ...], "mode": "unlocked" | "visitor" | "full"}: the screen lock of those
    devices (issue #782). The brain's own computer has none: it is left out, and the answer says
    so."""
    if (no := _brain_only(request)) is not None:
        return no
    body = await json_object(request)
    mode, names = body.get("mode"), body.get("devices")
    if mode not in MODES or not isinstance(names, list) or not names:
        return web.json_response(
            {"ok": False, "message": "Name the devices and the screen lock."}, status=400
        )
    hub = request.app[HUB_DEVICES]
    done, whys = [], []
    for name in dict.fromkeys(str(n) for n in names):
        try:
            await hub.set_lock(name, mode)
            done.append(hub.shown(name))
        except DeviceError as e:
            whys.append(str(e))
        except (config.ConfigError, OSError) as e:
            return web.json_response({"ok": False, "message": f"Couldn't save: {e}"}, status=500)
    said = [f"{', '.join(done)}: {MODES[mode]}."] if done else []
    return web.json_response(
        {"ok": bool(done), "locked": done, "message": " ".join([*said, *whys])},
        status=200 if done else 400,
    )


async def api_activity(request: web.Request) -> web.Response:
    """The activity list (quick job 149): the newest events first."""
    if (no := _brain_only(request)) is not None:
        return no
    events = request.app[ACTIVITY].recent() if ACTIVITY in request.app else []
    return web.json_response({"events": events})


PUBLIC_EVENTS = 20


async def api_activity_public(request: web.Request) -> web.Response:
    """The activity list for a screen of any computer (the Phone Remote, quick job 173): the
    newest 20 events, read only, with no addresses."""
    events = request.app[ACTIVITY].recent(PUBLIC_EVENTS) if ACTIVITY in request.app else []
    return web.json_response({"events": [e | {"text": public_text(e["text"])} for e in events]})


def add_routes(app: web.Application, store: LayoutStore | None = None) -> None:
    app[STORE] = store or LayoutStore()
    app.router.add_get("/api/command-center", api_state)
    app.router.add_get("/api/command-center/activity", api_activity)
    app.router.add_get("/api/activity", api_activity_public)
    app.router.add_post("/api/command-center/layout", api_layout)
    app.router.add_post("/api/command-center/drive", api_drive)
    app.router.add_post("/api/command-center/start", api_may_start)
    app.router.add_post("/api/command-center/lock", api_lock)
