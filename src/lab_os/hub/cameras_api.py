"""The cameras' endpoints (/api/arm-cameras, /api/cameras, /api/camera-feed/{name}): the Cameras
page and the pictures of the arm pages.
"""

import asyncio

from aiohttp import web

from lab_os import camera_feed, config
from lab_os.hub.app_state import FEEDS, LIVE
from lab_os.hub.raspbot_page import RASPBOT
from lab_os.teleop.loop import TeleopLoop
from lab_os.teleop.server import LOOP
from lab_os.tools import table_map, tic_tac_toe
from lab_os.tools.table_map import TableMap

RASPBOT_CAMERA = "raspbot1-cam"  # the Cameras page's name for the Raspbot's camera


async def api_arm_cameras(request: web.Request) -> web.Response:
    """The cameras of the arms being driven, for the teleop page's pictures (quick job 63)."""
    loop: TeleopLoop = request.app[LOOP]
    out = []
    for each, side in ((loop, ""), (loop.left, "Left arm: ")):
        if each is None:
            continue
        try:
            names = await asyncio.to_thread(camera_feed.arm_cameras, each.arm.name)
        except config.ConfigError:
            names = []
        out += [{"name": n, "label": side + n.rsplit("-cam-", 1)[-1].title()} for n in names]
    return web.json_response({"arm": loop.arm.name, "cameras": out})


async def api_cameras(request: web.Request) -> web.Response:
    """Every camera plugged in now, one per USB socket (the live device list, quick job 109), and
    the Raspbot's while it is connected, for the Cameras page (quick job 93). A camera devices.yaml
    doesn't list (the webcam) is there by its socket's name. Opens nothing: the pictures come from
    /api/camera-feed (the Raspbot's: its relay), only for the cameras shown."""
    cams = live_cameras(request.app)
    game = await asyncio.to_thread(_board_game)
    for c in cams:  # the camera that sees the tic-tac-toe board gets a Board button
        c["board"] = game is not None and game[1].camera in c["names"]
    return web.json_response({"cameras": cams})


def live_cameras(app: web.Application) -> list[dict]:
    """The cameras on the live list now: {id, names, title, known} (+ stream for the Raspbot)."""
    out = [
        {"id": d["name"], "names": d["names"], "title": d["what"], "known": d["known"]}
        for d in app[LIVE].connected()
        if d["kind"] == "camera"
    ]
    out.sort(key=lambda c: (not c["known"], c["id"]))
    bot = app[RASPBOT].bot if RASPBOT in app else None
    if bot is not None and bot.connected and getattr(bot, "camera_port", 0):
        out.append(
            {
                "id": RASPBOT_CAMERA,
                "names": [bot.name],
                "title": f"{bot.name}'s camera",
                "known": True,
                "stream": "/api/raspbot/camera.mjpg",
            }
        )
    return out


def _board_game() -> tuple[TableMap, tic_tac_toe.Layout] | None:
    """The tic-tac-toe layout and its camera's table map, or None if either is missing."""
    try:
        game = tic_tac_toe.load()
    except tic_tac_toe.NoGame:
        return None
    m = table_map.load(game.camera)
    return (m, game) if m is not None else None


async def api_camera_feed(request: web.Request) -> web.Response:
    """One camera's newest picture (quick job 63). The camera opens on the first request and
    closes IDLE_S after the last; a camera another program has open is refused (409)."""
    name = request.match_info["name"]
    try:
        jpeg = await asyncio.to_thread(request.app[FEEDS].jpeg, name)
    except camera_feed.CameraError as e:
        return web.Response(status=409, text=f"{e}")
    if request.query.get("board") == "1":  # the board's cells and numbered start spots on it
        jpeg = await asyncio.to_thread(_draw_board, name, jpeg)
    return web.Response(body=jpeg, content_type="image/jpeg", headers={"Cache-Control": "no-store"})


def _draw_board(name: str, jpeg: bytes) -> bytes:
    """`jpeg` of camera `name` with the tic-tac-toe board drawn on it, as camera_snapshot draws it
    for the AI. Unchanged if `name` isn't the board's camera (or another name for its socket)."""
    game = _board_game()
    if game is None:
        return jpeg
    m, layout = game
    try:
        names = next(c["names"] for c in camera_feed.all_cameras() if name in c["names"])
    except (StopIteration, config.ConfigError):
        return jpeg
    return tic_tac_toe.draw(jpeg, m, layout) if layout.camera in names else jpeg


async def _camera_feeds_task(app: web.Application):
    yield
    await asyncio.to_thread(app[FEEDS].close_all)  # the brain stops: so do the cameras


def add_routes(app: web.Application) -> None:
    app.router.add_get("/api/arm-cameras", api_arm_cameras)
    app.router.add_get("/api/cameras", api_cameras)
    app.router.add_get("/api/camera-feed/{name}", api_camera_feed)
