"""Issue #665: the Raspbot's Max Speed (the limit for the pages, the Quest and the AI), and the
speed that the AI chooses up to it, on the fake Raspbot."""

import asyncio
import json
import shutil
import subprocess

import aiohttp
import pytest
from test_ai_task import call, ended, scripted, setup_for, task_app
from test_hub_server import SRC, make_app
from test_robot_tools import _free_port

from lab_os import config, settings
from lab_os.devices import Device, Registry
from lab_os.hub.server import BRAIN, ROBOT_TOOLS
from lab_os.plugins.raspbot import driver as raspbot
from lab_os.plugins.raspbot import moves
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk, TcpRaspbot
from lab_os.plugins.raspbot.page import RASPBOT
from lab_os.teleop import server as teleop
from lab_os.tools.mcp_server import McpHttp


@pytest.fixture(autouse=True)
def _fast(monkeypatch):
    """The fake car stands still at once: no wait for it after a move."""
    monkeypatch.setattr(moves, "STILL_S", 0.01)
    monkeypatch.setattr(moves, "READINGS_S", 0.01)


async def until(check, timeout: float = 3.0) -> None:
    async with asyncio.timeout(timeout):
        while not check():
            await asyncio.sleep(0.01)


async def status_with(ws, **want) -> dict:
    """The page's next status that has these values."""
    async with asyncio.timeout(3):
        while True:
            m = await ws.receive_json()
            if m["type"] == "raspbot_status" and all(m[k] == v for k, v in want.items()):
                return m


def car_app():
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    app = make_app(robots={"raspbot": desk})
    return app, desk, app[ROBOT_TOOLS][0]


# ---- Max Speed: the limit for everyone ----


async def test_max_speed_limits_a_page_and_the_quest_and_the_slider_jumps(aiohttp_client):
    app, desk, _ = car_app()
    client = await aiohttp_client(app)
    async with (
        client.ws_connect("/ws/raspbot") as page,
        client.ws_connect("/ws/raspbot") as quest,
    ):
        await status_with(page, max_speed=0.5, speed=0.5)
        await page.send_json({"type": "set_speed", "speed": 0.9})  # past Max Speed: the brain says
        await page.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: desk.bot.last == ("drive", 0.5, 0.5, 0.5, 0.5))
        # valid at once, while it drives, and the slider jumps on both pages
        await quest.send_json({"type": "set_max_speed", "max_speed": 0.3})
        await status_with(page, max_speed=0.3, speed=0.3)
        await status_with(quest, max_speed=0.3, speed=0.3)
        await page.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: desk.bot.last == ("drive", 0.3, 0.3, 0.3, 0.3))
        await page.send_json({"type": "release"})
        await until(lambda: desk.driver is None)
        await quest.send_json({"type": "drive", "dir": "stick", "stick": [1, 0, 0]})  # full stick
        await until(lambda: desk.bot.last == ("drive", 0.3, 0.3, 0.3, 0.3))
        await quest.send_json({"type": "set_max_speed", "max_speed": 0.8})
        await status_with(quest, max_speed=0.8, speed=0.3)  # a higher Max Speed moves no slider


def test_max_speed_is_kept_after_a_restart():
    assert RaspbotDesk(FakeRaspbot()).max_speed == 0.5
    RaspbotDesk(FakeRaspbot()).set_max_speed(0.35)
    registry = Registry({"r": Device("raspbot1", "raspbot", host="10.0.0.5", speed=0.5)})
    desk = raspbot.from_registry(registry)
    assert desk.max_speed == 0.35 and desk.speed == 0.35
    for bad in ("max_speed: fast", "max_speed: .nan", "max_speed", "{"):
        (config.local_dir() / raspbot.MAX_SPEED_FILE).write_text(bad)
        assert RaspbotDesk(FakeRaspbot()).max_speed == 0.5


def test_max_speed_stays_a_number_from_1_to_100_percent():
    desk = RaspbotDesk(FakeRaspbot())
    assert desk.set_max_speed(7) == 1.0 and desk.set_max_speed(-1) == 0.01
    for bad in (float("nan"), float("inf"), "x", None):
        with pytest.raises((ValueError, TypeError)):
            desk.set_max_speed(bad)
    assert desk.max_speed == 0.01


async def test_a_limit_that_cannot_be_saved_is_still_valid(monkeypatch, tmp_path):
    (tmp_path / "file").write_text("")
    monkeypatch.setattr(config, "local_dir", lambda: tmp_path / "file")
    desk = RaspbotDesk(FakeRaspbot())
    assert desk.set_max_speed(0.2) == 0.2 and desk.speed == 0.2


