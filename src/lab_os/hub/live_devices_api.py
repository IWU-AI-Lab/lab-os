"""The live device list (/api/live-devices, quick job 109): what the computer sees, joined with
devices.yaml (the data: hub/live_devices.py).
"""

import asyncio
import logging
import sys

from aiohttp import web

from lab_os import config
from lab_os import plugins as robot_plugins
from lab_os.devices import Registry, load_registry, users_of
from lab_os.hub import card_reader
from lab_os.hub.app_state import LIVE, LIVE_SCAN
from lab_os.hub.center_lock import CENTER_LOCK
from lab_os.hub.hub_devices import HUB_DEVICES
from lab_os.hub.live_devices import (
    SIMULATED_VIA,
    arm_kinds,
    identify,
    simulated,
    usb_devices,
    video_cameras,
)
from lab_os.quest_view import adb_devices, find_adb, find_scrcpy
from lab_os.teleop.loop import TeleopLoop
from lab_os.teleop.server import LINKS, LOOP, ROBOT_PLUGINS, json_object

LIVE_EVERY_S = 2.0  # quick job 109: how often the brain looks at what is plugged in and connected

log = logging.getLogger(__name__)


# ---------- the live device list (quick job 109) ----------
def scan_system() -> tuple[list[dict], list[dict], list[str]]:
    """What this computer sees now: its USB devices and cameras (Linux: /sys; elsewhere none) and
    the devices adb lists. Opens nothing."""
    adb = find_adb(find_scrcpy())
    return usb_devices(), video_cameras(), adb_devices(adb) if adb else []


def ports_in_use(usb: list[dict]) -> dict[str, list[str]]:
    """The arms plugged in now whose port another program has open: {arm: ["lelab (pid 42)"]}.
    Looks at /proc (in a thread: it takes some ms); never opens a port (quick job 141)."""
    try:
        registry = load_registry()
    except (config.ConfigError, OSError, ValueError):
        return {}
    out = {}
    for d in registry.devices.values():
        if (
            d.kind in arm_kinds()
            and not d.off_limits
            and any(u.matches(i) for i in usb for u in d.usb)
        ):
            users = [u for port in d.ports for u in users_of(port) or ()]
            if users:
                out[d.name] = users
    return out


def live_entries(
    app: web.Application,
    usb: list[dict],
    cams: list[dict],
    adb: list[str],
    in_use: dict[str, list[str]] | None = None,
) -> list[dict]:
    """The live list's entries now: the USB devices and cameras (known by devices.yaml or not),
    with the brain's own knowledge added: the arms it drives (their motors' power), the other arms
    whose port another program has (`in_use`, from `ports_in_use`), the Quests that adb lists or
    whose teleop page is open, each robot plug-in's (raspbot1) and every open hub screen."""
    in_use = in_use or {}
    try:
        registry = load_registry()
    except (config.ConfigError, OSError, ValueError) as e:
        log.warning("live devices: %s", e)
        registry = Registry()
    loop: TeleopLoop = app[LOOP]
    driven = {each.arm.name: each for each in (loop, loop.left) if each is not None}
    driving = {n for n, each in driven.items() if each.arm_connected}
    plugged = {
        d.name
        for d in registry.devices.values()
        if d.kind in robot_plugins.arm_kinds() and any(u.matches(i) for i in usb for u in d.usb)
    }

    def rank(camera: str) -> int:  # two names for one socket: the camera of the arm in use
        arm = camera.split("-cam-")[0]
        return 0 if arm in driving else 1 if arm in plugged else 2

    # the test mode (issue #563): the simulated devices, never what is plugged in
    out = simulated(registry) if config.simulating() else identify(registry, usb, cams, rank)
    have = {d["id"] for d in out}
    for name, each in driven.items():  # an arm the brain drives, also where /sys isn't there
        dev = registry.devices.get(name)
        if dev is None or dev.kind == "fake" or not each.arm_connected or name in have:
            continue
        out.append(
            {
                "id": name,
                "name": name,
                "kind": "arm",
                "known": True,
                "what": dev.kind,
                "via": "USB",
                "model": dev.kind,
            }
        )
    for d in out:
        if d["kind"] == "arm" and d["id"] in driven:
            d |= _arm_power(driven[d["id"]])
        elif d["kind"] == "arm" and in_use.get(d["id"]):  # the green arms with LeLab, say
            users = ", ".join(in_use[d["id"]])
            d |= {"power": "in use", "problem": f"Another program has its port: {users}."}
    for dev in registry.devices.values():  # the Quests adb lists (by cable or Wi-Fi)
        if dev.kind != "quest" or dev.name in have or dev.off_limits:
            continue
        wifi = bool(dev.host) and any(a.split(":")[0] == dev.host for a in adb)
        if (dev.serial and dev.serial in adb) or wifi:
            out.append(
                {
                    "id": dev.name,
                    "name": dev.name,
                    "kind": "headset",
                    "known": True,
                    "what": " ".join(dev.notes.split())[:140] or "Quest",
                    "via": "adb (Wi-Fi)" if wifi else "adb (USB)",
                }
            )
            have.add(dev.name)
    for link in list(app[LINKS].values()) if LINKS in app else ():  # a Quest's teleop page
        quest = _quest_of_link(registry, link)
        if quest is None or quest["id"] in have:
            continue
        have.add(quest["id"])
        out.append(quest)
    for p in app.get(ROBOT_PLUGINS, ()):  # a robot plug-in's own (the Raspbot on the network)
        out += p.live(app, registry) if p.live else []
    for screen in app[HUB_DEVICES].listing():
        n = len(screen["windows"])
        opened = "The hub is open"
        if screen["remote"]:  # the Phone Remote (#542), or a page a phone opened by its address
            opened = f"{screen['windows'][0]['showing']['title']} is open"
            if screen["windows"][0]["showing"]["id"] == "remote":
                opened = f"The {opened}"
        if screen.get("simulated"):  # the Simulation page's fake screens (issue #564)
            out.append(
                {
                    "id": f"screen:{screen['name']}",
                    "name": screen["title"],
                    "kind": "screen",
                    "known": True,
                    "what": f"A simulated device with {n} screen{'s' if n != 1 else ''}.",
                    "via": SIMULATED_VIA,
                    "simulated": True,
                }
            )
            continue
        out.append(
            {
                "id": f"screen:{screen['name']}",
                "name": screen["title"],  # its display name, else its name or address
                "kind": "screen",
                "known": screen["named"],
                "what": f"{opened} in {n} window{'s' if n != 1 else ''}"
                + (
                    "." if screen["named"] else f", at {screen['address'] or 'an unknown address'}."
                ),
                "via": "network",
            }
        )
    return out


