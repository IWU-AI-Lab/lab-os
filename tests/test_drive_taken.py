# ruff: noqa: F811 (`key` and `full` are fixtures from other test files, used as arguments)
"""Issue #653: May drive taken away from a screen ends the AI programs, tasks and questions with
moves that this screen started. The others go on. Fake robots and a stand-in for the AI."""

import asyncio
import json

import pytest
from robots_of import the_ros2
from test_ai_task import call, ended, scripted, setup_for, task_app
from test_drive_permission import HERE, may_drive
from test_hub_server import _app_with_a_new_arm, make_app
from test_ros2_plugin import brain as ros2_brain
from test_ros2_plugin import until
from test_screen_permissions import full, tool_result  # noqa: F401 (full: a fixture)
from test_voice import SECOND, key, voice_app  # noqa: F401 (key: a fixture)
from test_voice import until as heard

from lab_os.ai.tools import TAKEN
from lab_os.asker import ASKER, DRIVE_TAKEN, Asker, asked_by
from lab_os.devices import Device, Registry
from lab_os.hub import chat_api, settings_api, voice
from lab_os.hub.new_arms import take_new_arms
from lab_os.hub.server import AI_TASK, ARMS, BRAIN, ROBOT_TOOLS, TOOLS, WAVES
from lab_os.permissions import PERMISSIONS
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.teleop import server as srv

OTHER = "192.168.8.77"  # another screen that loses May drive
TURN = call("move_joints", joints={"shoulder_pan": 25}, relative=True)


@pytest.fixture
def another_screen(monkeypatch):
    for module in (srv, chat_api, voice):
        monkeypatch.setattr(module, "is_local", lambda request: False)


@pytest.fixture
def slow_task(aiohttp_server, aiohttp_client):
    """A brain with May drive for the test's screen, and a task that turns the arm slowly, started
    from that screen: (app, client, the task loop, the requests the AI got)."""

    async def go():
        seen = []
        steps = [TURN, call("finish", result="done", summary="Turned.")]
        app, task = task_app(setup_for(await aiohttp_server(scripted(steps, seen))))
        client = await aiohttp_client(app)
        app[srv.DRIVE_FROM].update({HERE, OTHER})
        app[ARMS].right.speed_scale = 0.3
        body = {"task": "Turn", "model": "arm", "robot": app[TOOLS].right.name}
        assert (await (await client.post("/api/ai-task/start", json=body)).json())["ok"]
        await until(lambda: app[ARMS].right.motion is not None)
        return app, client, task, seen

    return go


async def take_from(client, address: str) -> None:
    body = {"addresses": [address], "allowed": False}
    assert (await (await client.post("/api/command-center/drive", json=body)).json())["ok"]


async def test_the_screens_task_ends_in_its_move(slow_task, another_screen):
    app, client, task, seen = await slow_task()
    loop = app[ARMS].right
    await may_drive(client, False)
    out = await ended(task, within_s=2)
    assert out["result"] == "stopped" and out["message"] == DRIVE_TAKEN  # its Task panel
    assert loop.frozen and loop.motion is None
    assert loop.stops == 0  # no STOP: that would end the other screens' requests
    entries = app[TOOLS].right.calls.entries  # AI Control
    move = next(e for e in entries if e["tool"] == "move_joints")
    assert move["outcome"] == "stopped" and DRIVE_TAKEN in move["result"]["message"]
    assert entries[-1]["tool"] == "ai_task" and entries[-1]["outcome"] == "stopped"
    assert entries[-1]["result"]["message"] == DRIVE_TAKEN
    last = loop.last_command
    await may_drive(client, True)  # given back: the task stays ended
    await asyncio.sleep(0.2)
    assert loop.last_command is last and len(seen) == 1


async def test_a_task_that_waits_for_the_ai_ends_too(
    aiohttp_server, aiohttp_client, another_screen
):
    server = await aiohttp_server(scripted([TURN], [], delay=3.0))
    app, task = task_app(setup_for(server))
    client = await aiohttp_client(app)
    app[srv.DRIVE_FROM].add(HERE)
    body = {"task": "Turn", "model": "arm", "robot": app[TOOLS].right.name}
    assert (await (await client.post("/api/ai-task/start", json=body)).json())["ok"]
    await may_drive(client, False)
    await may_drive(client, True)  # off and on between two looks: it ended all the same
    out = await ended(task, within_s=2)
    assert out["message"] == DRIVE_TAKEN and app[ARMS].right.last_command is None


