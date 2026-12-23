"""A small sample robot plug-in (issue #477): a fake robot of kind `sample-bot`, with one page, a
Command Center module, a 3D model, a Diagnostics card and a place on the live device list.
docs/dev/add-a-robot.md builds the same one step by step. The tests register it
(`lab_os.plugins.register`); a real plug-in is a folder in src/lab_os/plugins/."""

from pathlib import Path

from aiohttp import web

from lab_os.plugins import Page, RobotPlugin
from lab_os.tools.mcp_server import MOVE

SAMPLE = "sample1"  # the sample robot's name in devices.yaml


class SampleBot:
    """The robot: it only remembers what it did."""

    def __init__(self):
        self.connected = True
        self.stops = self.drives = 0

    def stop(self):
        self.stops += 1


BOT = web.AppKey("sample_bot", SampleBot)  # where the robot is kept in the app


async def stop(app) -> None:
    bot = app.get(BOT)
    if bot is not None:
        bot.stop()


def start(app, parts):
    app[BOT] = SampleBot()

    @parts.server.tool()
    async def sample_status() -> dict:
        """Read the sample robot."""
        return {"connected": app[BOT].connected}

    @parts.server.tool(annotations=MOVE)  # MOVE: refused while a STOP is on, with no other code
    async def sample_drive() -> dict:
        """Drive the sample robot."""
        app[BOT].drives += 1
        return {"result": "done"}


def live(app, registry) -> list[dict]:
    return [
        {
            "id": SAMPLE,
            "name": SAMPLE,
            "kind": "robot",
            "known": SAMPLE in registry.devices,
            "what": "The sample robot",
            "via": "network",
            "model": "sample-bot",
        }
    ]


def diagnostics(app) -> list[dict]:
    return [
        {
            "id": SAMPLE,
            "name": SAMPLE,
            "kind": "robot",
            "connected": True,
            "what": "",
            "panel": {"fake": True},
        }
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
    start=start,
    live=live,
    diagnostics=diagnostics,
)
