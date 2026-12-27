"""⚙ → Venues (issue #806): /api/venues, and the switch to another venue while the brain runs.

A switch needs no restart, and no robot moves because of it. It first checks everything: nothing
moves, nobody drives, the venue's file is right, and every open arm is one of the venue's arms. Then
all of the venue's values are valid together, in one step of the event loop: Robots May Move, 1:1,
the limits, the floor, each Max Speed, the Master Max Speed and the AI modes. A STOP and visitor
mode stay as they are. An AI's question and each person's yes end.

Only a person changes the venues, on the brain's own computer. No AI tool does (`lab_os.venues` has
no caller but this file and the start)."""

import asyncio
import logging

from aiohttp import web

from lab_os import config, venues
from lab_os.activity import note
from lab_os.config import ConfigError
from lab_os.devices import load_registry
from lab_os.hub.app_state import AI_TASK, BRAIN, LAB_SERVER, OPENING, PROGRAMS, TOOLS, WAVES
from lab_os.hub.settings_api import VISITORS_SETTINGS
from lab_os.motion_rules import MotionRules, load_rules
from lab_os.permissions import PERMISSIONS
from lab_os.speeds import LIMITS
from lab_os.teleop.cli import use_rules
from lab_os.teleop.server import ARMS, STOP_DESK, driven_robots, is_local, json_object
from lab_os.theme import load_theme
from lab_os.venues import VenueError

log = logging.getLogger(__name__)

ONLY_HERE = "Venues change only on the brain's computer."
FIRST = "Wait until it ends, or stop it. Then switch."


def why_not_now(app: web.Application) -> str:
    """What moves a robot, or is about to: no switch now. "" when nothing does."""
    arms, desk = app[ARMS], app[STOP_DESK]
    if arms.shutting_down:
        return f"{arms.shutting_down}."
    if driven := driven_robots(app):
        return f"Somebody drives {' and '.join(driven)}. Let go first, then switch."
    if app[AI_TASK].running:
        return f"An AI task runs. {FIRST}"
    if app[PROGRAMS].running:
        return f"An AI's program runs. {FIRST}"
    if app[WAVES]:
        return f"An arm waves. {FIRST}"
    if programs := desk.programs():
        return f"A program moves {programs[0].robot}. {FIRST}"
    if name := arms.moves_another(""):
        return f"An AI moves {name}. {FIRST}"
    if busy := [d.name for d in desk.desks() if d.in_use]:
        return f"{busy[0]} is in use. {FIRST}"
    if app[LAB_SERVER].moving or _hands_over(app):
        return f"An AI moves a robot. {FIRST}"
    return ""


def _hands_over(app: web.Application) -> bool:
    """The assistant's own arm tools ("hand me the cube") run, also between two moves."""
    desks = getattr(app[BRAIN].chat.actions, "desks", ())
    tasks = [getattr(d, "task", None) for d in desks]
    return any(isinstance(t, asyncio.Task) and not t.done() for t in tasks)


def _check_open_arms(app: web.Application, rules: MotionRules, name: str) -> None:
    """The brain never lets go of an arm for a switch: an SO-101 goes limp."""
    devices = load_registry().devices
    for loop in app[ARMS]:
        arm = loop.arm.name
        real = arm in devices and devices[arm].kind != "fake"  # a software arm is at every place
        if real and arm not in rules.active_devices:
            raise VenueError(
                f"{arm} is open, and it is not one of the arms of {name} (`active_devices`). "
                "lab-os does not let go of an open arm for a switch. Shut down lab-os, unplug the "
                "arm, start lab-os and switch again."
            )


async def switch(app: web.Application, vid: str) -> None:
    """Use this venue from now on ("": the normal values). VenueError or ConfigError: why not; then
    nothing changed."""
    async with app[OPENING]:  # no arm opens meanwhile, with the rules from before
        _switch(app, vid)


async def save_as(app: web.Application, name: object) -> str:
    """Make a venue from the one in use, and go to it. When it can't go there, there is no new
    venue."""
    async with app[OPENING]:
        if why := why_not_now(app):
            raise VenueError(why)
        with config.FILES:
            vid = venues.save_as(name)
            try:
                _switch(app, vid)
            except Exception:
                venues.delete(vid)
                raise
            return vid


def _switch(app: web.Application, vid: str) -> None:
    """All of it with no `await`: between the check and the last line, nothing else runs on the
    event loop, so no move starts."""
    brain, arms = app[BRAIN], app[ARMS]
    if why := why_not_now(app):
        raise VenueError(why)
    if vid and vid not in venues.ids():
        raise VenueError("This venue is not there any more.")
    with config.FILES:
        with config.in_venue(vid):  # read all of it before anything changes
            venues.check(vid)
            name = venues.name_in_use() or venues.place_name()
            rules, limits, modes = load_rules(), LIMITS.read(), PERMISSIONS.read()
            load_theme()
        _check_open_arms(app, rules, name)
        brain.running_values()  # what the brain ran with until now
        venues.choose(vid)
        config.use_venue(vid)
        brain.rules = rules
        for tools in app[TOOLS]:
            tools.use_rules(rules)
        for loop in arms:
            use_rules(loop, rules)
        PERMISSIONS.use(modes)
        PERMISSIONS.venue_changed()
        LIMITS.use(limits)  # a Speed above its new limit comes down to it, and never up
        brain.venue_changed()
    log.info("the venue is %s now", name)
    note(app, f"Venue: {name}")


# ---------- the endpoints ----------


def _answer(request: web.Request) -> dict:
    here = is_local(request)
    return {"venues": venues.listing(), "writable": here, "why_not": None if here else ONLY_HERE}


async def api_venues(request: web.Request) -> web.Response:
    """The list, the same on every device."""
    if request.app[BRAIN].hides_settings:
        out = {"venues": [], "writable": False, "why_not": VISITORS_SETTINGS}
        return web.json_response(out)
    return web.json_response(_answer(request))


async def api_change(request: web.Request) -> web.Response:
    """Use, Save as…, Rename and Delete."""
    if not is_local(request):
        raise web.HTTPForbidden(text=ONLY_HERE)
    app, action = request.app, request.match_info["action"]
    if app[BRAIN].hides_settings:
        return web.json_response({"ok": False, "message": VISITORS_SETTINGS}, status=403)
    body = await json_object(request)
    vid, name = body.get("id"), body.get("name")
    if action != "save-as" and not isinstance(vid, str):
        raise web.HTTPBadRequest(text='send {"id": "..."}')
    try:
        if action == "use":
            await switch(app, vid)
        elif action == "save-as":
            await save_as(app, name)
        elif action == "rename":
            venues.rename(vid, name)
        else:
            venues.delete(vid)
        out = _answer(request)
    except ConfigError as e:  # a VenueError too
        return web.json_response({"ok": False, "message": str(e)}, status=409)
    except OSError as e:
        log.exception("venues: %s", action)
        return web.json_response({"ok": False, "message": f"Not saved: {e}."}, status=500)
    return web.json_response({"ok": True} | out)


def add_routes(app: web.Application) -> None:
    app.router.add_get("/api/venues", api_venues)
    app.router.add_post("/api/venues/{action:use|save-as|rename|delete}", api_change)
