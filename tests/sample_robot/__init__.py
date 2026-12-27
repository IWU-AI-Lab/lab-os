"""A small sample robot plug-in (issue #477): fake robots of kind `sample-bot`, with one page, a
Command Center module, a 3D model, a Diagnostics card and a place on the live device list. It takes
any number of them (issue #781). docs/dev/add-a-robot.md builds the same one step by step. The tests
register it (`lab_os.plugins.register`); a real plug-in is a folder in src/lab_os/plugins/."""

from pathlib import Path

from aiohttp import web
from mcp.server.mcpserver.exceptions import ToolError

from lab_os.plugins import Page, RobotPlugin
from lab_os.plugins.base import WhichRobot, devices_of, which_robot
from lab_os.plugins.robot_pages import http_robot, robot_list
from lab_os.tools.mcp_server import MOVE

SAMPLE = "sample1"  # the robot when `lab-os serve` gives none


class SampleBot:
    """The robot: it only remembers what it did."""

    def __init__(self, name: str = SAMPLE):
        self.name = name
        self.connected = True
        self.stops = self.drives = 0

    def stop(self):
        self.stops += 1


BOTS = web.AppKey("sample_bots", dict)  # where the robots are kept in the app: name → robot


def connect(registry) -> list[SampleBot]:
    return [SampleBot(d.name) for d in devices_of(registry, "sample-bot")]


async def stop(app, robot: str) -> None:
    for bot in app.get(BOTS, {}).values():
        if robot in ("", bot.name):
            bot.stop()


async def status(request: web.Request) -> web.Response:
    """The robot that the page's address names (`?robot=`), and the page's Robot list."""
    bots = request.app[BOTS]
    return web.json_response({"name": http_robot(bots, request).name, "robots": robot_list(bots)})


def start(app, parts):
    bots = app[BOTS] = {bot.name: bot for bot in parts.robots or [SampleBot()]}
    app.router.add_get("/api/sample/status", status)

    def pick(robot: str | None) -> SampleBot:
        try:
            return bots[which_robot(bots, robot, "Sample")]
        except WhichRobot as e:
            raise ToolError(f"Refused: {e}") from e

    @parts.server.tool()
    async def sample_status(robot: str | None = None) -> dict:
        """Read the sample robot."""
        bot = pick(robot)
        return {"name": bot.name, "connected": bot.connected}

    @parts.server.tool(annotations=MOVE)  # MOVE: refused while a STOP is on, with no other code
    async def sample_drive(robot: str | None = None) -> dict:
        """Drive the sample robot."""
        pick(robot).drives += 1
        return {"result": "done"}


def live(app, registry) -> list[dict]:
    return [
        {
            "id": bot.name,
            "name": bot.name,
            "kind": "robot",
            "known": bot.name in registry.devices,
            "what": "The sample robot",
            "via": "network",
            "model": "sample-bot",
        }
        for bot in app[BOTS].values()
        if bot.connected
    ]


def diagnostics(app) -> list[dict]:
    return [
        {
            "id": bot.name,
            "name": bot.name,
            "kind": "robot",
            "connected": bot.connected,
            "what": "",
            "panel": {"fake": True},
        }
        for bot in app[BOTS].values()
    ]


PLUGIN = RobotPlugin(
    name="sample",
    title="Sample",
    kinds=("sample-bot",),
    stop=stop,
    pages=(
        Page(
            "sample",
            "/sample",
            "Sample Control",
            "Drive the sample robot.",
            icon="i-pi",
            file="sample.html",
        ),
    ),
    modules=("sample",),
    models={"sample-bot": "/plugins/sample/model.js"},
    web=Path(__file__).parent / "web",
    connect=connect,
    start=start,
    live=live,
    diagnostics=diagnostics,
)
