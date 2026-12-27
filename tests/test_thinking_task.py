"""Issue #707: a model that thinks does an AI task (OpenAI's Responses API), the finished
tasks, and the real reason of an error. A scripted service: no internet, no keys."""

import asyncio
import json
from dataclasses import replace

import aiohttp
import pytest
from aiohttp import web
from test_ai_task import call, ended, scripted, setup_for, started, task_app  # noqa: F401

from lab_os import config
from lab_os.ai import responses
from lab_os.ai.client import AiError, Reply, Usage, _http_error, stream_chat
from lab_os.ai.models import Setup, load_setups
from lab_os.ai.task_history import TaskHistory
from lab_os.ai.task_loop import FINISH_TOOL
from lab_os.hub.server import ARMS, TOOLS
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk

DONE = call("finish", result="done", summary="Ok.")
USAGE = {
    "input_tokens": 1000,
    "output_tokens": 100,
    "input_tokens_details": {"cached_tokens": 600, "cache_write_tokens": 300},
}
TOO_OLD = (
    "Function tools with reasoning_effort are not supported for gpt-6-luna in "
    "/v1/chat/completions. To use function tools, use /v1/responses."
)


def thinking(steps: list, seen: list) -> web.Application:
    """Each request answers with the next step: a list of tool calls, one tool call, text, or an
    event ({"type": ...}) that ends the answer. The last step repeats."""

    async def answer(request):
        body = await request.json()
        seen.append(body)
        n = len(seen)
        step = steps[min(n, len(steps)) - 1]
        items = [{"type": "reasoning", "id": f"r{n}", "summary": [], "encrypted_content": f"t{n}"}]
        events = []
        end = {"type": "response.completed", "response": {"usage": USAGE}}
        if isinstance(step, dict) and "type" in step:
            end = step
        elif isinstance(step, str):
            events.append({"type": "response.output_text.delta", "delta": step})
            content = [{"type": "output_text", "text": step}]
            items.append({"type": "message", "role": "assistant", "content": content})
        else:
            for i, c in enumerate(step if isinstance(step, list) else [step]):
                one = {"type": "function_call", "call_id": f"c{n}-{i}", "name": c["tool"]}
                items.append(one | {"arguments": json.dumps(c["args"])})
        events += [{"type": "response.output_item.done", "item": i} for i in items]
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        for e in [*events, end]:
            await resp.write(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode())
        return resp

    app = web.Application()
    app.router.add_post("/v1/responses", answer)
    return app


def thinker(server, **changes) -> Setup:
    options = {"reasoning_effort": "medium", "max_completion_tokens": 900}
    return replace(setup_for(server), responses=True, options=options, **changes)


# ---------- a task ----------


async def test_a_model_that_thinks_does_a_task(aiohttp_server, started):  # noqa: F811
    seen = []
    steps = [
        [call("arm_status"), call("list_pictures")],
        call("move_joints", joints={"shoulder_pan": 3}, relative=True),
        DONE,
    ]
    setup = thinker(await aiohttp_server(thinking(steps, seen)), price_write_5m=1.0)
    app, task = task_app(setup)
    await started(app)
    task.start("Turn a little", "arm", app[TOOLS].right.name)
    out = await ended(task)
    assert out["result"] == "done" and out["rounds"] == 3
    first = seen[0]
    assert first["reasoning"] == {"effort": "medium"} and first["max_output_tokens"] == 900
    assert first["store"] is False and "max_completion_tokens" not in first
    assert "reasoning_effort" not in first and "messages" not in first
    assert first["input"][0]["role"] == "developer" and first["input"][1]["role"] == "user"
    tool = first["tools"][0]
    assert tool["name"] and tool["strict"] is False and "function" not in tool
    # each request only adds to the one before: the cache and the model's thoughts stay
    for before, after in zip(seen, seen[1:], strict=False):
        assert after["input"][: len(before["input"])] == before["input"]
        assert after["tools"] == before["tools"]
    added = seen[1]["input"][2:]
    assert [i["type"] for i in added] == [
        *("reasoning", "function_call", "function_call"),
        *("function_call_output", "function_call_output"),
    ]
    assert added[0]["encrypted_content"] == "t1"
    assert [i["call_id"] for i in added[3:]] == ["c1-0", "c1-1"]
    # the money: fresh, cached and written tokens each have their price
    one = setup.cost(1000, 100, 600, 300)
    assert out["cost_usd"] == pytest.approx(3 * one, abs=1e-5)
    assert task.spend.entries()[0]["tokens_cached"] == 600