async def test_only_a_screen_that_may_drive_changes_max_speed(aiohttp_client, monkeypatch):
    desk = RaspbotDesk(TcpRaspbot("raspbot1", "127.0.0.1", 9))
    app = make_app(robots={"raspbot": desk})
    client = await aiohttp_client(app)
    url = "/api/raspbot/max-speed"
    assert await (await client.get(url)).json() == {"max_speed": 0.5, "may_change": True}
    r = await client.post(url, json={"max_speed": 0.6})
    assert await r.json() == {"ok": True, "max_speed": 0.6}
    for bad in ({}, {"max_speed": None}, {"max_speed": "x"}, []):
        assert (await client.post(url, json=bad)).status == 400
    monkeypatch.setattr("lab_os.plugins.raspbot.page.is_local", lambda request: False)
    assert (await (await client.get(url)).json())["may_change"] is False
    assert (await client.post(url, json={"max_speed": 1})).status == 403
    async with client.ws_connect("/ws/raspbot") as ws:
        await ws.send_json({"type": "set_max_speed", "max_speed": 1})
        await ws.send_json({"type": "set_speed", "speed": 0})
        await ws.send_json({"type": "stop"})
        await until(lambda: desk.stops == 1)  # the messages before it are done
    assert desk.max_speed == 0.6 and desk.speed == 0.5
    app[teleop.DRIVE_FROM].add("127.0.0.1")  # May drive for that screen
    assert (await client.post(url, json={"max_speed": 0.7})).status == 200


# ---- the AI chooses its speed ----


async def test_the_ai_starts_slow_and_goes_up_to_max_speed():
    _, desk, car = car_app()
    out = await car.call("drive", direction="back", cm=0.1)
    assert out["speed_pct"] == 25 and "speed_note" not in out
    assert desk.bot.sent[-2] == ("drive", -0.25, -0.25, -0.25, -0.25)
    out = await car.call("drive", direction="back", cm=0.1, speed_pct=40)
    assert out["speed_pct"] == 40 and desk.speed == 0.4
    out = await car.call("drive", direction="back", cm=0.1)  # it keeps its speed
    assert out["speed_pct"] == 40
    out = await car.call("drive", direction="back", cm=0.1, speed_pct=90)
    assert out["speed_pct"] == 50 and "raise Max Speed" in out["speed_note"]
    assert desk.bot.sent[-2] == ("drive", -0.5, -0.5, -0.5, -0.5)
    status = await car.call("status")
    assert status["speed_pct"] == 50 and status["max_speed_pct"] == 50
    assert status["person_set_limit"] is False and status["person_limit_pct"] is None


async def test_the_ai_starts_at_a_lower_max_speed():
    _, desk, car = car_app()
    desk.set_max_speed(0.1)
    assert (await car.call("turn", direction="left", degrees=0.5))["speed_pct"] == 10


async def test_a_wrong_speed_is_refused():
    app, desk, car = car_app()
    for bad in (0, -5, 101, float("nan"), "fast"):
        with pytest.raises(Exception, match="speed_pct"):
            await car.call("turn", direction="left", degrees=0.5, speed_pct=bad)
        with pytest.raises(Exception, match="speed_pct"):
            await app[BRAIN].chat.tools.server.call_tool("raspbot_approach", {"speed_pct": bad})
    assert not desk.bot.sent


async def test_a_refused_ai_move_does_not_move_the_slider():
    _, desk, car = car_app()
    page = object()
    await desk.press(page, "back")
    out = await car.call("turn", direction="left", degrees=0.5, speed_pct=10)
    assert out["result"] == "refused" and desk.speed == 0.5


async def test_the_ais_speed_shows_on_two_pages(aiohttp_client):
    app, desk, car = car_app()
    client = await aiohttp_client(app)
    async with client.ws_connect("/ws/raspbot") as a, client.ws_connect("/ws/raspbot") as b:
        move = asyncio.create_task(car.call("approach", speed_pct=35))
        await status_with(a, speed=0.35, control="other")
        await status_with(b, speed=0.35, control="other")
        desk.bot.distance_mm = 150
        assert (await asyncio.wait_for(move, 3))["result"] == "obstacle"


