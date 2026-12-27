# ruff: noqa: F811 (`key` and `full` are fixtures from other test files, used as arguments)
"""Issue #728: an AI task, a program, a pick or a question that began on the fake arm never moves
the real arm that a person plugs in during it. Fake arms (one plays the real one) and a stand-in
for the AI."""

import asyncio
import json
import time

import pytest
from test_ai_task import call, ended, scripted, setup_for
from test_hub_server import _app_with_a_new_arm
from test_ros2_plugin import until
from test_screen_permissions import full, tool_result  # noqa: F401 (full: a fixture)
from test_voice import key  # noqa: F401 (a fixture)

from lab_os import config
from lab_os.activity import ACTIVITY
from lab_os.ai.tools import REPLACED
from lab_os.asker import AI_TOOL
from lab_os.hub.new_arms import take_new_arms
from lab_os.hub.server import AI_TASK, ARMS, BRAIN, ROBOT_TOOLS, TOOLS
from lab_os.new_arm import NEW_ARM, StartArm
from lab_os.robots.fake import FakeArm
from lab_os.teleop.loop import TeleopLoop
from lab_os.tools.robot import Refused


@pytest.fixture(autouse=True)
def only_when_asked(monkeypatch):
    """The tests call take_new_arms themselves, and need no 5 s with a still arm."""
    monkeypatch.setattr("lab_os.hub.new_arms.EVERY_S", 3600)
    monkeypatch.setattr("lab_os.hub.new_arms.QUIET_S", 0)


def task_on(app, server):
    task = app[AI_TASK]
    task.settings = lambda: config.AI_TASKS_DEFAULTS | {"on": True}
    task.setups = lambda: {"arm": setup_for(server)}
    return task


async def test_a_task_ends_and_the_real_arm_stays_still(aiohttp_server, aiohttp_client, capsys):
    app, new, _ = _app_with_a_new_arm()
    server = await aiohttp_server(scripted([call("gripper", open_pct=100)], [], delay=3.0))
    task = task_on(app, server)
    await aiohttp_client(app)
    fake, before = app[TOOLS].right.name, dict(new.joints)
    task.start("Open the gripper", "arm", fake)
    await asyncio.sleep(0.2)  # the AI thinks
    assert await take_new_arms(app)
    t0 = time.monotonic()
    out = await ended(task, within_s=1.0)
    assert time.monotonic() - t0 < 1.0  # at once, not after the AI's answer
    assert out["result"] == "stopped" and out["message"] == NEW_ARM  # the Task panel
    assert out["robot"] == fake
    assert new.joints == before
    assert app[ARMS].right.stops == 0  # no STOP: the other requests go on
    assert app[TOOLS].right.calls.entries[-1]["result"]["message"] == NEW_ARM  # AI Control
    line = f"so101-white was plugged in, so the AI task on {fake} ended"
    assert line in capsys.readouterr().out
    assert line in [e["text"] for e in app[ACTIVITY].recent()]  # the Command Center


async def test_a_task_on_another_robot_goes_on(aiohttp_server, aiohttp_client):
    app, _, _ = _app_with_a_new_arm()
    steps = [call("finish", result="done", summary="Looked.")]
    task = task_on(app, await aiohttp_server(scripted(steps, [], delay=0.5)))
    await aiohttp_client(app)
    task.start("Look", "arm", app[ROBOT_TOOLS][0].name)
    await asyncio.sleep(0.1)
    assert await take_new_arms(app)
    assert (await ended(task))["result"] == "done"


async def test_a_program_on_the_fake_arm_ends(aiohttp_client):
    app, new, _ = _app_with_a_new_arm()
    await aiohttp_client(app)
    server, before = app[BRAIN].chat.tools.server, dict(new.joints)
    code = "arm_status()\nwhile True:\n    wait(0.05)\n"
    program = asyncio.create_task(server.call_tool("run_program", {"code": code}))
    await until(lambda: any(e["tool"] == "arm_status" for e in app[TOOLS].right.calls.entries))
    assert await take_new_arms(app)
    out = json.loads((await asyncio.wait_for(program, 5)).content[0].text)
    assert out["result"] == "stopped" and out["error"] == NEW_ARM
    assert new.joints == before
    assert "the AI's program" in str(app[ACTIVITY].recent())


