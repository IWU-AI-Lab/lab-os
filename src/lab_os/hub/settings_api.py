"""The Settings page's endpoints (/api/settings, /api/venue): change a setting, the venue and
visitor mode.
"""

import asyncio
import logging

from aiohttp import web

from lab_os import config, settings
from lab_os.asker import ASKER, DRIVE_TAKEN, drive_taken
from lab_os.devices import load_registry
from lab_os.hub.app_state import BRAIN, TOOLS, TOOLS_LEFT, TOOLS_PROJECT, WAVES, Brain
from lab_os.hub.visitors import robots_here, spoken_name
from lab_os.permissions import CHANGE_MODE, DEFAULT, PERMISSIONS, READ_ONLY, no_question
from lab_os.speed_desk import MASTER_ONLY_A_PERSON
from lab_os.speeds import LIMITS
from lab_os.teleop.cli import LEFT_FAKE, teleop_floor_m
from lab_os.teleop.server import LOOP, STOP_DESK, is_local, json_object
from lab_os.tools.robot import Refused
from lab_os.venues import Venue, load_venue, visitors_venue_name

log = logging.getLogger(__name__)


VISITORS_SETTINGS = "Settings are hidden in visitor mode. Exit visitor mode to see them again."


def _visitor_mode(request: web.Request) -> dict | None:
    """Settings → Visitor mode: on or not, its venue, where exiting goes, and whether this page may
    switch it (the brain's computer only). None: the place has no venue for visitors."""
    brain = request.app[BRAIN]
    name = brain.venue.name if brain.venue.visitors else visitors_venue_name()
    if name is None:
        return None
    return {
        "on": brain.venue.visitors,
        "venue": name,
        "back_to": brain.started_in,
        "here": is_local(request),
    }


async def api_settings_get(request: web.Request) -> web.Response:
    brain = request.app[BRAIN]
    mode = await asyncio.to_thread(_visitor_mode, request)
    if brain.venue.visitors:  # visitor mode: nothing to see or change but the way out
        return web.json_response(
            {
                "sections": [],
                "writable": False,
                "why_not": VISITORS_SETTINGS,
                "venue": brain.venue.name,
                "visitor_mode": mode,
            }
        )
    venue = brain.venue.name
    problems = await asyncio.to_thread(settings.problems, venue)
    try:
        sections = await asyncio.to_thread(settings.read, venue)
        await asyncio.to_thread(brain.running_values, venue)
    except Exception as e:  # never an empty page without a reason (quick job 45)
        log.exception("settings: couldn't read them")
        sections, problems = [], [*problems, f"The settings couldn't be read: {e}"]
    return web.json_response(
        {
            "sections": sections,
            "problems": problems,  # files that can't be read: the file and the line
            "writable": is_local(request),
            "why_not": None
            if is_local(request)
            else "Settings change only on the brain's computer.",
            "venue": brain.venue.name,
            "visitor_mode": mode,
            "restart_needed": list(brain.restart_needed.values()),
            "restart_keys": list(brain.restart_needed),
        }
    )


async def api_settings_post(request: web.Request) -> web.Response:
    """Change one setting. Only from the brain's computer: other screens may be in a hallway."""
    if not is_local(request):
        raise web.HTTPForbidden(text="Settings change only on the brain's computer.")
    try:
        body = await request.json()
        key, value = str(body["key"]), body["value"]
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest(text='send {"key": "...", "value": ...}') from None
    status, out = await change_setting(request.app, key, value)
    return web.json_response(out, status=status)


async def change_setting(app: web.Application, key: str, value, by: str = "") -> tuple[int, dict]:
    """Change one setting (the settings page, and the MCP tool, quick job 80): (HTTP status, the
    answer)."""
    brain = app[BRAIN]
    if brain.venue.visitors:
        return 403, {"ok": False, "message": VISITORS_SETTINGS}
    if by and key == settings.MASTER_MAX_SPEED:  # an AI's tool (issue #776)
        return 403, {"ok": False, "message": MASTER_ONLY_A_PERSON}
    if by and key == settings.AI_MODE:  # an AI never changes what an AI may do (issue #777)
        return 403, {"ok": False, "message": CHANGE_MODE}
    venue = brain.venue.name
    try:
        running = await asyncio.to_thread(brain.running_values, venue)  # before the change
        value = await asyncio.to_thread(settings.write, key, value, venue)
    except settings.SettingError as e:
        return 400, {"ok": False, "message": str(e)}
    except config.ConfigError as e:  # a file that can't be read: the file and the line
        return 400, {"ok": False, "message": f"Not saved. {e}"}
    except Exception as e:  # never a bare "500 Internal Server Error" (quick job 45)
        log.exception("settings: couldn't save %s", key)
        msg = f"Not saved: {e}. The brain's terminal has the details."
        return 500, {"ok": False, "message": msg}
    field = settings.find(key)
    log.info("setting %s = %r (from %s)", key, value, by or "the settings page")
    await _use_now(app, key, value)
    needed = _note_restart(brain, field, value, running)
    return 200, {
        "ok": True,
        "key": key,
        "value": value,
        "applies": field.applies,
        "restart_needed": list(needed.values()),
        "restart_keys": list(needed),
    }


