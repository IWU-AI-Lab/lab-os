"""Issue #652: after a person's STOP, Claude Code and Codex (MCP clients) move a robot only after
Resume on AI Control. Fake robots, and an MCP client as those tools are."""

import asyncio
import json

import pytest
from headless import launch
from mcp import Client
from test_ai_task import call, ended, scripted, setup_for, task_app
from test_hub_server import make_app
from test_robot_tools import _free_port
from test_ros2_plugin import until

from lab_os import plugins
from lab_os.ai_stop import REFUSED
from lab_os.devices import Device, Registry
from lab_os.hub import shutdown_api
from lab_os.hub.server import BRAIN, LOOP, TOOLS
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.so101 import training
from lab_os.teleop import server as srv
from lab_os.tools.mcp_server import McpHttp

HAND = {"pos": [0, 1, 0], "quat": [0, 0, 0, 1], "grip": 0, "trigger": 0, "buttons": {"a": True}}
PRESS_A = {"type": "xr_input", "t": 1, "hands": {"right": HAND}}
TURN = {"joints": {"shoulder_pan": 5}, "relative": True}


def every_robot():
    """A brain with the fake arm, the fake Raspbot and the fake ROS 2 robot."""
    on = plugins.active(Registry({"fake-arm": Device("fake-arm", "fake")}), ["raspbot", "ros2"])
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    return make_app(robots={"raspbot": desk}, plugins=on), desk


def server_of(app):
    return app[BRAIN].chat.tools.server


async def press_stop(client, app, path="/ws?role=monitor", message=None):
    before = app[srv.AI_STOP].at
    async with client.ws_connect(path) as ws:
        await ws.send_json(message or {"type": "stop", "device": "pi7"})
        await until(lambda: app[srv.AI_STOP].at != before)


async def resume(client):
    return await client.post("/api/ai-resume")


async def refused(ai, tool, args=None) -> bool:
    r = await ai.call_tool(tool, args or {})
    return bool(r.is_error and r.content[0].text.endswith(f"Refused: {REFUSED}"))


async def test_stop_between_two_calls_then_resume(aiohttp_client):
    """Over HTTP, as Claude Code connects."""
    app = make_app()
    client = await aiohttp_client(app)
    http = McpHttp(server_of(app), _free_port())
    serving = asyncio.create_task(http.serve())
    try:
        await until(lambda: http.uvicorn.started)
        async with Client(http.url) as ai:
            assert not (await ai.call_tool("move_joints", TURN)).is_error
            await press_stop(client, app)  # nothing moves now
            pan = app[LOOP].arm.read_joints()["shoulder_pan"]
            assert await refused(ai, "move_joints", TURN)
            assert await refused(ai, "move_joints", TURN)  # each time, not only the next call
            last = app[TOOLS].calls.entries[-1]  # AI Control shows it
            assert (last["tool"], last["outcome"]) == ("move_joints", "refused")
            r = await (await resume(client)).json()
            assert r["ok"] and r["ai_stop"]["stopped"] is False
            await asyncio.sleep(0.2)
            assert app[LOOP].arm.read_joints()["shoulder_pan"] == pan  # Resume moves nothing
            assert not (await ai.call_tool("move_joints", TURN)).is_error
            assert app[LOOP].arm.read_joints()["shoulder_pan"] == pytest.approx(pan + 5, abs=1)
    finally:
        await http.shutdown()
        await asyncio.wait_for(serving, 5)


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("/ws?role=monitor", {"type": "stop"}),  # also the Phone Remote
        ("/ws", PRESS_A),
        ("/ws/raspbot", {"type": "stop", "device": "pi7"}),
        ("/ws/ros2", {"type": "stop", "device": "pi7"}),
    ],
)
async def test_one_stop_stops_the_ai_for_every_robot(aiohttp_client, path, message):
    app, desk = every_robot()
    client = await aiohttp_client(app)
    async with Client(server_of(app)) as ai:
        await press_stop(client, app, path, message)
        desk.bot.sent.clear()
        tools = (await ai.list_tools()).tools
        moves = {t.name for t in tools if t.annotations and t.annotations.open_world_hint}
        assert {"move_to", "run_program", "wave_arm", "raspbot_drive", "ros2_drive"} <= moves
        for tool in sorted(moves):
            assert await refused(ai, tool), tool
        assert app[LOOP].motion is None and not desk.bot.sent
        assert (await resume(client)).status == 200  # one Resume for all
        back = {"direction": "back", "cm": 1}
        assert not (await ai.call_tool("raspbot_drive", back)).is_error
        assert not (await ai.call_tool("move_joints", TURN)).is_error


