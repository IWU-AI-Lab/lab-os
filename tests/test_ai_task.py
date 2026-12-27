"""The brain runs the AI's loop for one task (issue #567), on the fake arm and the fake Raspbot. A
scripted OpenAI-style service stands in for the model: no internet, no keys."""

import asyncio
import json
import time

import pytest
from aiohttp import web
from robots_of import the_car
from test_hub_server import make_app

from lab_os import config
from lab_os.ai.client import ToolCall
from lab_os.ai.models import Setup, load_setups
from lab_os.ai.task_loop import SESSION, TaskRefused, _arguments, _finish
from lab_os.hub.server import AI_TASK, ARMS, PROGRAMS, TOOLS
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.teleop.server import STOP_DESK


def call(name: str, **args) -> dict:
    return {"tool": name, "args": args}


def scripted(steps: list, seen: list, delay: float = 0.0, tokens=(1000, 100)):
    """Each request answers with the next step: a tool call ({"tool", "args"}) or plain text.
    The last step repeats. `delay`: seconds before the answer (a slow model)."""

    async def completions(request):
        body = await request.json()
        seen.append(body)
        step = steps[min(len(seen) - 1, len(steps) - 1)]
        await asyncio.sleep(delay)
        if isinstance(step, dict):
            tc = {"index": 0, "id": f"c{len(seen)}", "type": "function"}
            tc["function"] = {"name": step["tool"], "arguments": json.dumps(step["args"])}
            chunks = [
                {"choices": [{"index": 0, "delta": {"content": "Looking first."}}]},
                {"choices": [{"index": 0, "delta": {"tool_calls": [tc]}}]},
                {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]},
            ]
        else:
            chunks = [{"choices": [{"index": 0, "delta": {"content": step}}]}]
        usage = {"prompt_tokens": tokens[0], "completion_tokens": tokens[1]}
        chunks.append({"choices": [], "usage": usage})
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        for c in chunks:
            await resp.write(f"data: {json.dumps(c)}\n\n".encode())
        await resp.write(b"data: [DONE]\n\n")
        return resp

    app = web.Application()
    app.router.add_post("/v1/chat/completions", completions)
    return app


def setup_for(server, price_in=0.10) -> Setup:
    return Setup(
        name="arm",
        base_url=str(server.make_url("/v1")),
        model="test-model",
        key_env=None,
        where="Test AI",
        price_in=price_in,
        price_out=0.50,
    )


@pytest.fixture
def started(aiohttp_client):
    """Start the brain app (its teleop loop runs, so moves finish); close it after the test."""

    async def go(app):
        return await aiohttp_client(app)

    return go


def task_app(setup, raspbot=None, **settings):
    app = make_app(robots={"raspbot": [raspbot]}) if raspbot else make_app()
    task = app[AI_TASK]
    task.settings = lambda: config.AI_TASKS_DEFAULTS | {"on": True} | settings
    task.setups = lambda: {setup.name: setup}
    return app, task


async def ended(task, within_s: float = 5.0) -> dict:
    t0 = time.monotonic()
    while task.running:
        assert time.monotonic() - t0 < within_s, "the task didn't end"
        await asyncio.sleep(0.02)
    return task.status()["task"]


async def test_a_task_looks_moves_and_finishes_on_the_fake_arm(aiohttp_server, started):
    seen = []
    steps = [
        call("arm_status"),
        call("move_joints", joints={"shoulder_pan": 3}, relative=True),
        call("finish", result="done", summary="Turned a little."),
    ]
    server = await aiohttp_server(scripted(steps, seen))
    app, task = task_app(setup_for(server))
    await started(app)
    arm = app[TOOLS].right.name
    task.start("Turn the arm a little to the left", "arm", arm)
    out = await ended(task)
    assert out["result"] == "done" and out["message"] == "Turned a little."
    assert out["rounds"] == 3 and out["cost_usd"] > 0
    # the model got only the robot's tools, the program and finish: no project, hub or stop tool
    offered = {t["function"]["name"] for t in seen[0]["tools"]}
    assert {"arm_status", "move_joints", "run_program", "finish"} <= offered
    assert not offered & {"stop", "read_doc", "restart_lab_os", "raspbot_drive", "lab_status"}
    assert arm in seen[0]["messages"][0]["content"]  # the robot and its skills are named
    # the steps are in the AI tool log, as AI Control shows them; the arm's name was put in
    entries = app[TOOLS].right.calls.entries
    tools = [e["tool"] for e in entries]
    assert tools[0] == "ai_task" and entries[0]["outcome"] == "next"
    assert "ai_says" in tools and tools[-1] == "ai_task" and entries[-1]["outcome"] == "ok"
    move = next(e for e in entries if e["tool"] == "move_joints")
    assert move["args"]["arm"] == arm and move["outcome"] in ("ok", "clipped")
    # each request is in the AI spend, as a task
    spend = task.spend.entries()
    assert len(spend) == 3 and {e["kind"] for e in spend} == {"task"}
    assert task.spend.month()["by_setup"]["arm"] == pytest.approx(out["cost_usd"], abs=1e-6)