async def _use_now(app: web.Application, key: str, value) -> None:
    """The Master Max Speed is valid at once, for every robot, and so is the default AI mode."""
    if key == settings.MASTER_MAX_SPEED:
        LIMITS.set_master(value / 100)
    if key == settings.AI_MODE:
        PERMISSIONS.set_default(value)
        if value == READ_ONLY:
            desk = app[STOP_DESK]
            robots = [n for n in desk.names() if PERMISSIONS.own(n) == DEFAULT]
            await desk.end_ai_moves(robots, "AI Control of Robots: Read-only")


def _note_restart(brain: "Brain", field: settings.Field, value, running: dict) -> dict:
    """Keep the list of changes that wait for a restart (Settings' bar) right after a change."""
    needed = brain.restart_needed
    if field.applies == "restart":
        if field.key in running and running[field.key] == value:
            needed.pop(field.key, None)  # back to what the brain runs with: no restart for it
        else:
            needed[field.key] = field.label
    return needed


async def api_settings_reset(request: web.Request) -> web.Response:
    """Settings back to their defaults (quick job 161): one row's reset, a section's or all.
    Only from the brain's computer, like a change."""
    if not is_local(request):
        raise web.HTTPForbidden(text="Settings change only on the brain's computer.")
    try:
        keys = [str(k) for k in (await request.json())["keys"]]
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest(text='send {"keys": ["...", ...]}') from None
    brain = request.app[BRAIN]
    if brain.venue.visitors:
        return web.json_response({"ok": False, "message": VISITORS_SETTINGS}, status=403)
    venue = brain.venue.name
    out: dict = {}
    try:
        running = await asyncio.to_thread(brain.running_values, venue)
        for key in keys:
            field = settings.find(key)
            out[key] = await asyncio.to_thread(settings.reset, key, venue)
            _note_restart(brain, field, out[key], running)
            await _use_now(request.app, key, out[key])
            log.info("setting %s back to its default %r (from the settings page)", key, out[key])
    except settings.SettingError as e:
        return web.json_response({"ok": False, "message": str(e), "values": out}, status=400)
    except config.ConfigError as e:
        msg = f"Not reset. {e}"
        return web.json_response({"ok": False, "message": msg, "values": out}, status=400)
    except Exception as e:  # never a bare "500 Internal Server Error" (quick job 45)
        log.exception("settings: couldn't reset %s", keys)
        msg = f"Not reset: {e}. The brain's terminal has the details."
        return web.json_response({"ok": False, "message": msg, "values": out}, status=500)
    n = len(keys)
    return web.json_response(
        {
            "ok": True,
            "values": out,
            "message": f"{n} setting{'s' if n != 1 else ''} back to the default.",
            "restart_needed": list(brain.restart_needed.values()),
            "restart_keys": list(brain.restart_needed),
        }
    )


def switch_venue(app: web.Application, name: str | None) -> Venue:
    """Put the running brain in another venue (None = the one it started with): its limits for
    the robot tools and teleop (each robot's Max Speed, 1:1, the floor), what the hub hides,
    its cards. Read from the venue file now; lasts until the next switch or a restart. Raises
    ValueError (a sentence) when the arm it drives isn't one of that venue's devices."""
    brain, loop = app[BRAIN], app[LOOP]
    try:
        venue = load_venue(name or brain.started_in)
    except config.ConfigError as e:
        raise ValueError(str(e)) from None
    for each in (loop, loop.left):  # the second software arm (--left-arm fake) is in no venue
        name = each.arm.name if each else None
        if name and name != LEFT_FAKE and name not in venue.active_devices:
            raise ValueError(
                f"{name} isn't one of the {venue.name} venue's robots (active_devices in "
                f"venues/{venue.name}.yaml), so I stayed in {brain.venue.name}."
            )
    brain.venue = venue
    app[TOOLS].use_venue(venue)
    if app[TOOLS_LEFT]:
        app[TOOLS_LEFT].use_venue(venue)
    app[TOOLS_PROJECT].venue = venue
    LIMITS.use_venue(venue.name)  # each robot's Max Speed there
    loop.use_one_to_one(venue.one_to_one)
    loop.mapper.config.floor_m = teleop_floor_m(venue, loop.arm.name)
    if loop.left:  # two arms at once: 1:1 came with use_one_to_one, the floor is per arm
        loop.left.mapper.config.floor_m = teleop_floor_m(venue, loop.left.arm.name)
    log.info("venue: now %s (visitor mode %s)", venue.name, "on" if venue.visitors else "off")
    return venue