async def test_what_still_works_after_stop(aiohttp_client):
    app, _ = every_robot()
    client = await aiohttp_client(app)
    preview = {"moves": [{"tool": "move_joints", "joints": {"shoulder_pan": 5}}]}
    async with Client(server_of(app)) as ai:
        r = json.loads((await ai.call_tool("preview_move", preview)).content[0].text)
        assert r["can_move_now"] is True
        await press_stop(client, app)
        for tool in ("arm_status", "list_poses", "raspbot_status", "ros2_status"):
            assert not (await ai.call_tool(tool, {})).is_error, tool
        r = json.loads((await ai.call_tool("preview_move", preview)).content[0].text)
        assert r["result"] == "ok" and r["can_move_now"] is False and "Resume" in r["now"]
        for tool in ("stop", "raspbot_stop", "ros2_stop"):
            assert not (await ai.call_tool(tool, {})).is_error, tool
        assert app[srv.AI_STOP].stopped  # the AI's stop does not end the person's STOP


async def test_the_ais_own_stop_needs_no_resume():
    app, _ = every_robot()
    async with Client(server_of(app)) as ai:
        for tool in ("stop", "raspbot_stop", "ros2_stop"):
            await ai.call_tool(tool, {})
        assert not app[srv.AI_STOP].stopped
        assert not (await ai.call_tool("move_joints", TURN)).is_error


async def test_no_ai_tool_ends_the_stop(aiohttp_client, monkeypatch):
    """A restart has no STOP any more, and LeRobot Control moves the green arm."""
    done = []

    async def did(*a, **kw):
        done.append(a)
        return {"ok": True}

    monkeypatch.setattr(shutdown_api, "stop_brain", did)
    monkeypatch.setattr(training, "lerobot_start", did)
    monkeypatch.setattr(training, "lerobot_stop", did)
    registry = Registry({"so101-white": Device("so101-white", "so101_follower")})
    app = make_app(plugins=plugins.active(registry, []))
    client = await aiohttp_client(app)
    async with Client(server_of(app)) as ai:
        assert not [t.name for t in (await ai.list_tools()).tools if "resume" in t.name]
        await press_stop(client, app)
        assert await refused(ai, "restart_lab_os")
        assert await refused(ai, "training_lerobot_teleop", {"on": True})
        assert not done
        assert not (await ai.call_tool("training_lerobot_teleop", {"on": False})).is_error
        await resume(client)
        assert not (await ai.call_tool("restart_lab_os", {})).is_error
        assert len(done) == 2


async def test_the_assistant_and_a_task_need_no_resume(aiohttp_server, aiohttp_client):
    steps = [call("move_joints", **TURN), call("finish", result="done", summary="Turned.")]
    app, task = task_app(setup_for(await aiohttp_server(scripted(steps, []))))
    client = await aiohttp_client(app)
    await press_stop(client, app)
    # the assistant's tools run in the brain, with no MCP client
    assert not (await server_of(app).call_tool("move_joints", TURN)).is_error
    program = await server_of(app).call_tool("run_program", {"code": "gripper(50)"})
    assert json.loads(program.content[0].text)["result"] == "done"
    body = {"task": "Turn", "model": "arm", "robot": app[TOOLS].name}
    assert (await (await client.post("/api/ai-task/start", json=body)).json())["ok"]
    assert (await ended(task))["result"] == "done"
    assert app[srv.AI_STOP].stopped  # and Claude Code still waits


async def test_resume_needs_may_drive(aiohttp_client, monkeypatch):
    app = make_app()
    client = await aiohttp_client(app)
    monkeypatch.setattr(srv, "is_local", lambda request: False)
    await press_stop(client, app)
    d = await (await client.get("/api/ai-calls")).json()
    assert d["ai_stop"]["stopped"] is True and d["may_resume"] is False
    r = await resume(client)
    assert r.status == 403 and "may drive" in (await r.json())["message"]
    assert app[srv.AI_STOP].stopped
    app[srv.DRIVE_FROM].add("127.0.0.1")
    assert (await (await client.get("/api/ai-calls")).json())["may_resume"] is True
    assert (await resume(client)).status == 200 and not app[srv.AI_STOP].stopped


async def test_ai_control_shows_it_with_resume(aiohttp_server):
    app = make_app()
    server = await aiohttp_server(app)
    p, browser = await launch()
    try:
        page = await browser.new_page(viewport={"width": 800, "height": 480})
        await page.goto(f"http://127.0.0.1:{server.port}/ai", wait_until="domcontentloaded")
        card = page.locator("#ai-stopped")
        await page.wait_for_function("document.querySelector('#c-motion').textContent !== '—'")
        assert not await card.is_visible()
        srv.stop_programs(app, "pi7")
        await card.wait_for(state="visible", timeout=15_000)
        text = await card.inner_text()
        assert "STOP was pressed on pi7" in text and "until you press Resume" in text
        assert await page.locator("#stop").is_visible()
        await page.click("#resume")
        await card.wait_for(state="hidden", timeout=15_000)
        assert not app[srv.AI_STOP].stopped
    finally:
        await browser.close()
        await p.stop()
