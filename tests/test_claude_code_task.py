"""Issue #711: Claude Code does AI tasks, and the next AI takes over when a service does not work.
On the fake arm and the fake Raspbot. A stand-in program (tests/fake_claude.py) and scripted chat
services: no internet, no keys, no plan."""

import asyncio
import json
import os
import time
from dataclasses import replace
from types import SimpleNamespace

import aiohttp
import fake_claude
import pytest
from aiohttp import web
from test_ai_task import call, ended, scripted, setup_for, started, task_app  # noqa: F401

from lab_os import config, settings
from lab_os.ai import claude_code
from lab_os.ai.client import Usage
from lab_os.ai.models import NoSetup, load_setups, load_task_order, pick, task_queue
from lab_os.ai.spend import SpendLog
from lab_os.ai.task_loop import TaskRefused
from lab_os.asker import DRIVE_TAKEN, Asker, AskingScreen, asked_by
from lab_os.hub.server import ARMS, BRAIN, TOOLS
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.stops import AI, MARKS
from lab_os.teleop.server import DRIVE_FROM

TURN = call("move_joints", joints={"shoulder_pan": 3}, relative=True)
DONE = call("finish", result="done", summary="Turned a little.")
CODE = replace(load_setups()["claude-code"], name="code")


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


async def until(done, within_s: float = 8.0) -> None:
    t0 = time.monotonic()
    while not done():
        assert time.monotonic() - t0 < within_s
        await asyncio.sleep(0.02)


@pytest.fixture
def brain(aiohttp_server, started, monkeypatch, tmp_path):  # noqa: F811
    """The brain with the stand-in program as Claude Code. `chats`: other setups by name, each with
    its script (a list of steps, or an HTTP status that it always answers)."""

    async def go(steps, chats=None, raspbot=None, login=True, tools=(), **limits):
        b = SimpleNamespace(folder=tmp_path / "claude", seen={}, setups={"code": CODE})
        exe = fake_claude.install(b.folder, steps, login, tools)
        monkeypatch.setattr(claude_code, "find", lambda: str(exe))
        for name, script in (chats or {}).items():
            b.seen[name] = []
            app = (
                scripted(script, b.seen[name])
                if isinstance(script, list)
                else broken(script, b, name)
            )
            server = await aiohttp_server(app)
            b.setups[name] = replace(setup_for(server), name=name, where=name.title())
        b.app, b.task = task_app(CODE, raspbot, **limits)
        b.task.setups, b.task.order = lambda: b.setups, lambda: [*(chats or {}), "code"]
        b.client = await started(b.app)
        b.arm, b.calls = b.app[TOOLS].right.name, b.app[TOOLS].right.calls
        b.runs = lambda: fake_claude.runs(b.folder)
        b.did = lambda tool: [e for e in b.calls.entries if e["tool"] == tool]
        return b

    return go


def broken(status: int, b, name: str) -> web.Application:
    async def completions(request):
        b.seen[name].append(await request.json())
        return web.Response(status=status)

    app = web.Application()
    app.router.add_post("/v1/chat/completions", completions)
    return app


# ---------- a task ----------


async def test_claude_code_does_a_task_with_only_the_robots_tools(brain, monkeypatch):
    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY"):
        monkeypatch.setenv(key, "secret")
    b = await brain([{"say": "I turn it."}, call("arm_status"), TURN, DONE])
    b.task.start("Turn the arm a little", "code", b.arm)
    out = await ended(b.task, 10)
    assert out["result"] == "done" and out["message"] == "Turned a little."
    run = b.runs()[0]
    # only the task's tools: no other, no settings, no CLAUDE.md folder, no key
    assert {"arm_status", "move_joints", "run_program", "check_step", "finish"} <= set(run["tools"])
    assert not set(run["tools"]) & {"stop", "read_doc", "restart_lab_os", "raspbot_drive"}
    argv = run["argv"]
    assert argv[argv.index("--tools") + 1] == "" and argv[argv.index("--setting-sources") + 1] == ""
    assert "--strict-mcp-config" in argv and argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert argv[argv.index("--model") + 1] == CODE.model
    assert run["cwd"] == [] and "secret" not in json.dumps(run["env"])
    assert run["server"]["headers"]["Authorization"].split()[1] not in " ".join(argv)
    # the goal and the same instructions as for other models
    assert "Turn the arm a little" in json.dumps(run["first"])
    assert b.arm in run["system"] and "check_step" in run["system"]
    # its steps show as the steps of every model, with the arm's name put in
    assert b.did("ai_says")[0]["result"] == "I turn it."
    move = b.did("move_joints")[0]
    assert move["args"]["arm"] == b.arm and move["outcome"] in ("ok", "clipped")
    assert b.did("ai_task")[-1]["outcome"] == "ok"
    # nothing stays, and nobody can use the key any more
    assert not alive(run["pid"])
    with pytest.raises(aiohttp.ClientConnectionError):
        async with aiohttp.ClientSession() as s:
            await s.post(run["server"]["url"], json={}, headers=run["server"]["headers"])