async def test_a_program_that_did_not_use_the_arm_ends_at_its_first_use(aiohttp_client):
    app, new, _ = _app_with_a_new_arm()
    await aiohttp_client(app)
    server, before = app[BRAIN].chat.tools.server, dict(new.joints)

    def run(code: str, session: str) -> asyncio.Task:
        args = {"code": code, "session": session}
        return asyncio.create_task(server.call_tool("run_program", args))

    first = run("wait(0.6)\ngripper(100)", "one")
    second = run("wait(0.6)\nresult = 'ok'", "two")
    await asyncio.sleep(0.2)
    assert await take_new_arms(app)
    out = json.loads((await asyncio.wait_for(first, 5)).content[0].text)
    assert out["result"] == "stopped" and out["error"] == NEW_ARM and new.joints == before
    out = json.loads((await asyncio.wait_for(second, 5)).content[0].text)
    assert out["result"] == "done" and out["value"] == "ok"


async def test_a_pick_ends_between_two_moves(aiohttp_client, monkeypatch):
    app, new, _ = _app_with_a_new_arm()
    await aiohttp_client(app)
    tools, before = app[TOOLS].right, dict(new.joints)
    gripper = tools.gripper

    async def then_a_real_arm(open_pct, arm=None):  # pick_at's first step
        out = await gripper(open_pct, arm)
        assert await take_new_arms(app)
        return out

    monkeypatch.setattr(tools, "gripper", then_a_real_arm)
    out = await tools.call("pick_at", x_cm=25, y_cm=0)
    assert out["result"] == "stopped" and NEW_ARM in out["message"]
    assert new.joints == before
    assert "the AI's move" in str(app[ACTIVITY].recent())
    monkeypatch.setattr(tools, "gripper", gripper)
    await tools.call("gripper", open_pct=100)  # a new request drives the real arm
    assert new.joints != before


async def test_an_ai_tools_next_move_is_refused_once(aiohttp_client):
    app, new, _ = _app_with_a_new_arm()
    await aiohttp_client(app)
    tools, before = app[TOOLS].right, dict(new.joints)
    assert (
        app[BRAIN].chat.tools.server.mcp_sessions is tools.mcp_sessions
    )  # the MCP server fills it
    tools.mcp_sessions.update({"claude", "codex"})
    assert await take_new_arms(app)
    for session in ("claude", "codex"):
        token = AI_TOOL.set(session)
        try:
            await tools.call("arm_status")  # reading is no move
            move = {"tool": "gripper", "open_pct": 100}
            preview = await tools.call("preview_move", moves=[move])
            assert not preview["can_move_now"] and NEW_ARM in preview["now"]
            joints = dict(new.joints)
            with pytest.raises(Refused, match="A real arm was plugged in"):
                await tools.call("gripper", open_pct=100)
            assert new.joints == joints
            assert tools.calls.entries[-1]["outcome"] == "refused"
            await tools.call("gripper", open_pct=100)  # it knows now
        finally:
            AI_TOOL.reset(token)
    assert new.joints != before


async def test_an_ai_tool_that_came_later_is_not_refused(aiohttp_client):
    app, _, _ = _app_with_a_new_arm()
    await aiohttp_client(app)
    assert await take_new_arms(app)
    token = AI_TOOL.set("later")
    try:
        assert (await app[TOOLS].right.call("gripper", open_pct=100))["result"] != "stopped"
    finally:
        AI_TOOL.reset(token)


async def test_a_questions_next_move_does_not_start(full, monkeypatch):
    app, ask, script, seen = full
    new = FakeArm(name="so101-white")
    new.connect()
    app[ARMS].stand_in = app[ARMS].right.arm.name
    before = dict(new.joints)
    tools, run = app[BRAIN].chat.tools, app[BRAIN].chat.tools.call

    async def then_a_real_arm(name, arguments):
        out = await run(name, arguments)
        if app[ARMS].stand_in:
            app[ARMS].replace_stand_in(TeleopLoop(arm=new, inputs=app[ARMS].inputs))
            app[TOOLS].right.use_arm()
        return out

    monkeypatch.setattr(tools, "call", then_a_real_arm)
    script.extend(
        [("tool", "arm_status", {}), ("tool", "gripper", {"open_pct": 100}), ("words", "It ended.")]
    )
    await ask("open the gripper")
    assert tool_result(seen[-1]) == REPLACED and new.joints == before


def test_a_robot_with_no_arm_is_never_replaced():
    assert not StartArm(object()).replaced
