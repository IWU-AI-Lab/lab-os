"""AI tasks trust the picture, and Continue sends a reply to the last task (issue #694). A scripted
OpenAI-style service stands in for the model, on the fake arm and the fake Raspbot."""

import asyncio

import pytest
from test_ai_task import call, ended, scripted, setup_for, task_app
from test_find_object import CUP, NoMatches, table_picture
from test_table_map import _plain_map

from lab_os.ai.task_loop import CONTINUE_S, STOP_BEFORE, TaskRefused
from lab_os.hub import ai_control_api
from lab_os.hub.server import ARMS, TOOLS
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.tools import colour_search
from lab_os.tools import find_object as finder
from lab_os.tools.mcp_server import INSTRUCTIONS


@pytest.fixture
def started(aiohttp_client):
    """Start the brain app (its teleop loop runs, so moves finish); close it after the test."""

    async def go(app):
        return await aiohttp_client(app)

    return go


def first_message(body: dict) -> str:
    """The first user message of a request: the goal."""
    return next(m["content"] for m in body["messages"] if m["role"] == "user")


# ---------- the picture counts more than the detector ----------


def test_a_detector_that_finds_nothing_says_to_look_at_the_picture():
    """The cube is in the picture, but the detector and the colour miss it (2026-12-08): the
    answer tells the model to look itself and to use table_point."""
    cube = (20, 5, (190, 190, 185), 2.5, 2.5)  # its blue face is not seen from this camera
    picture = table_picture(cube, CUP)
    view = finder.View("arm-cam-stand", picture, _plain_map("arm-cam-stand"))
    r = finder.find(NoMatches(), [view], "blue cube", colour_search.load())
    assert r["count"] == 0
    assert "miss things" in r["message"] and "table_point" in r["message"], r["message"]
    assert "Give up only after you looked" in r["message"]


def test_the_instructions_put_the_picture_first_and_know_the_wrist_camera():
    words = " ".join(INSTRUCTIONS.split())
    assert "The picture counts more than the detector: the detector misses things" in words
    assert "table_point works for the wrist camera too" in words and "no missing skill" in words


async def test_the_task_tells_the_model_to_trust_the_picture(aiohttp_server, started):
    seen = []
    steps = [call("finish", result="failed", summary="No cube.")]
    server = await aiohttp_server(scripted(steps, seen))
    app, task = task_app(setup_for(server))
    await started(app)
    task.start("Pick up the cube", "arm", app[TOOLS].right.name)
    await ended(task)
    system = seen[0]["messages"][0]["content"]
    assert "The pictures count more than the object detector" in system
    assert "table_point" in system and "wrist camera" in system
    assert 'finish with "failed" or "cannot" only after you looked yourself' in system


# ---------- Continue ----------


async def test_a_reply_gets_the_last_tasks_goal_steps_and_result(aiohttp_server, started):
    seen = []
    steps = [
        call("arm_status"),
        call("finish", result="failed", summary="I see no blue cube."),
        call("finish", result="done", summary="Picked it."),
    ]
    server = await aiohttp_server(scripted(steps, seen))
    app, task = task_app(setup_for(server))
    await started(app)
    arm = app[TOOLS].right.name
    assert task.status()["can_continue"] == []
    with pytest.raises(TaskRefused, match="nothing to continue"):
        task.start("it is there", "arm", arm, continues=True)
    task.start("Pick up the cube and put it down 10 cm to the left", "arm", arm)
    assert task.status()["can_continue"] == []  # it runs: nothing to reply to yet
    assert (await ended(task))["result"] == "failed"
    assert task.status()["can_continue"] == [arm]
    task.start("the blue cube is right there. only one face is blue", "arm", arm, continues=True)
    out = await ended(task)
    assert out["result"] == "done" and out["continues"].startswith("Pick up the cube")
    goal = first_message(seen[2])
    assert "The last task: Pick up the cube and put it down 10 cm to the left" in goal
    assert "How it ended: failed. I see no blue cube." in goal
    assert "arm_status(" in goal  # its steps in short
    assert goal.endswith("The person's reply: the blue cube is right there. only one face is blue")
    assert STOP_BEFORE not in goal
    # the same tools and limits as a new task
    assert {t["function"]["name"] for t in seen[2]["tools"]} == {
        t["function"]["name"] for t in seen[0]["tools"]
    }
    # "What the AI did" shows that it continues, and so does the Finished Tasks list
    starts = [e for e in app[TOOLS].right.calls.entries if e["tool"] == "ai_task"]
    assert "continues" not in starts[0]["args"]
    assert starts[-1]["args"]["continues"].startswith("Pick up the cube")
    assert task.history.entries()[0]["continues"].startswith("Pick up the cube")
    # a second reply gets the goal and the first reply
    task.start("now put it back", "arm", arm, continues=True)
    await ended(task)
    goal = first_message(seen[3])
    assert "The person replied: the blue cube is right there" in goal