async def test_a_person_lowers_the_slider_during_an_ai_move(aiohttp_client):
    app, desk, car = car_app()
    client = await aiohttp_client(app)
    async with client.ws_connect("/ws/raspbot") as ws:  # it has no control of the car
        move = asyncio.create_task(car.call("approach", speed_pct=40))
        await until(lambda: desk.bot.last == ("drive", 0.4, 0.4, 0.4, 0.4))
        await ws.send_json({"type": "set_speed", "speed": 0.1})
        await until(lambda: desk.bot.last == ("drive", 0.1, 0.1, 0.1, 0.1))
        assert not move.done()  # the same move goes on, slower
        # a new Max Speed is valid during the move too
        await ws.send_json({"type": "set_max_speed", "max_speed": 0.05})
        await until(lambda: desk.bot.last == ("drive", 0.05, 0.05, 0.05, 0.05))
        await ws.send_json({"type": "set_max_speed", "max_speed": 0.5})
        await ws.send_json({"type": "set_speed", "speed": 0.1})
        await until(lambda: desk.bot.last == ("drive", 0.1, 0.1, 0.1, 0.1))
        desk.bot.distance_mm = 150
        out = await asyncio.wait_for(move, 3)
        assert out["result"] == "obstacle" and "Speed slider to 10 %" in out["speed_note"]
        # the AI cannot go faster than the person's value; slower is fine, and the limit stays
        for asked, gets in ((50, 10), (5, 5), (50, 10)):
            out = await car.call("drive", direction="back", cm=0.1, speed_pct=asked)
            assert out["speed_pct"] == gets
        status = await car.call("status")
        assert status["person_set_limit"] is True and status["person_limit_pct"] == 10
        await ws.send_json({"type": "set_speed", "speed": 0.3})  # the person moves it again
        await until(lambda: desk.person_limit == 0.3)
        out = await car.call("drive", direction="back", cm=0.1, speed_pct=50)
        assert out["speed_pct"] == 30


async def test_at_0_percent_the_car_stands_still_and_the_answer_says_why():
    _, desk, car = car_app()
    move = asyncio.create_task(car.call("approach"))
    await until(lambda: desk.moving == "forward")
    desk.set_speed(0)
    out = await asyncio.wait_for(move, 1)
    assert out["result"] == "refused" and "Speed slider to 0 %" in out["message"]
    assert desk.bot.last == ("stop",) and desk.driver is None
    sent = len(desk.bot.sent)
    out = await car.call("drive", direction="back", cm=0.5, speed_pct=50)
    assert out["result"] == "refused" and "Speed slider to 0 %" in out["message"]
    assert desk.speed == 0 and not [c for c in desk.bot.sent[sent:] if c[0] == "drive"]


async def test_a_new_ai_task_starts_at_25_percent_and_ends_the_persons_limit(
    aiohttp_server, aiohttp_client
):
    server = await aiohttp_server(
        scripted(
            [
                call("raspbot_drive", direction="back", cm=0.1),
                call(
                    "run_program",
                    code="drive('back', cm=0.1, speed_pct=45)\napproach(speed_pct=30)",
                ),
                call("finish", result="done", summary="Drove."),
            ],
            [],
        )
    )
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    app, task = task_app(setup_for(server), raspbot=desk)
    await aiohttp_client(app)
    robots = {r["name"]: r["max_speed_api"] for r in task.status()["robots"]}
    assert robots[desk.bot.name] == "/api/raspbot/max-speed"
    assert not any(api for name, api in robots.items() if name != desk.bot.name)
    desk._ai_tools.add("")  # the AI drove before, and a person set a limit
    desk.set_speed(0.1)
    assert desk.person_limit == 0.1
    task.start("Drive back", "arm", desk.bot.name)
    await until(lambda: desk.speed == 0.25 and desk.person_limit is None)
    await until(lambda: desk.bot.last == ("drive", 0.3, 0.3, 0.3, 0.3))
    desk.bot.distance_mm = 150
    assert (await ended(task))["result"] == "done"
    speeds = [abs(c[1]) for c in desk.bot.sent if c[0] == "drive"]
    assert list(dict.fromkeys(speeds)) == [0.25, 0.45, 0.3]


async def test_a_goal_that_was_not_said_keeps_the_persons_limit(aiohttp_server, aiohttp_client):
    """Since #659 a task waits for its spoken first sentence. Interrupted, it never starts."""
    seen = []
    steps = [call("finish", result="done", summary="Done.")]
    server = await aiohttp_server(scripted(steps, seen))
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    app, task = task_app(setup_for(server), raspbot=desk)
    await aiohttp_client(app)
    desk._ai_tools.add("")  # the AI drove before, and a person set a limit
    desk.set_speed(0.1)
    for said_it in (False, True):
        said = asyncio.get_running_loop().create_future()
        task.start("Drive back", "arm", desk.bot.name, said=said)
        await asyncio.sleep(0.2)
        assert desk.person_limit == 0.1 and desk.speed == 0.1  # it still waits
        said.set_result(said_it)
        await ended(task)
        if not said_it:
            assert desk.person_limit == 0.1 and desk.speed == 0.1 and not seen
    assert desk.person_limit is None and desk.speed == 0.25 and len(seen) == 1