async def test_the_api_equivalent_is_apart_from_the_money(brain):
    b = await brain([call("arm_status"), DONE])
    b.task.start("Look", "code", b.arm)
    out = await ended(b.task, 10)
    # 100 new, 2000 cached and 1000 written tokens, and 50 out, at Opus 5.5's prices, two times
    one = (100 * 4 + 2000 * 0.2 + 1000 * 8 + 50 * 20) / 1e6
    assert out["cost_usd"] == 0 and out["api_equivalent_usd"] == pytest.approx(2 * one, abs=1e-5)
    month = b.task.spend.month()
    assert month["spent_usd"] == 0 and month["by_setup"] == {}
    assert month["api_equivalent_usd"] == pytest.approx(2 * one, abs=1e-5)
    d = await (await b.client.get("/api/spend")).json()
    assert d["api_equivalent_limit_usd"] == 50 and d["api_equivalent_usd"] > 0


async def test_another_key_and_an_unknown_tool_are_refused(brain):
    b = await brain([{"tool": "read_doc", "args": {"name": "AGENTS"}}, "hang"])
    b.task.start("Look", "code", b.arm)
    await until(lambda: b.runs() and b.runs()[0]["answers"])
    run = b.runs()[0]
    assert run["answers"][0]["isError"] and not b.did("read_doc")
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    async with aiohttp.ClientSession() as s:
        for headers in ({}, {"Authorization": "Bearer another"}):
            assert (await s.post(run["server"]["url"], json=body, headers=headers)).status == 403
    b.app[ARMS].right.stop()
    await ended(b.task)


async def test_a_program_with_other_tools_is_not_used(brain):
    b = await brain([TURN, DONE], tools=("Bash",))
    b.task.start("Turn", "code", b.arm)
    out = await ended(b.task, 10)
    assert out["result"] == "AI error" and "other tools" in out["message"]
    assert not b.did("move_joints") and len(b.runs()) == 1


async def test_a_car_gets_the_time_and_its_path_after_each_step(brain):
    bot = FakeRaspbot(distance_mm=1000)
    b = await brain([call("raspbot_status"), DONE], raspbot=RaspbotDesk(bot))
    b.task.start("Look", "code", bot.name)
    assert (await ended(b.task, 10))["result"] == "done"
    assert "since the start" in b.runs()[0]["answers"][0]["content"][0]["text"]


async def test_a_program_that_stops_calling_tools(brain):
    b = await brain(["end", "end", "end", "hang"])
    b.task.start("Look", "code", b.arm)
    out = await ended(b.task, 10)
    assert out["result"] == "failed" and out["rounds"] == 3


# ---------- the safety ----------


async def test_stop_ends_the_program_between_two_calls(brain):
    b = await brain([call("arm_status"), "hang"])
    b.task.start("Look", "code", b.arm)
    await until(lambda: b.runs() and b.runs()[0]["answers"])
    b.app[ARMS].right.stop()
    out = await ended(b.task, 1.0)
    assert out["result"] == "stopped" and not alive(b.runs()[0]["pid"])


async def test_a_call_right_after_stop_moves_nothing(brain):
    b = await brain([call("arm_status"), "hang"])
    b.task.start("Look", "code", b.arm)
    await until(lambda: b.runs() and b.runs()[0]["answers"])
    server = b.runs()[0]["server"]
    params = {"name": TURN["tool"], "arguments": TURN["args"]}
    body = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": params}
    async with aiohttp.ClientSession(headers=server["headers"]) as s:
        b.app[ARMS].right.stop()
        try:
            answer = await (await s.post(server["url"], json=body)).text()
        except aiohttp.ClientError:
            answer = "403"  # the door was closed already
    assert "not run" in answer or "ended" in answer or answer == "403"
    assert (await ended(b.task))["result"] == "stopped" and not b.did("move_joints")


async def test_stop_during_a_program_of_the_robot(brain):
    code = "for i in range(50):\n    move_joints({'shoulder_pan': 10 * (-1) ** i})"
    b = await brain([call("run_program", code=code), "hang"])
    b.task.start("Swing", "code", b.arm)
    await until(lambda: b.did("move_joints"))
    b.app[ARMS].right.stop()
    assert (await ended(b.task, 2.0))["result"] == "stopped"
    moves = len(b.did("move_joints"))
    await asyncio.sleep(0.5)
    assert len(b.did("move_joints")) == moves and not alive(b.runs()[0]["pid"])