async def test_another_screens_task_goes_on(slow_task, another_screen):
    app, client, task, _ = await slow_task()
    srv.asker_of(type("Request", (), {"remote": OTHER, "app": app})())  # it asked something too
    await take_from(client, OTHER)
    assert not app[srv.DRIVE_LOST][HERE] and app[srv.DRIVE_LOST][OTHER][app[TOOLS].right.name] == 1
    assert (await ended(task))["result"] == "done"


async def test_the_brains_own_task_goes_on(slow_task):
    _, client, task, _ = await slow_task()
    await take_from(client, HERE)  # this computer drives without May drive
    assert (await ended(task))["result"] == "done"


async def test_the_screens_program_ends_and_an_ai_tools_program_goes_on(full, another_screen):
    app, ask, script, seen = full
    app[srv.DRIVE_FROM].add(HERE)
    server = app[BRAIN].chat.tools.server
    mine = "while True:\n    wait(0.05)\n"
    script.extend([("tool", "run_program", {"code": mine}), ("words", "It ended.")])
    question = asyncio.create_task(ask("run it"))

    def programs() -> list[dict]:
        return [e for e in app[TOOLS].right.calls.entries if e["tool"] == "run_program"]

    await until(lambda: len(programs()) == 1)
    others = {"code": "wait(0.5)\ngripper(40)\nresult = 'ok'", "session": "other"}
    other = asyncio.create_task(server.call_tool("run_program", others))
    await until(lambda: len(programs()) == 2)
    app[srv.DRIVE_FROM].discard(HERE)
    await srv.check_drivers(app)
    await asyncio.wait_for(question, 5)
    assert DRIVE_TAKEN in tool_result(seen[-1])  # the assistant tells the person
    ends = [e for e in programs() if e["outcome"] != "next"]
    assert [(e["outcome"], e["result"]["error"]) for e in ends] == [("stopped", DRIVE_TAKEN)]
    out = json.loads((await asyncio.wait_for(other, 10)).content[0].text)
    assert out["result"] == "done" and out["value"] == "ok"


async def test_a_programs_move_ends(full, another_screen):
    app, ask, script, seen = full
    app[srv.DRIVE_FROM].add(HERE)
    app[ARMS].right.speed_scale = 0.3
    code = "move_joints({'shoulder_pan': 25}, relative=True)\ngripper(0)"
    script.extend([("tool", "run_program", {"code": code}), ("words", "It ended.")])
    question = asyncio.create_task(ask("run it"))
    await until(lambda: app[ARMS].right.motion is not None)
    app[srv.DRIVE_FROM].discard(HERE)
    await srv.check_drivers(app)
    await until(lambda: app[ARMS].right.frozen and app[ARMS].right.motion is None)
    await asyncio.wait_for(question, 5)
    assert DRIVE_TAKEN in tool_result(seen[-1])

    def moves() -> list[dict]:
        return [e for e in app[TOOLS].right.calls.entries if e["tool"] != "run_program"]

    # on a busy computer, the program ends before its move writes its line in the log
    await until(moves)
    await asyncio.sleep(0.2)  # and no gripper move comes after it
    assert [(e["tool"], e["outcome"]) for e in moves()] == [("move_joints", "stopped")]
    assert app[ARMS].right.frozen and app[ARMS].right.motion is None


async def test_a_questions_next_move_does_not_start(full, another_screen, monkeypatch):
    """Taken away between two moves, and given back before the next one."""
    app, ask, script, seen = full
    app[srv.DRIVE_FROM].add(HERE)
    tools = app[BRAIN].chat.tools
    run = tools.call

    async def then_off_and_on(name, arguments):
        out = await run(name, arguments)
        app[srv.DRIVE_FROM].discard(HERE)
        await srv.check_drivers(app)
        app[srv.DRIVE_FROM].add(HERE)
        await srv.check_drivers(app)
        return out

    monkeypatch.setattr(tools, "call", then_off_and_on)
    script.extend(
        [("tool", "arm_status", {}), ("tool", "gripper", {"open_pct": 100}), ("words", "It ended.")]
    )
    await ask("open the gripper")
    assert tool_result(seen[-1]) == TAKEN and app[ARMS].right.last_command is None
    last = app[TOOLS].right.calls.entries[-1]  # AI Control says it too
    assert (last["tool"], last["outcome"], last["result"]) == ("gripper", "stopped", DRIVE_TAKEN)
    monkeypatch.setattr(tools, "call", run)
    script.extend([("tool", "gripper", {"open_pct": 100}), ("words", "Open.")])
    await ask("open the gripper")  # a new question may move again
    assert app[TOOLS].right.calls.entries[-1]["outcome"] == "ok"