async def test_the_pictures_and_the_notes_stay_in_the_tool_answers(
    aiohttp_server,
    started,  # noqa: F811
):
    seen = []
    steps = [call("raspbot_camera"), call("raspbot_status"), DONE]
    server = await aiohttp_server(thinking(steps, seen))
    bot = FakeRaspbot(distance_mm=1000)
    app, task = task_app(thinker(server), raspbot=RaspbotDesk(bot))
    await started(app)
    task.start("Look", "arm", bot.name)
    assert (await ended(task))["result"] == "done"
    last = seen[-1]["input"]
    assert last[: len(seen[1]["input"])] == seen[1]["input"]
    answers = [i["output"] for i in last if i["type"] == "function_call_output"]
    assert len([i for i in last if i.get("role") == "user"]) == 1  # no new turn
    assert all(any(p.get("text", "").startswith("Now:") for p in a) for a in answers)


async def test_text_with_no_tool_call_keeps_the_thoughts(aiohttp_server, started):  # noqa: F811
    seen = []
    app, task = task_app(thinker(await aiohttp_server(thinking(["I think so.", DONE], seen))))
    await started(app)
    task.start("Look", "arm", app[TOOLS].right.name)
    assert (await ended(task))["result"] == "done"
    assert [i["type"] for i in seen[1]["input"][2:]] == ["reasoning", "message", "message"]
    assert "ai_says" in [e["tool"] for e in app[TOOLS].right.calls.entries]


async def test_stop_ends_a_model_that_thinks(started):  # noqa: F811
    setup = Setup("arm", "http://none/v1", "m", responses=True)
    app, task = task_app(setup)
    await started(app)

    async def slow(*_):
        await asyncio.sleep(30)

    task._ask_thinking = slow
    task.start("Look", "arm", app[TOOLS].right.name)
    await asyncio.sleep(0.2)
    app[ARMS].right.stop()
    assert (await ended(task, within_s=1.0))["result"] == "stopped"


def test_at_the_end_only_finish_is_allowed_and_the_tools_stay_the_same():
    tools = [{"type": "function", "function": {"name": "look", "parameters": {}}}, FINISH_TOOL]
    setup = Setup("x", "http://none", "m")
    plain, last = responses.request(setup, [], tools), responses.request(setup, [], tools, "finish")
    assert last["tools"] == plain["tools"] and "tool_choice" not in plain
    assert last["tool_choice"]["tools"] == [{"type": "function", "name": "finish"}]


# ---------- errors ----------


@pytest.mark.parametrize(
    "end, words",
    [
        (
            {
                "type": "response.incomplete",
                "response": {
                    "usage": USAGE,
                    "incomplete_details": {"reason": "max_output_tokens"},
                },
            },
            "limit for one answer",
        ),
        (
            {"type": "response.failed", "response": {"error": {"message": "It broke. Sorry."}}},
            "stopped with an error: It broke.$",
        ),
        ({"type": "error", "message": "Too long"}, "stopped with an error: Too long"),
        ({"type": "response.in_progress"}, "too early"),
    ],
)
async def test_an_answer_that_does_not_end_well(aiohttp_server, end, words):
    setup = thinker(await aiohttp_server(thinking([end], [])))
    reply = Reply()
    async with aiohttp.ClientSession() as session:
        with pytest.raises(AiError, match=words):
            await responses.ask(session, setup, [], reply, [], 5)
    assert not reply.tool_calls
    if end["type"] == "response.incomplete":
        assert reply.usage == Usage(1000, 100, 600, written_5m=300)  # it costs money


def test_an_error_says_the_real_reason():
    setup = Setup("strong", "http://none", "gpt-6-luna", where="OpenAI, thinking")

    def words(status, **error):
        return str(_http_error(setup, status, json.dumps({"error": error}) if error else ""))

    assert words(400, message=TOO_OLD) == (
        "OpenAI refused the request: Function tools with reasoning_effort are not supported for "
        "gpt-6-luna in /v1/chat/completions."
    )
    assert "Try again" not in words(400) and "HTTP 400" in words(400)
    assert words(429, code="insufficient_quota", message="x") == (
        "The account at OpenAI is out of credit."
    )
    assert "Try again" in words(429, code="rate_limit_exceeded", message="x")
    assert "Try again" in words(503, message="x")
    assert "no access to the model" in words(403, message="You have no access to the model.")
    assert "API key" in words(401, message="x")
    gemini = json.dumps([{"error": {"message": "The key has no quota"}}])
    assert "The key has no quota" in str(_http_error(setup, 400, gemini))