async def test_a_task_starts_only_after_resume(brain):
    """Issue #750: Stop AI is also for the tasks that the brain runs."""
    b = await brain([TURN, DONE])
    MARKS.press(AI, "desk")
    with pytest.raises(TaskRefused, match="Press Resume AI first"):
        b.task.start("Turn", "code", b.arm)
    MARKS.resume(AI)
    b.task.start("Turn", "code", b.arm)
    assert (await ended(b.task, 10))["result"] == "done"
    assert b.did("move_joints")[0]["outcome"] in ("ok", "clipped")


async def test_may_drive_taken_away_ends_the_program(brain):
    b = await brain([call("arm_status"), "hang"])
    taken = {}
    b.app[DRIVE_FROM].add("192.168.8.50")
    with asked_by(Asker("192.168.8.50", lambda: taken)):
        b.task.start("Look", "code", b.arm)
    await until(lambda: b.runs() and b.runs()[0]["answers"])
    taken[b.arm] = 1
    out = await ended(b.task, 1.0)
    assert out["result"] == "stopped" and out["message"] == DRIVE_TAKEN
    assert not alive(b.runs()[0]["pid"])


async def test_the_time_limit_the_cost_limit_and_the_end_of_the_brain(brain):
    b = await brain(["hang"], time_limit_min=0.03)
    b.task.start("Look", "code", b.arm)
    assert (await ended(b.task, 5))["result"] == "time limit"
    b.task.settings = lambda: config.AI_TASKS_DEFAULTS | {"on": True, "cost_limit_usd": 0.005}
    fake_claude.install(b.folder, [call("arm_status"), TURN, "hang"])
    b.task.start("Look", "code", b.arm)
    out = await ended(b.task, 10)
    assert out["result"] == "cost limit" and not b.did("move_joints")
    b.task.settings = lambda: config.AI_TASKS_DEFAULTS | {"on": True}
    fake_claude.install(b.folder, ["hang"])
    b.task.start("Look", "code", b.arm)
    await until(lambda: len(b.runs()) == 3)
    await b.task.close()  # Ctrl+C
    assert not any(alive(r["pid"]) for r in b.runs())


# ---------- who takes over ----------


def test_the_order_starts_with_the_selected_one_and_has_each_service_once():
    setups, order = load_setups(), load_task_order()

    def names(selected):
        return [s.name for s in task_queue(selected, setups, order)]

    assert names("arm") == ["arm", "claude-code", "backup", "local"]
    assert names("sol") == ["sol", "claude-code", "backup", "local"]
    assert names("claude-code") == ["claude-code", "sol", "backup", "local"]
    assert names("backup") == ["backup", "sol", "claude-code", "local"]
    assert names("strong") == ["strong", "claude-code", "backup", "local"]  # OpenAI had its turn
    assert not setups["local"].pictures  # qwen3:4b cannot see: skipped
    with pytest.raises(NoSetup, match="only AI tasks"):
        pick("claude-code", setups)  # never the chat's


async def test_a_service_with_errors_gets_one_new_try_then_the_next_one(brain):
    b = await brain([DONE], chats={"one": 503})
    b.task.start("Turn", "one", b.arm)
    out = await ended(b.task, 10)
    assert len(b.seen["one"]) == 2
    assert out["result"] == "done" and out["setup"] == "code"
    assert out["took_over"].startswith("Claude Code took over: One is busy")
    assert b.did("ai_takeover")[0]["result"] == out["took_over"]


async def test_in_the_middle_the_next_one_gets_the_steps(brain):
    b = await brain([[TURN, {"limit": True}, "hang"]], chats={"one": [DONE]})
    said = []
    b.task.start("Turn the arm", "code", b.arm, news=said.append)
    out = await ended(b.task, 10)
    assert out["result"] == "done" and out["setup"] == "one"
    assert said == [f"One took over: {claude_code.PLAN_LIMIT}"] and len(b.runs()) == 1
    first = b.seen["one"][0]["messages"][1]["content"]
    assert "Turn the arm" in first and "move_joints" in first and "go on with it" in first
    assert not alive(b.runs()[0]["pid"])


async def test_a_new_picture_for_the_next_one(brain):
    b = await brain(
        [[call("raspbot_status"), {"limit": True}, "hang"]],
        chats={"one": [DONE]},
        raspbot=RaspbotDesk(bot := FakeRaspbot(distance_mm=1000)),
    )
    b.task.start("Look", "code", bot.name)
    assert (await ended(b.task, 10))["result"] == "done"
    assert b.did("raspbot_camera")