async def test_a_task_is_off_by_default_and_checks_what_it_is_given(aiohttp_server, started):
    server = await aiohttp_server(scripted(["Hi"], []))
    app = make_app()
    task = app[AI_TASK]
    assert config.ai_tasks()["on"] is False  # the repo's place.yaml
    with pytest.raises(TaskRefused, match="off"):
        task.start("Wave", "arm", app[TOOLS].right.name)
    app, task = task_app(setup_for(server))
    await started(app)
    with pytest.raises(TaskRefused, match="no robot called"):
        task.start("Wave", "arm", "no-such-robot")
    with pytest.raises(TaskRefused, match="Write the task"):
        task.start("  ", "arm", app[TOOLS].right.name)
    with pytest.raises(TaskRefused, match="no AI setup"):
        task.start("Wave", "no-such-setup", app[TOOLS].right.name)
    task.spend.budget_usd = 0
    with pytest.raises(TaskRefused, match="budget"):
        task.start("Wave", "arm", app[TOOLS].right.name)


async def test_stop_on_any_page_ends_the_task_at_once(aiohttp_server, started):
    seen = []
    server = await aiohttp_server(scripted([call("arm_status")], seen, delay=3.0))
    app, task = task_app(setup_for(server))
    await started(app)
    task.start("Look at the table", "arm", app[TOOLS].right.name)
    with pytest.raises(TaskRefused, match="running"):
        task.start("Another one", "arm", app[TOOLS].right.name)
    await asyncio.sleep(0.2)
    t0 = time.monotonic()
    app[ARMS].right.stop()  # STOP on any arm page
    out = await ended(task, within_s=1.0)
    assert time.monotonic() - t0 < 1.0
    assert out["result"] == "stopped" and out["message"]
    assert app[TOOLS].right.calls.entries[-1]["outcome"] == "stopped"
    assert task.spend.entries()  # the cut-off request still counts


async def test_stop_on_the_raspbot_page_does_not_end_an_arm_task(aiohttp_server, started):
    """Issue #750: a robot's STOP ends only the AI work that uses this robot."""
    server = await aiohttp_server(scripted([call("arm_status")], [], delay=3.0))
    app, task = task_app(setup_for(server))
    await started(app)
    task.start("Look", "arm", app[TOOLS].right.name)
    await asyncio.sleep(0.2)
    app[STOP_DESK].stop([the_car(app).desk.name], "pi7")
    await asyncio.sleep(0.3)
    assert task.running
    app[STOP_DESK].stop([app[TOOLS].right.name], "pi7")
    assert (await ended(task, within_s=1.0))["result"] == "stopped"


async def test_the_cost_limit_ends_a_task(aiohttp_server, started):
    server = await aiohttp_server(scripted([call("arm_status")], [], tokens=(100_000, 100)))
    # 100,000 tokens at $10 per 1M = $1 a request: over the $0.50 limit after the first
    app, task = task_app(setup_for(server, price_in=10.0), cost_limit_usd=0.5)
    await started(app)
    task.start("Look", "arm", app[TOOLS].right.name)
    out = await ended(task)
    assert out["result"] == "cost limit" and out["rounds"] == 1 and "$0.50" in out["message"]


async def test_the_time_limit_ends_a_task(aiohttp_server, started):
    server = await aiohttp_server(scripted([call("arm_status")], [], delay=3.0))
    app, task = task_app(setup_for(server), time_limit_min=0.005)  # 0.3 s
    await started(app)
    task.start("Look", "arm", app[TOOLS].right.name)
    out = await ended(task, within_s=2.0)
    assert out["result"] == "time limit"