async def test_the_wave_ends_and_the_screen_says_why(aiohttp_client, monkeypatch):
    app = make_app()
    await aiohttp_client(app)
    said, lost = [], {}
    app[srv.DRIVE_FROM].add(OTHER)

    async def say_text(text, device=None, address=""):
        said.append((text, address))

    monkeypatch.setattr(app[BRAIN].voice, "say_text", say_text)
    with asked_by(Asker(OTHER, lambda: lost)):
        await settings_api._wave(app, app[TOOLS].right)
    await until(lambda: app[ARMS].right.motion is not None)
    lost[app[TOOLS].right.name] = 1
    await until(lambda: not app[WAVES])
    assert app[ARMS].right.frozen and said == [(DRIVE_TAKEN, OTHER)]


async def test_a_spoken_question_has_its_screen(
    aiohttp_client, aiohttp_server, key, tmp_path, monkeypatch, another_screen
):
    app, conv, _ = await voice_app(aiohttp_server, tmp_path)
    asked, ask = [], conv.ask

    def note(*args, **kw):
        asked.append(ASKER.get())
        return ask(*args, **kw)

    monkeypatch.setattr(conv, "ask", note)
    ws = await (await aiohttp_client(app)).ws_connect("/ws/voice")
    await ws.send_json({"type": "listen", "mode": "ask"})
    await heard(ws, "listening", [])
    await ws.send_bytes(SECOND)
    await ws.send_bytes(SECOND)
    await ws.send_json({"type": "end"})
    await heard(ws, "audio_end", [])
    [asker] = asked
    assert asker.address == HERE and not asker.lost()
    await srv.check_drivers(app)  # HERE is not in drive_from
    assert asker.lost()


async def test_the_raspbots_ai_drive_ends(aiohttp_client):
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    app = make_app(robots={"raspbot": [desk]})
    await aiohttp_client(app)
    car = next(r for r in app[ROBOT_TOOLS] if r.name == desk.bot.name)
    await drive_ends(car, desk, "turn", "degrees", 60, 2)
    assert desk.bot.last == ("stop",)


async def test_the_ros2_robots_ai_drive_ends(aiohttp_client):
    app = ros2_brain(Registry({"fake-arm": Device("fake-arm", "fake")}), ["ros2"])
    await aiohttp_client(app)
    desk = the_ros2(app)
    await until(lambda: desk.robot.connected)
    desk.robot.stop_check = "ok"
    [robot] = app[ROBOT_TOOLS]
    await drive_ends(robot, desk, "drive", "seconds", 1, 0.1)
    await until(lambda: the_ros2(app).fake_bridge.commands[-1] == (0.0, 0.0))


async def drive_ends(robot, desk, tool: str, arg: str, long: float, short: float) -> None:
    lost = {}
    PERMISSIONS.screens.add(OTHER)
    with asked_by(Asker(OTHER, lambda: lost)):
        drive = asyncio.create_task(robot.call(tool, direction="left", **{arg: long}))
    await until(lambda: desk.moving == "left")
    lost[robot.name] = 1
    out = await asyncio.wait_for(drive, 2)
    assert out["result"] == "stopped" and out["message"] == DRIVE_TAKEN
    assert desk.driver is None and desk.moving == "" and desk.stops == 0
    assert robot.calls.entries[-1]["outcome"] == "stopped"
    out = await robot.call(tool, direction="left", **{arg: short})  # another request goes on
    assert out["result"] == "done"


async def test_a_real_arm_that_replaces_the_fake_one_takes_no_ai_permission(
    aiohttp_client, another_screen, monkeypatch
):
    """An AI request needs May drive with the fake arm too, so no screen loses it then."""
    monkeypatch.setattr("lab_os.hub.new_arms.EVERY_S", 3600)
    app, _, _ = _app_with_a_new_arm()
    client = await aiohttp_client(app)
    r = await client.post(
        "/api/ai-task/start", json={"task": "Turn", "robot": app[TOOLS].right.name}
    )
    assert r.status == 403 and not app[AI_TASK].running
    app[srv.DRIVE_FROM].add(HERE)
    asker = srv.asker_of(type("Request", (), {"remote": HERE, "app": app})())
    assert await take_new_arms(app)
    assert not asker.lost()
