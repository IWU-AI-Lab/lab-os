"""The Quest's view on the brain's computer (/api/quest-view, scrcpy, quick job 36)."""

import asyncio

from aiohttp import web

from lab_os.hub.app_state import QUEST_VIEW, QUEST_WIFI
from lab_os.quest_view import QuestViewError
from lab_os.teleop.server import is_local


async def api_quest_view(request: web.Request) -> web.Response:
    """The Quest's view (quick job 36): can it start, is it on. `here`: the asking page is on the
    brain's computer, where the window opens (only there can start it)."""
    status = await asyncio.to_thread(request.app[QUEST_VIEW].status)
    return web.json_response(status | {"here": is_local(request)})


async def api_quest_view_start(request: web.Request) -> web.Response:
    if not is_local(request):
        raise web.HTTPForbidden(text="The Quest's view opens on the brain's computer, from there.")
    try:
        body = await request.json()
    except ValueError:
        body = {}
    name = (body or {}).get("headset") if isinstance(body, dict) else None
    status, out = await quest_view_start(request.app, name or None)
    return web.json_response(out, status=status)


async def quest_view_start(app: web.Application, headset: str | None = None) -> tuple[int, dict]:
    """Open the Quest's view here (the strip's button, and the MCP tool, quick job 80)."""
    try:
        headset = await asyncio.to_thread(app[QUEST_VIEW].start, headset)
    except QuestViewError as e:
        return 400, {"ok": False, "message": str(e)}
    except OSError as e:
        return 500, {"ok": False, "message": f"scrcpy didn't start: {e}"}
    return 200, {"ok": True, "headset": headset}


async def api_quest_view_wifi(request: web.Request) -> web.Response:
    """The Quest view menu's Connect on Wi-Fi (issue #459): `lab-os quest-view --wifi` from the
    page. `ready`: a headset is on Wi-Fi now, so the cable can come out."""
    if not is_local(request):
        raise web.HTTPForbidden(text="Connect on Wi-Fi runs on the brain's computer, from there.")
    try:
        said = await asyncio.to_thread(request.app[QUEST_WIFI])
    except QuestViewError as e:
        return web.json_response({"ok": False, "lines": [str(e)], "ready": False}, status=400)
    return web.json_response(
        {"ok": True, "lines": [s for s, _ in said], "ready": any(r for _, r in said)}
    )


async def api_quest_view_stop(request: web.Request) -> web.Response:
    if not is_local(request):
        raise web.HTTPForbidden(text="The Quest's view is closed on the brain's computer.")
    return web.json_response(await quest_view_stop(request.app))


async def quest_view_stop(app: web.Application) -> dict:
    stopped = await asyncio.to_thread(app[QUEST_VIEW].stop)
    return {"ok": True, "stopped": stopped}


async def _quest_view_task(app: web.Application):
    yield
    app[QUEST_VIEW].stop()  # the brain stops: so does its window


def add_routes(app: web.Application) -> None:
    app.router.add_get("/api/quest-view", api_quest_view)
    app.router.add_post("/api/quest-view/start", api_quest_view_start)
    app.router.add_post("/api/quest-view/stop", api_quest_view_stop)
    app.router.add_post("/api/quest-view/wifi", api_quest_view_wifi)