async def test_a_crash_starts_the_program_again_one_time(brain):
    b = await brain([[TURN, {"exit": 1}], [DONE]])
    b.task.start("Turn", "code", b.arm)
    assert (await ended(b.task, 10))["result"] == "done"
    assert "move_joints" in json.dumps(b.runs()[1]["first"]) and len(b.runs()) == 2
    b = await brain([{"exit": 1}], chats={"one": [DONE]})
    before = len(b.runs())
    b.task.start("Turn", "code", b.arm)
    out = await ended(b.task, 10)
    assert out["setup"] == "one" and len(b.runs()) == before + 2


async def test_a_failed_robot_task_and_stop_do_not_go_to_the_next_one(brain):
    failed = call("finish", result="failed", summary="The cube is gone.")
    b = await brain([failed], chats={"one": [DONE]})
    b.task.start("Pick", "code", b.arm)
    assert (await ended(b.task, 10))["result"] == "failed"
    fake_claude.install(b.folder, ["hang"])
    b.task.start("Pick", "code", b.arm)
    await until(lambda: len(b.runs()) == 2)
    b.app[ARMS].right.stop()
    assert (await ended(b.task))["result"] == "stopped" and not b.seen["one"]


async def test_with_none_left_the_task_says_what_is_missing(brain):
    b = await brain([DONE], chats={"one": 503}, login=False)
    b.task.start("Turn", "code", b.arm)
    out = await ended(b.task, 10)
    assert out["result"] == "AI error" and not b.runs()
    assert "not logged in" in out["message"] and "One is busy" in out["message"]
    d = await (await b.client.get("/api/ai-task")).json()
    assert {s["name"]: s["why"] for s in d["setups"]}["code"] == claude_code.NO_LOGIN


async def test_claude_codes_own_monthly_limit(brain):
    b = await brain([DONE], chats={"one": [DONE]})
    b.task.spend.equivalent_limit = lambda: 0.01
    b.task.spend.budget_usd = 0  # the money's budget does not stop Claude Code ...
    b.task.start("Turn", "code", b.arm)
    assert (await ended(b.task, 10))["setup"] == "code"
    b.task.spend.write("code", "m", Usage(), 1.0, kind="task", equivalent=True)
    with pytest.raises(TaskRefused, match="limit for Claude Code"):  # ... its own limit does
        b.task.start("Turn", "code", b.arm)
    b.task.spend.budget_usd = 5
    b.task.start("Turn", "code", b.arm)
    out = await ended(b.task, 10)
    assert out["setup"] == "one" and "limit for Claude Code" in out["took_over"]


# ---------- the small parts ----------


def test_the_newest_program_is_found(tmp_path, monkeypatch, real_find):
    monkeypatch.setattr(claude_code.shutil, "which", lambda name: None)
    assert real_find(tmp_path) is None
    for version in ("2.1.99", "2.1.331"):
        folder = tmp_path / f".vscode/extensions/anthropic.claude-code-{version}-linux-x64"
        fake_claude.install(folder / "resources/native-binary", [])
    assert "2.1.331" in real_find(tmp_path)


def test_extra_usage_that_costs_money_is_the_limit_too():
    reader = claude_code.ClaudeReader()
    line = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed"}}
    assert reader.read(line) == []
    line["rate_limit_info"]["isUsingOverage"] = True
    assert reader.read(line)[0].message == claude_code.PLAN_LIMIT


def test_the_setting_and_the_old_spend_log(tmp_path):
    assert config.claude_code_limit() == 50
    assert settings.write("place:claude_code_usd_month", 30) == 30
    assert config.claude_code_limit() == 30
    log = SpendLog(tmp_path, budget_usd=20)
    log.write("main", "m", Usage(10, 10), 0.5)
    log.write("claude-code", "m", Usage(10, 10), 3.0, kind="task", equivalent=True)
    month = log.month()
    assert month["spent_usd"] == 0.5 and month["api_equivalent_usd"] == 3.0
    assert month["api_equivalent_limit_usd"] == 30 and not log.over_equivalent()


async def test_the_assistant_can_name_claude_code(brain):
    bot = FakeRaspbot(distance_mm=1000)
    b = await brain([DONE], chats={"one": [DONE]}, raspbot=RaspbotDesk(bot))
    desk = b.app[BRAIN].chat.tasks
    ai = desk.tool()["function"]["parameters"]["properties"]["ai"]
    assert ai["enum"] == ["code", "one"] and "Claude Code" in ai["description"]
    over = asyncio.get_running_loop().create_future()
    over.set_result(True)
    args = {"goal": "look around", "robot": bot.name, "ai": "code"}
    _, line = await desk.call(json.dumps(args), AskingScreen(lambda robot: True), over)
    assert line == "I start a task with the Raspbot car and Claude Code: look around."
    out = await ended(b.task, 10)
    assert out["result"] == "done" and out["setup"] == "code"