def _quest_of_link(registry: Registry, link: dict) -> dict | None:
    """A teleop page open in a Quest's browser (quick job 141): the Quest is connected, also
    without adb (on Wi-Fi). Known by its device name (`?device=quest-a`) or its address."""
    if "Quest" not in link.get("agent", ""):
        return None
    remote, name = link.get("remote", ""), link.get("device", "")
    dev = next(
        (
            d
            for d in registry.devices.values()
            if d.kind == "quest" and (d.name == name or (d.host and d.host == remote))
        ),
        None,
    )
    if dev is not None and dev.off_limits:
        return None
    entry = {"kind": "headset", "via": "Arm Control page (network)"}
    if dev is not None:
        what = " ".join(dev.notes.split())[:140] or "Quest"
        return entry | {"id": dev.name, "name": dev.name, "known": True, "what": what}
    where = remote or "unknown address"
    return entry | {
        "id": f"quest:{remote or 'unknown'}",
        "name": "Unnamed Quest",  # the address only in its card (quick job 153)
        "known": False,
        "what": f"A Quest with the Arm Control page open at {where} "
        "(no device name, not in devices.yaml).",
    }


def _arm_power(each: TeleopLoop) -> dict:
    """An arm the brain drives: its motors' power, from the last servo reading."""
    out = {"driven": True, "problem": each.arm_problem}
    if not each.arm_connected:
        return out | {"power": None}
    if each.health_ok is False:
        return out | {"power": "off", "problem": "the motors don't answer: is their power on?"}
    if each.health_ok and each.health:
        volts = min(h.get("volts", 0.0) for h in each.health.values())
        return out | {"power": "on", "volts": round(volts, 1)}
    return out | {"power": None}


async def look_at_devices(app: web.Application) -> bool:
    """One look; every hub page gets the list when it changed. True: it changed."""
    usb, cams, adb = await asyncio.to_thread(app[LIVE_SCAN])
    in_use = await asyncio.to_thread(ports_in_use, usb)
    live = app[LIVE]
    if not live.update(live_entries(app, usb, cams, adb, in_use)):
        return False
    await app[HUB_DEVICES].tell_all({"type": "live-devices", "devices": live.listing()})
    return True


async def _live_devices_task(app: web.Application):
    async def run():
        while True:
            try:
                await look_at_devices(app)
            except Exception:  # a failed look must not end the looking
                log.exception("looking at the devices")
            await asyncio.sleep(LIVE_EVERY_S)

    task = asyncio.create_task(run())
    yield
    task.cancel()


async def _card_reader_task(app: web.Application):
    """The card swipe without the page in focus (quick job 113): on Linux, the brain reads its own
    card reader and starts the hub pages on this computer (quick job 139: every start screen).
    While the Command Center's lock waits for a card, the swipe is only for the lock (#785)."""
    task, lock = None, app[CENTER_LOCK]

    async def on_swipe(number: str) -> None:
        if not await lock.swipe(number):
            await app[HUB_DEVICES].swipe()

    if sys.platform == "linux" and not config.simulating():  # the test mode opens no device
        task = asyncio.create_task(card_reader.run(load_registry(), on_swipe, readers=lock.readers))
    yield
    if task:
        task.cancel()


async def api_live_devices(request: web.Request) -> web.Response:
    return web.json_response({"devices": request.app[LIVE].listing()})


async def api_live_devices_remove(request: web.Request) -> web.Response:
    """Take a device off the list (any page: it changes only what the list shows)."""
    b = await json_object(request)
    live = request.app[LIVE]
    if not live.remove(str(b.get("id", ""))):
        return web.json_response(
            {"ok": False, "message": "That device is not on the list."}, status=404
        )
    await request.app[HUB_DEVICES].tell_all({"type": "live-devices", "devices": live.listing()})
    return web.json_response({"ok": True, "devices": live.listing()})


def add_routes(app: web.Application) -> None:
    app.router.add_get("/api/live-devices", api_live_devices)
    app.router.add_post("/api/live-devices/remove", api_live_devices_remove)
