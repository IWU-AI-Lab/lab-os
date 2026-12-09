"""AI Control's endpoints (/api/ai-calls, /api/ai-pictures, /api/ai-programs, /api/ai-resume,
/api/ai-task, /api/ai-task/finished, /api/ai-memory).
"""

import json
import logging

from aiohttp import web

from lab_os.activity import note
from lab_os.ai.task_loop import TaskRefused
from lab_os.asker import asked_by
from lab_os.hub.app_state import AI_TASK, BRAIN, MCP, PROGRAMS, TOOLS
from lab_os.teleop.server import AI_STOP, LOOP, ROBOT_PLUGINS, asker_of, screen_may_drive

log = logging.getLogger(__name__)


async def api_ai_calls(request: web.Request) -> web.Response:
    """The robot tools' calls this run (newest last), for the AI Control page."""
    try:
        after = float(request.query.get("after", 0))
    except ValueError:
        raise web.HTTPBadRequest(text="after must be a number (epoch seconds)") from None
    app = request.app
    tools = app[TOOLS]
    calls = [c for c in tools.calls.entries if c["t"] > after]
    mcp = app[MCP]
    return web.json_response(
        {
            "calls": calls[-50:],
            "mcp": mcp.url if mcp and not mcp.failed else None,
            "motion_allowed": app[BRAIN].venue.motion_allowed,
            "may_drive": screen_may_drive(request),  # this screen (issue #695)
            "control": tools.who_has_control(),
            "programs": app[PROGRAMS].summary(),
            "may_forget": _may_start_task(request),
            "ai_stop": app[AI_STOP].status(),
            "may_resume": _may_start_task(request),
        },
        dumps=lambda o: json.dumps(o, default=str),
    )


async def api_ai_picture(request: web.Request) -> web.Response:
    """A move's before or after picture in the AI tool log (issue #566), for AI Control."""
    jpeg = request.app[TOOLS].calls.picture(request.match_info["name"])
    if jpeg is None:
        raise web.HTTPNotFound(text="no such picture in this run's AI tool log")
    return web.Response(body=jpeg, content_type="image/jpeg")


async def api_ai_programs_end(request: web.Request) -> web.Response:
    """AI Control's Forget: end a program session (its variables and pictures go). Only a screen
    that may drive (issue #626)."""
    if not _may_start_task(request):
        message = "Only a screen that may drive can forget the program memory."
        return web.json_response({"ok": False, "message": message}, status=403)
    try:
        name = str((await request.json()).get("session") or "")
    except (ValueError, AttributeError):
        name = ""
    ended = request.app[PROGRAMS].end(name)
    return web.json_response({"ok": ended, "programs": request.app[PROGRAMS].summary()})


async def api_ai_resume(request: web.Request) -> web.Response:
    """AI Control's Resume (issue #652): after a person's STOP, Claude Code and the other MCP
    clients may move a robot again. It moves nothing. Only a screen that may drive."""
    if not _may_start_task(request):
        message = "Only a screen that may drive can press Resume."
        return web.json_response({"ok": False, "message": message}, status=403)
    stop = request.app[AI_STOP]
    if stop.stopped:
        stop.resume()
        log.info("Resume pressed on AI Control (%s)", request.remote)
        note(request.app, "Resume pressed on AI Control: AI tools may move a robot again")
    return web.json_response({"ok": True, "ai_stop": stop.status()})


async def api_ai_task(request: web.Request) -> web.Response:
    """AI Control's Task panel (issue #567): on or off, the limits, the setups and robots, the
    task now or the last one, and whether this page may start one."""
    out = request.app[AI_TASK].status() | {"may_start": _may_start_task(request)}
    return web.json_response(out, dumps=lambda o: json.dumps(o, default=str))


def _stops(app: web.Application) -> int:
    """Every STOP so far, on any page: the arms' (both) and each robot plug-in's (the
    Raspbot's). An AI task ends when it grows."""
    loop = app[LOOP]
    left = loop.left.stops if loop.left else 0
    return loop.stops + left + sum(p.stops(app) for p in app.get(ROBOT_PLUGINS, ()))


def _may_start_task(request: web.Request) -> bool:
    """A task moves a robot: only from this computer, or a device that may drive (drive_from)."""
    return screen_may_drive(request)


async def api_ai_task_start(request: web.Request) -> web.Response:
    """{"task", "model", "robot", "continue"}: the brain runs the AI's loop for this task (Start).
    It ends if this screen loses May drive (issue #653). "continue" true (Continue, issue #694):
    the task is a reply to the robot's last task; the same permission rules."""
    asker = asker_of(request)
    if not _may_start_task(request):
        return web.json_response(
            {"ok": False, "message": "Start a task on the brain's computer."}, status=403
        )
    try:
        body = await request.json()
        body = body if isinstance(body, dict) else {}
    except ValueError:
        body = {}
    try:
        with asked_by(asker):
            status = request.app[AI_TASK].start(
                str(body.get("task") or ""),
                body.get("model") or None,
                str(body.get("robot") or ""),
                continues=body.get("continue") is True,
            )
    except TaskRefused as e:
        return web.json_response({"ok": False, "message": str(e)}, status=409)
    return web.json_response({"ok": True} | status, dumps=lambda o: json.dumps(o, default=str))


async def api_ai_task_finished(request: web.Request) -> web.Response:
    """AI Control's Finished Tasks list (issue #707): the newest first, to compare the models."""
    return web.json_response({"tasks": request.app[AI_TASK].history.entries()})


async def api_ai_memory(request: web.Request) -> web.Response:
    """AI Control's Memory list (issue #569): the chosen robot's notes and programs, newest
    first, and whether this page may delete one."""
    robot = request.query.get("robot", "")
    try:
        entries = request.app[AI_TASK].memory.entries(robot)
    except ValueError:
        entries = []
    out = {"robot": robot, "entries": entries, "may_delete": _may_start_task(request)}
    return web.json_response(out)


async def api_ai_memory_delete(request: web.Request) -> web.Response:
    """{"robot", "id"}: delete one note or program from the robot's memory (Delete)."""
    if not _may_start_task(request):
        return web.json_response(
            {"ok": False, "message": "Delete a note on the brain's computer."}, status=403
        )
    try:
        body = await request.json()
        body = body if isinstance(body, dict) else {}
    except ValueError:
        body = {}
    robot, entry = str(body.get("robot") or ""), str(body.get("id") or "")
    memory = request.app[AI_TASK].memory
    try:
        gone = memory.delete(robot, entry)
    except ValueError:
        gone = False
    if not gone:
        return web.json_response({"ok": False, "message": "There is no such note."}, status=404)
    return web.json_response({"ok": True, "entries": memory.entries(robot)})


def add_routes(app: web.Application) -> None:
    app.router.add_get("/api/ai-calls", api_ai_calls)
    app.router.add_get("/api/ai-pictures/{name}", api_ai_picture)
    app.router.add_post("/api/ai-programs/end", api_ai_programs_end)
    app.router.add_post("/api/ai-resume", api_ai_resume)
    app.router.add_get("/api/ai-task", api_ai_task)
    app.router.add_post("/api/ai-task/start", api_ai_task_start)
    app.router.add_get("/api/ai-task/finished", api_ai_task_finished)
    app.router.add_get("/api/ai-memory", api_ai_memory)
    app.router.add_post("/api/ai-memory/delete", api_ai_memory_delete)