def _facts(app: web.Application, venue: Venue) -> dict:
    """What the visitors' welcome may say: the place, what it is, the robot arms really plugged
    in now, the cards on the screen. Only real facts: the assistant words it."""
    brain, loop = app[BRAIN], app[LOOP]
    try:
        place = config.load_place()  # re-read: the settings page may have changed it
    except (config.ConfigError, OSError):
        place = brain.place
    try:
        registry = load_registry()
        names = robots_here(registry, loop.arm.name, loop.arm_connected)
        robots = [spoken_name(n, registry.devices[n].kind) for n in names]
    except (config.ConfigError, OSError) as e:
        log.warning("visitor mode: no device list (%s)", e)
        robots = []
    facts = {"place": place.name, "about": place.about}
    if robots:  # none plugged in: left out, so the welcome doesn't dwell on what's missing
        facts["robots_here"] = robots
    return facts | {"cards_on_screen": [c["say"] for c in venue.cards]}


WAVE_REFUSED = {
    "teleop": "someone is driving the arm with Arm Control.",
    "ai": "the arm is already moving.",
}


async def visitors_wave(app: web.Application) -> None:
    """The wave for the visitors, with no question in the AI mode Ask (issue #777)."""
    with no_question(app[TOOLS].name):
        await _wave(app)


async def _wave(app: web.Application) -> None:
    """Check the wave can run (raises ValueError with a sentence), then play it in the
    background: the answer doesn't wait for the arm."""
    tools = app[TOOLS]
    who = tools.who_has_control()
    if who in WAVE_REFUSED:
        raise ValueError(WAVE_REFUSED[who])
    if tools._disconnected():
        raise ValueError(f"{tools.arm.name} is disconnected.")
    try:
        tools.gesture_path("wave")
    except Refused as e:
        raise ValueError(f"{e}.") from None

    async def play():
        try:
            out = await tools.call("wave")
            if out.get("result") == "stopped" and drive_taken(
                tools.name
            ):  # the answer is over: said alone
                await app[BRAIN].voice.say_text(DRIVE_TAKEN, address=ASKER.get().address)
        except Exception as e:  # refused after all, or the arm stopped answering: logged
            log.warning("wave: %s", e)

    task = asyncio.create_task(play())
    app[WAVES].add(task)
    task.add_done_callback(app[WAVES].discard)


async def api_venue(request: web.Request) -> web.Response:
    """Settings → Visitor mode: start or exit it without asking the assistant (the brain's
    computer only)."""
    if not is_local(request):
        raise web.HTTPForbidden(text="Visitor mode is switched on the brain's computer.")
    body = await json_object(request)
    to = body.get("to")
    if to not in ("visitors", "normal"):
        raise web.HTTPBadRequest(text='send {"to": "visitors"} or {"to": "normal"}')
    status, out = await visitor_mode(request.app, to == "visitors")
    return web.json_response(out, status=status)


async def visitor_mode(app: web.Application, on: bool) -> tuple[int, dict]:
    """Visitor mode on or off (⚙'s button, and the MCP tool, quick job 80)."""
    name = visitors_venue_name() if on else None
    if on and name is None:
        return 400, {"ok": False, "message": "This place has no venue for visitors."}
    try:
        venue = await asyncio.to_thread(switch_venue, app, name)
    except ValueError as e:
        return 400, {"ok": False, "message": str(e)}
    return 200, {"ok": True, "venue": venue.name, "visitors": venue.visitors}


def _visitors(venue: Venue) -> dict | None:
    """What the hub shows in visitor mode: the cards (None: visitor mode is off)."""
    return {"cards": list(venue.cards)} if venue.visitors else None


def add_routes(app: web.Application) -> None:
    app.router.add_get("/api/settings", api_settings_get)
    app.router.add_post("/api/settings", api_settings_post)
    app.router.add_post("/api/settings/reset", api_settings_reset)
    app.router.add_post("/api/venue", api_venue)