async def test_a_reply_gets_the_last_tasks_pictures(aiohttp_server, started):
    seen = []
    steps = [call("finish", result="failed", summary="No cube.")]
    server = await aiohttp_server(scripted(steps, seen))
    app, task = task_app(setup_for(server))
    await started(app)
    arm = app[TOOLS].right.name
    task.start("Find the cube", "arm", arm)
    await ended(task)
    picture = {"url": "data:image/jpeg;base64,AAAA", "taken": 1.0, "camera": "arm-cam-wrist"}
    task._last[arm]["pictures"] = [picture]
    task.start("look again", "arm", arm, continues=True)
    await ended(task)
    parts = seen[1]["messages"][-1]["content"]
    texts = [p["text"] for p in parts if p["type"] == "text"]
    assert "The last task's last pictures, the oldest first:" in texts
    assert any(p["type"] == "image_url" for p in parts)


async def test_no_continue_after_one_hour_or_for_another_robot(aiohttp_server, started):
    server = await aiohttp_server(scripted([call("finish", result="done", summary="Ok.")], []))
    bot = FakeRaspbot(distance_mm=1000)
    app, task = task_app(setup_for(server), raspbot=RaspbotDesk(bot))
    await started(app)
    arm = app[TOOLS].right.name
    task.start("Wave", "arm", arm)
    await ended(task)
    assert task.status()["can_continue"] == [arm]
    with pytest.raises(TaskRefused, match=f"No task on {bot.name}"):
        task.start("again", "arm", bot.name, continues=True)
    task._last[arm]["ended"] -= CONTINUE_S + 1
    assert task.status()["can_continue"] == []
    with pytest.raises(TaskRefused, match="last hour"):
        task.start("again", "arm", arm, continues=True)


async def test_continue_after_stop_is_a_new_decision(aiohttp_server, started):
    seen = []
    server = await aiohttp_server(scripted([call("arm_status")], seen, delay=3.0))
    app, task = task_app(setup_for(server))
    await started(app)
    arm = app[TOOLS].right.name
    task.start("Look at the table", "arm", arm)
    await asyncio.sleep(0.2)
    app[ARMS].right.stop()
    assert (await ended(task, within_s=1.0))["result"] == "stopped"
    task.start("go on, slower", "arm", arm, continues=True)  # a person's click: it runs
    assert task.running
    await asyncio.sleep(0.3)
    assert STOP_BEFORE in first_message(seen[-1])
    app[ARMS].right.stop()  # and STOP ends the reply too
    assert (await ended(task, within_s=1.0))["result"] == "stopped"


async def test_continue_has_the_permission_rules_of_start(aiohttp_server, started, monkeypatch):
    server = await aiohttp_server(scripted([call("finish", result="done", summary="Ok.")], []))
    app, task = task_app(setup_for(server))
    client = await started(app)
    arm = app[TOOLS].right.name
    body = {"task": "Wave", "model": "arm", "robot": arm}
    assert (await client.post("/api/ai-task/start", json=body)).status == 200
    await ended(task)
    d = await (await client.get("/api/ai-task")).json()
    assert d["can_continue"] == [arm]
    reply = body | {"task": "once more", "continue": True}
    monkeypatch.setattr(ai_control_api, "screen_may_drive", lambda request, robot="": False)
    r = await client.post("/api/ai-task/start", json=reply)
    assert r.status == 403 and not task.running
    monkeypatch.setattr(ai_control_api, "screen_may_drive", lambda request, robot="": True)
    on = task.settings
    task.settings = lambda: on() | {"on": False}
    r = await client.post("/api/ai-task/start", json=reply)
    assert r.status == 409 and "off" in (await r.json())["message"]


def test_the_steps_that_a_reply_gets_are_short():
    from lab_os.ai.task_loop import _continued

    before = {
        "goal": "Wave",
        "steps": ["x" * 10],
        "left_out": 12,
        "result": "stopped",
        "message": "STOP ended the task.",
    }
    words = _continued(before, "again")
    assert "(12 earlier steps are left out)" in words and STOP_BEFORE in words
