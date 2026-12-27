"""AI Control's endpoints (/api/ai-calls, /api/ai-pictures, /api/ai-programs,
/api/ai-task, /api/ai-task/finished, /api/ai-memory, /api/ai-mode).
"""

import json

from aiohttp import web

from lab_os import config
from lab_os.activity import note
from lab_os.ai.task_loop import TaskRefused
from lab_os.asker import asked_by
from lab_os.hub.app_state import AI_TASK, BRAIN, MCP, PROGRAMS, TOOLS
from lab_os.hub.new_arms import open_for_task
from lab_os.permissions import MODES, PERMISSIONS, READ_ONLY, AiRequest, ai_request
from lab_os.teleop.server import ARMS, STOP_DESK, asker_of, json_object, screen_may_drive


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
            "motion_allowed": app[BRAIN].rules.motion_allowed,
            "may_drive": screen_may_drive(request),  # this screen (issue #695)
            "control": tools.right.who_has_control(),
            "programs": app[PROGRAMS].summary(),
            "may_forget": screen_may_drive(request),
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
    if not screen_may_drive(request):
        message = "Only a screen that may drive can forget the program memory."
        return web.json_response({"ok": False, "message": message}, status=403)
    try:
        name = str((await request.json()).get("session") or "")
    except (ValueError, AttributeError):
        name = ""
    ended = request.app[PROGRAMS].end(name)
    return web.json_response({"ok": ended, "programs": request.app[PROGRAMS].summary()})


async def api_ai_task(request: web.Request) -> web.Response:
    """AI Control's Task panel (issue #567): on or off, the limits, the setups and robots, the
    task now or the last one, and whether this page may start one."""
    out = request.app[AI_TASK].status() | {"may_start": screen_may_drive(request)}
    out["ai_mode_default"] = PERMISSIONS.default
    for robot in out["robots"]:
        robot["may_drive"] = screen_may_drive(request, robot["name"])
        # what a change to Read-only does to a program that an AI moves this robot with now
        programs = request.app[STOP_DESK].programs()
        ends = [p.warning for p in programs if p.ai and p.robot == robot["name"] and p.warning]
        robot["read_only_warning"] = ends[0] if ends else ""
    return web.json_response(out, dumps=lambda o: json.dumps(o, default=str))


async def api_ai_task_start(request: web.Request) -> web.Response:
    """{"task", "model", "robot", "continue", "device"}: the brain runs the AI's loop for this task
    (Start). Only from a screen that may drive that robot. It ends if the screen loses the robot
    (issue #653). "continue" true (Continue, issue #694): the task is a reply to the robot's last
    task; the same permission rules."""
    asker = asker_of(request)
    try:
        body = await request.json()
        body = body if isinstance(body, dict) else {}
    except ValueError:
        body = {}
    if not screen_may_drive(request, str(body.get("robot") or "")):
        return web.json_response({"ok": False, "message": MAY_NOT_START}, status=403)
    task, robot = request.app[AI_TASK], str(body.get("robot") or "")
    words = (str(body.get("task") or ""), body.get("model") or None, robot)
    try:
        # the task's questions (a higher Max Speed) go to this screen
        with asked_by(asker), ai_request(AiRequest(device=str(body.get("device") or "")[:32])):
            if robot in request.app[ARMS].waiting:  # a borrowed arm opens for its task (#784)
                task.check(*words)  # not for a task that can't start
                if why := await open_for_task(request.app, robot):
                    raise TaskRefused(why)
            status = task.start(*words, continues=body.get("continue") is True)
    except TaskRefused as e:
        return web.json_response({"ok": False, "message": str(e)}, status=409)
    return web.json_response({"ok": True} | status, dumps=lambda o: json.dumps(o, default=str))


MAY_NOT_START = (
    "This screen may not drive that robot. Start the task on the brain's computer, or permit the "
    "robot for this screen in the Command Center."
)


async def api_ai_mode(request: web.Request) -> web.Response:
    """{"mode": "default" | "auto" | "ask" | "read-only"}: the AI mode of one robot (the Task
    panel's AI mode, issue #777). Only a person changes it, on a screen that may drive the robot. A
    change to Read-only ends the AI's move at once."""
    robot, desk = request.match_info["robot"], request.app[STOP_DESK]
    if robot not in desk.names():
        raise web.HTTPNotFound(text=f"No robot called {robot}.")
    if not screen_may_drive(request, robot):
        message = f"Only a screen that may drive {robot} can change its AI mode."
        return web.json_response({"ok": False, "message": message}, status=403)
    body = await json_object(request)
    try:
        PERMISSIONS.set_mode(robot, body.get("mode"))
    except ValueError as e:
        return web.json_response({"ok": False, "message": str(e)}, status=400)
    except (config.ConfigError, OSError) as e:
        message = f"The mode is valid now, but it is not saved: {e}"
        return web.json_response({"ok": False, "message": message}, status=500)
    finally:
        if PERMISSIONS.mode(robot) == READ_ONLY:
            await desk.end_ai_moves([robot], "AI mode: Read-only")
    mode = PERMISSIONS.mode(robot)
    note(request.app, f"AI mode of {robot}: {MODES[mode]}")
    return web.json_response({"ok": True, "own": PERMISSIONS.own(robot), "mode": mode})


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
    out = {"robot": robot, "entries": entries, "may_delete": screen_may_drive(request, robot)}
    return web.json_response(out)


async def api_ai_memory_delete(request: web.Request) -> web.Response:
    """{"robot", "id"}: delete one note or program from the robot's memory (Delete)."""
    try:
        body = await request.json()
        body = body if isinstance(body, dict) else {}
    except ValueError:
        body = {}
    robot, entry = str(body.get("robot") or ""), str(body.get("id") or "")
    if not screen_may_drive(request, robot):
        return web.json_response(
            {"ok": False, "message": "Delete a note on the brain's computer."}, status=403
        )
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
    app.router.add_get("/api/ai-task", api_ai_task)
    app.router.add_post("/api/ai-task/start", api_ai_task_start)
    app.router.add_get("/api/ai-task/finished", api_ai_task_finished)
    app.router.add_post("/api/ai-mode/{robot}", api_ai_mode)
    app.router.add_get("/api/ai-memory", api_ai_memory)
    app.router.add_post("/api/ai-memory/delete", api_ai_memory_delete)
