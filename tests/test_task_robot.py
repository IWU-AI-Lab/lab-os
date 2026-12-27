"""Issue #752: a program in an AI task moves only the task's robot, and outside a task it never
guesses between two robots. Two fake arms with the same skills, and the fake Raspbot."""

import json

import fake_claude
import pytest
from test_ai_task import call, ended, scripted, setup_for, started  # noqa: F401 (a fixture)
from test_claude_code_task import CODE
from test_hub_server import VENUE
from test_two_arms import two_arms

from lab_os import config, plugins
from lab_os.ai import claude_code
from lab_os.asker import for_task_robot
from lab_os.hub.server import AI_TASK, BRAIN, TOOLS, TOOLS_LEFT, create_brain_app
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.tools.robot import RobotTools

MOVE = "move_joints({'shoulder_pan': 3}, relative=True)"
MOVE_RIGHT = "move_joints({'shoulder_pan': 3}, relative=True, arm='fake-arm')"
DONE = call("finish", result="done", summary="Ok.")


@pytest.fixture
def lab(started):  # noqa: F811
    """The brain with two fake arms, "fake-arm" (the first) and "fake-left"."""

    async def go(**kw):
        right, _ = two_arms()
        # without the fake ROS 2 robot: it turns too, so the Raspbot would not be the only car
        on = [p for p in plugins.active() if p.name != "ros2"]
        app = create_brain_app(right, VENUE, internet=None, plugins=on, **kw)
        await started(app)
        return app

    return go


async def run(app, code: str) -> dict:
    r = await app[BRAIN].chat.tools.server.call_tool("run_program", {"code": code})
    return json.loads(r.content[0].text)


async def do_task(app, setup, robot: str) -> dict:
    task = app[AI_TASK]
    task.settings = lambda: config.AI_TASKS_DEFAULTS | {"on": True}
    task.setups, task.order = lambda: {setup.name: setup}, lambda: [setup.name]
    task.start("Turn a little", setup.name, robot)
    return await ended(task, 10)


def moved(app) -> list[tuple[str, str]]:
    """The arm and the outcome of each move that the brain logged."""
    return [
        (e["args"].get("arm"), e["outcome"])
        for e in app[TOOLS].right.calls.entries
        if e["tool"] == "move_joints"
    ]


def pans(app) -> list[float]:
    return [app[t].arm.read_joints()["shoulder_pan"] for t in (TOOLS, TOOLS_LEFT)]


def program_errors(app) -> list[str]:
    return [
        e["result"]["error"]
        for e in app[TOOLS].right.calls.entries
        if e["tool"] == "run_program" and e["outcome"] == "error"
    ]


# ---------- in an AI task ----------


async def test_no_name_in_a_task_is_the_tasks_robot(lab, aiohttp_server):
    app = await lab()
    server = await aiohttp_server(scripted([call("run_program", code=MOVE), DONE], []))
    first, second = pans(app)
    assert (await do_task(app, setup_for(server), "fake-left"))["result"] == "done"
    assert program_errors(app) == []
    now = pans(app)
    assert now[0] == pytest.approx(first, abs=0.01)
    assert now[1] == pytest.approx(second + 3, abs=1)


async def test_another_name_in_a_task_is_refused_and_nothing_moves(lab, aiohttp_server):
    app = await lab()
    steps = [
        call("run_program", code=MOVE_RIGHT),
        call("move_joints", joints={"shoulder_pan": 3}, relative=True, arm="fake-arm"),
        DONE,
    ]
    seen = []
    server = await aiohttp_server(scripted(steps, seen))
    before = pans(app)
    await do_task(app, setup_for(server), "fake-left")
    [why] = program_errors(app)
    assert "this task is for fake-left" in why
    assert moved(app) == [("fake-arm", "refused")]  # the move tool; the program's call never ran
    assert pans(app) == pytest.approx(before, abs=0.01)
    answers = [m["content"] for m in seen[-1]["messages"] if m["role"] == "tool"]
    assert all("this task is for fake-left" in a for a in answers)


async def test_claude_codes_task_has_the_same_rule(lab, monkeypatch, tmp_path):
    app = await lab()
    steps = [
        call("run_program", code=MOVE_RIGHT),
        call("move_joints", joints={"shoulder_pan": 3}, relative=True, arm="fake-arm"),
        DONE,
    ]
    exe = fake_claude.install(tmp_path / "claude", steps, True, ())
    monkeypatch.setattr(claude_code, "find", lambda: str(exe))
    before = pans(app)
    await do_task(app, CODE, "fake-left")
    assert "this task is for fake-left" in program_errors(app)[0]
    assert moved(app) == [("fake-arm", "refused")]
    assert pans(app) == pytest.approx(before, abs=0.01)


async def test_a_task_still_reads_another_robot(lab):
    app = await lab()
    with for_task_robot("fake-left"):
        out = await run(app, "result = [arm_status()['arm'], arm_status(arm='fake-arm')['arm']]")
    assert out["value"] == ["fake-left", "fake-arm"], out


async def test_a_cars_task_moves_no_arm(lab):
    app = await lab(robots={"raspbot": [RaspbotDesk(FakeRaspbot(distance_mm=1000))]})
    before = pans(app)
    with for_task_robot("fake-raspbot"):
        out = await run(app, MOVE)
        assert out["result"] == "error" and "this task is for fake-raspbot" in out["error"]
        out = await run(app, MOVE_RIGHT)
        assert out["result"] == "error" and "this task is for fake-raspbot" in out["error"]
        out = await run(app, "result = arm_status()['arm']")  # a read, as before
        assert out["value"] == "fake-arm"
        out = await run(app, "result = turn('right', 2)['result']")
        assert out["value"] == "done", out
    assert moved(app) == [] and pans(app) == pytest.approx(before, abs=0.01)


# ---------- outside a task ----------


@pytest.mark.parametrize("code", [MOVE, "arm_status()", "find_cube()"])
async def test_no_name_outside_a_task_is_refused_with_both_names(lab, code):
    app = await lab()
    before = pans(app)
    out = await run(app, code)
    assert out["result"] == "error" and out["calls"] == []
    assert 'arm="fake-arm"' in out["error"] and 'arm="fake-left"' in out["error"]
    assert pans(app) == pytest.approx(before, abs=0.01)


async def test_a_name_outside_a_task_moves_that_robot(lab):
    app = await lab()
    first, second = pans(app)
    out = await run(app, MOVE.replace("relative=True", "relative=True, arm='fake-left'"))
    assert out["result"] == "done", out
    assert pans(app) == [pytest.approx(first, abs=0.01), pytest.approx(second + 3, abs=1)]


async def test_only_one_robot_with_the_skill_needs_no_name(lab, monkeypatch):
    app = await lab(robots={"raspbot": [RaspbotDesk(FakeRaspbot(distance_mm=1000))]})
    out = await run(app, "result = turn('right', 2)['result']")  # two arms, one car
    assert out["result"] == "done" and out["value"] == "done", out
    connected = property(lambda robot: robot.name == "fake-left")  # only the second arm
    monkeypatch.setattr(RobotTools, "connected", connected)
    out = await run(app, "result = arm_status()['arm']")
    assert out["value"] == "fake-left", out