async def test_each_ai_tools_first_move_starts_at_25_percent():
    """Two AI tools over MCP (Claude Code twice): each starts slow, also through a program."""
    app, desk, _ = car_app()
    http = McpHttp(app[BRAIN].chat.tools.server, _free_port())
    serving = asyncio.create_task(http.serve())
    await until(lambda: http.uvicorn.started)
    headers = {"accept": "application/json, text/event-stream"}
    try:
        async with aiohttp.ClientSession() as web:

            async def send(session: dict, method: str, params: dict, **more):
                body = {"jsonrpc": "2.0", "method": method, "params": params} | more
                async with web.post(http.url, json=body, headers=headers | session) as r:
                    assert r.status < 300, await r.text()
                    await r.read()
                    return r.headers.get("mcp-session-id")

            async def connect() -> dict:
                hello = {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                }
                session = {"mcp-session-id": await send({}, "initialize", hello, id=1)}
                await send(session, "notifications/initialized", {})
                return session

            async def tool(session: dict, name: str, **args) -> float:
                await send(session, "tools/call", {"name": name, "arguments": args}, id=2)
                return desk.speed

            back = {"direction": "back", "cm": 0.1}
            program = {"code": "drive('back', cm=0.1)"}
            one, two, three = await connect(), await connect(), await connect()
            assert await tool(one, "raspbot_drive", **back, speed_pct=45) == 0.45
            assert await tool(one, "raspbot_drive", **back) == 0.45
            assert await tool(one, "run_program", **program) == 0.45  # not its first move
            assert await tool(two, "raspbot_drive", **back) == 0.25
            assert await tool(one, "raspbot_drive", **back, speed_pct=40) == 0.4
            assert await tool(three, "run_program", **program) == 0.25
            desk.set_speed(0.1)  # a person's limit: a new AI tool keeps it
            four = await connect()
            assert await tool(four, "raspbot_drive", **back, speed_pct=45) == 0.1
    finally:
        await http.shutdown()
        await asyncio.wait_for(serving, 5)


async def test_the_ai_has_no_way_to_change_max_speed():
    app, desk, car = car_app()
    server = app[BRAIN].chat.tools.server  # every tool, as with Full Access
    tools = await server.list_tools()
    assert not [t.name for t in tools if "max_speed" in json.dumps(t.input_schema).lower()]
    assert not [t.name for t in tools if "max" in t.name]
    keys = [f["key"] for s in settings.read("lab") for f in s["fields"]]
    assert not [k for k in keys if "raspbot" in k.lower()]
    for name in ("set_max_speed", "start_task", "desk"):
        with pytest.raises(Exception, match="has no"):
            await car.call(name)
    out = await server.call_tool("run_program", {"code": "set_max_speed(1)"})
    assert "NameError" in out.content[0].text
    assert desk.max_speed == 0.5
    assert "Please raise Max Speed" in server.instructions


# ---- the pages ----

NUMBER_BOX = SRC / "web" / "number-box.js"
NUMBER_BOX_SCRIPT = """
const { numberBox } = await import(process.argv[1]);
class Box extends EventTarget {
  value = "50";
  blur() { this.fire("change"); this.fire("blur"); }
  fire(type, props) {
    const e = Object.assign(new Event(type, { cancelable: true }), props);
    this.dispatchEvent(e);
    return e;
  }
}
let t = 0;
const sent = [], seen = [], input = new Box();
const box = numberBox(input, (n) => sent.push(n), () => t);
const show = (n) => { box.show(n); seen.push(Number(input.value)); };
show(40);                                        // another page changed it
input.value = "6"; input.fire("input"); show(40);  // a person types: it stays
input.value = "60"; input.fire("input");
const enter = input.fire("keydown", { key: "Enter" });
t = 100; show(40);                               // an older number, still on its way
t = 1000; show(60); show(30);
input.value = ""; input.fire("input"); input.fire("change"); show(30);  // empty: not sent
console.log(JSON.stringify({ sent, seen, formSubmits: !enter.defaultPrevented }));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node isn't installed")
def test_the_max_speed_box_sends_a_finished_number_and_shows_the_brains():
    out = subprocess.run(
        [
            shutil.which("node"),
            "--input-type=module",
            "-e",
            NUMBER_BOX_SCRIPT,
            NUMBER_BOX.as_uri(),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    got = json.loads(out.stdout)
    assert got == {"sent": [60], "seen": [40, 6, 60, 60, 30, 30], "formSubmits": False}


async def test_both_pages_have_the_max_speed_box(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    raspbot_page = await (await client.get("/raspbot")).text()
    ai_page = await (await client.get("/ai")).text()
    for html in (raspbot_page, ai_page):
        assert "Max Speed <input" in html or "<span>Max Speed</span><input" in html
    assert 'id="speed" type="range" min="0" max="100"' in raspbot_page  # the slider's scale stays
    # the arrow keys change the number in the box: they do not drive the car then
    assert "e.target === speed || e.target === maxSpeed" in raspbot_page
    assert app[RASPBOT].max_speed == 0.5