async def test_a_task_on_the_fake_raspbot_says_what_it_cannot_do(aiohttp_server, started):
    seen = []
    steps = [
        call("raspbot_turn", direction="right", degrees=2),
        call("finish", result="cannot", summary="It has no gripper.", missing_skill="pick_at"),
    ]
    server = await aiohttp_server(scripted(steps, seen))
    bot = FakeRaspbot(distance_mm=1000)
    app, task = task_app(setup_for(server), raspbot=RaspbotDesk(bot))
    await started(app)
    task.start("Pick up the cube", "arm", bot.name)
    out = await ended(task)
    assert out["result"] == "cannot" and "pick_at" in out["message"]
    offered = {t["function"]["name"] for t in seen[0]["tools"]}
    assert {"raspbot_status", "raspbot_drive", "raspbot_turn", "run_program", "finish"} <= offered
    assert not offered & {"move_to", "pick_at", "arm_status", "raspbot_stop"}
    assert 'robot="' in seen[0]["messages"][0]["content"]  # a car's programs name it by robot=
    tools = [e["tool"] for e in app[TOOLS].right.calls.entries]
    assert "raspbot_turn" in tools and tools[-1] == "ai_task"
    assert app[TOOLS].right.calls.entries[-1]["outcome"] == "refused"


async def test_the_model_must_use_tools(aiohttp_server, started):
    server = await aiohttp_server(scripted(["I think it is done."], []))
    app, task = task_app(setup_for(server))
    await started(app)
    task.start("Look", "arm", app[TOOLS].right.name)
    out = await ended(task)
    assert out["result"] == "failed" and out["rounds"] == 3


def test_a_program_runs_in_the_tasks_session_within_the_time_left():
    class Robot:
        name, robot_arg = "so101-white", "arm"

    params = {"run_program": {"code": {}}, "move_to": {"arm": {}}}
    c = ToolCall("c1", "run_program", json.dumps({"code": "x = 1", "time_limit_s": 300}))
    args = json.loads(_arguments(c, Robot(), params, remaining_s=42))
    assert args["session"] == SESSION and args["time_limit_s"] == 42
    assert not args["end_session"] and "arm" not in args  # run_program has no arm argument
    c = ToolCall("c2", "move_to", json.dumps({"x_cm": 20, "arm": "so101-green"}))
    assert json.loads(_arguments(c, Robot(), params, 42))["arm"] == "so101-white"
    assert _finish('{"result": "maybe"}')[0] == "failed"


async def test_the_task_session_ends_with_the_task(aiohttp_server, started):
    steps = [call("run_program", code="x = 1"), call("finish", result="done", summary="Ok.")]
    server = await aiohttp_server(scripted(steps, []))
    app, task = task_app(setup_for(server))
    await started(app)
    task.start("Remember one", "arm", app[TOOLS].right.name)
    assert (await ended(task))["result"] == "done"
    assert SESSION not in [s["session"] for s in app[PROGRAMS].summary()]
    assert "run_program" in [e["tool"] for e in app[TOOLS].right.calls.entries]


async def test_ai_control_shows_and_starts_a_task(aiohttp_server, started):
    service = await aiohttp_server(scripted([call("finish", result="done", summary="Ok.")], []))
    setup = setup_for(service)
    app, task = task_app(setup)
    client = await started(app)
    d = await (await client.get("/api/ai-task")).json()
    assert d["on"] and d["may_start"] and not d["running"]
    assert [s["name"] for s in d["setups"]] == ["arm"]
    assert app[TOOLS].right.name in [r["name"] for r in d["robots"]]
    r = await client.post("/api/ai-task/start", json={"task": "", "robot": app[TOOLS].right.name})
    assert r.status == 409 and "Write the task" in (await r.json())["message"]
    r = await client.post(
        "/api/ai-task/start", json={"task": "Wave", "model": "arm", "robot": app[TOOLS].right.name}
    )
    assert r.status == 200 and (await r.json())["running"]
    assert (await ended(task))["result"] == "done"
    d = await (await client.get("/api/ai-task")).json()
    assert d["task"]["result"] == "done" and d["task"]["text"] == "Wave"


def test_models_yaml_has_the_task_setups():
    setups = load_setups()
    assert setups["arm"].fallback == "backup"
    claude = setups["claude"]
    assert claude.base_url == "https://api.anthropic.com/v1"
    assert claude.key_env == "ANTHROPIC_API_KEY" and claude.price_out > 0