async def test_a_refused_request_costs_nothing(aiohttp_server, started):  # noqa: F811
    async def refuse(_request):
        return web.json_response({"error": {"message": TOO_OLD}}, status=400)

    service = web.Application()
    service.router.add_post("/v1/chat/completions", refuse)
    server = await aiohttp_server(service)
    app, task = task_app(setup_for(server, price_in=10.0))
    await started(app)
    task.start("Look", "arm", app[TOOLS].right.name)
    out = await ended(task)
    assert out["result"] == "AI error" and "reasoning_effort" in out["message"]
    assert "Try again" not in out["message"]
    assert out["cost_usd"] == 0 and not task.spend.entries()


async def test_the_chat_closes_the_connection_after_an_error_in_the_stream(aiohttp_server):
    async def answer(request):
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        await resp.write(b'data: {"error": {"message": "No."}}\n\n')
        return resp

    service = web.Application()
    service.router.add_post("/v1/chat/completions", answer)
    setup = setup_for(await aiohttp_server(service))
    async with aiohttp.ClientSession() as session:
        with pytest.raises(AiError, match="stopped with an error: No."):
            async for _ in stream_chat(session, setup, [], Reply()):
                pass


# ---------- the Task panel ----------


async def test_the_cost_limit_says_where_to_change_it(aiohttp_server, started):  # noqa: F811
    server = await aiohttp_server(scripted([call("arm_status")], [], tokens=(100_000, 100)))
    app, task = task_app(setup_for(server, price_in=10.0), cost_limit_usd=0.5)
    await started(app)
    task.start("Look", "arm", app[TOOLS].right.name)
    message = (await ended(task))["message"]
    assert "cost limit" in message and "$0.50" in message
    assert "Settings → Assistant → AI Task Cost Limit" in message


async def test_the_panel_lists_only_setups_that_can_do_a_task(
    aiohttp_server,
    started,  # noqa: F811
):
    good = setup_for(await aiohttp_server(scripted([DONE], [])))
    app, task = task_app(good)
    blind, no_hands = replace(good, name="b", pictures=False), replace(good, name="t", tools=False)
    no_key = replace(good, name="k", key_env="LAB_NO_SUCH_KEY")
    task.setups = lambda: {s.name: s for s in (good, blind, no_hands, no_key)}
    await started(app)
    listed = {s["name"]: s for s in task.status()["setups"]}
    assert set(listed) == {"arm", "k"}
    assert not listed["k"]["usable"] and "LAB_NO_SUCH_KEY" in listed["k"]["why"]


async def test_the_finished_tasks_are_kept(aiohttp_server, started):  # noqa: F811
    server = await aiohttp_server(scripted([call("arm_status"), DONE], []))
    app, task = task_app(setup_for(server))
    client = await started(app)
    assert (await (await client.get("/api/ai-task/finished")).json()) == {"tasks": []}
    for goal in ("The first", "The second"):
        task.start(goal, "arm", app[TOOLS].right.name)
        await ended(task)
    tasks = (await (await client.get("/api/ai-task/finished")).json())["tasks"]
    assert [t["goal"] for t in tasks] == ["The second", "The first"]
    first = tasks[1]
    assert first["robot"] == app[TOOLS].right.name and first["model"] == "test-model"
    assert first["result"] == "done" and first["steps"] == 2
    assert first["seconds"] >= 0 and first["cost_usd"] > 0
    assert (config.logs_dir() / "ai-tasks.jsonl").is_file()  # also there after a restart


def test_a_half_written_line_is_skipped(tmp_path):
    path = tmp_path / "ai-tasks.jsonl"
    path.write_text('{"goal": "One"}\n{"goal": "Tw')
    assert TaskHistory(lambda: path).entries() == [{"goal": "One"}]


def test_models_yaml_has_sol_and_astra():
    setups = load_setups()
    sol, astra = setups["sol"], setups["astra"]
    assert sol.model == "gpt-6.2-sol" and astra.model == "gpt-6.2-astra"
    for s in (sol, astra, setups["strong"]):
        assert s.responses and s.keeps and s.options["reasoning_effort"] != "none"
    assert sol.price_write_5m == 2.5 and astra.price_write_5m == 10.0
    assert not setups["arm"].keeps and not setups["main"].responses
    assert config.ai_tasks()["model"] == "sol" == config.AI_TASKS_DEFAULTS["model"]
