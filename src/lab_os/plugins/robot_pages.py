"""A robot page that has one robot or several (issue #781): Raspbot Control, ROS 2 Control, more.

Every request of the page says its robot in the address: `?robot=raspbot2`, on the page itself, its
WebSocket and its camera stream. An address without a name is still good. The page gets the list of
its robots in each status (`robot_list`), and its Robot list is /web/robot-list.js.

The robots are a dictionary of name → controller (`plugins.desk.Desk`) with a `connected`.
"""

from collections.abc import Mapping

from aiohttp import web

from lab_os.plugins.base import WhichRobot


def page_robot(desks: Mapping[str, object], request: web.Request):
    """The controller of the robot that this request is for: the one that the address names, else
    the first that is connected, else the first. WhichRobot: there is none of this name."""
    asked = request.query.get("robot", "")
    if asked:
        if asked not in desks:
            raise WhichRobot(f"There is no robot called {asked} here. Choose another robot.")
        return desks[asked]
    every = list(desks.values())
    return next((d for d in every if d.connected), every[0])


def http_robot(desks: Mapping[str, object], request: web.Request):
    """The same for a request with no socket: 404 with the sentence."""
    try:
        return page_robot(desks, request)
    except WhichRobot as e:
        raise web.HTTPNotFound(text=str(e)) from None


def robot_list(desks: Mapping[str, object]) -> list[dict]:
    """The page's robots, for its Robot list."""
    return [{"name": name, "connected": d.connected} for name, d in desks.items()]


async def no_robot(
    request: web.Request, desks: Mapping[str, object], why: WhichRobot
) -> web.WebSocketResponse:
    """The page's address names a robot that is not here: the page says it, and shows its list."""
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    await ws.send_json({"type": "no_robot", "message": str(why), "robots": robot_list(desks)})
    await ws.close()
    return ws
