# ruff: noqa: F811 (`key` and `brain` are fixtures, used as arguments)
"""Issue #659: a goal said or typed to the hub's assistant starts an AI task on a robot. The fake
arm, the fake Raspbot, and stand-ins for the assistant's AI, the task's AI and the voice service."""

import asyncio
import json
from collections import deque
from types import SimpleNamespace

import pytest
from test_ai_task import call, ended, scripted
from test_ai_task import setup_for as task_setup
from test_arm_desk import ai_service
from test_chat import conversation, setup_for
from test_drive_permission import HERE
from test_drive_taken import another_screen  # noqa: F401 (a fixture)
from test_full_access import offered
from test_ros2_plugin import until as wait_for
from test_voice import SECOND, fake_voice, gemini_setup, key, until  # noqa: F401

from lab_os import config
from lab_os.ai.task_loop import NOT_STARTED
from lab_os.asker import DRIVE_TAKEN
from lab_os.hub.server import AI_TASK, BRAIN, LOOP, TOOLS, create_brain_app
from lab_os.hub.task_desk import GOAL, TASK, result_words, spoken
from lab_os.personas import Persona
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.raspbot.page import RASPBOT
from lab_os.robots.fake import FakeArm
from lab_os.stops import ALL
from lab_os.teleop import server as srv
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.venues import Venue

DRIVE = call("raspbot_turn", direction="right", degrees=2)
DONE = call("finish", result="done", summary="It stands at the door. The door is open.")
SAID = "I start a task with the Raspbot car: drive to the door."
TOLD = "The Raspbot car finished the task. It stands at the door."


@pytest.fixture
async def brain(aiohttp_server, aiohttp_client, tmp_path, key, monkeypatch):
    """The brain with the fake arm and the fake Raspbot. `script`: the assistant's answers;
    `steps`: the task's AI; `on`: the settings."""
    b = SimpleNamespace(script=deque(), seen=[], steps=[DRIVE, DONE], task_seen=[])
    b.on = {"tasks": True, "arm": True}
    monkeypatch.setattr(config, "assistant_moves_arm", lambda: b.on["arm"])
    chat = conversation(setup_for(await aiohttp_server(ai_service(b.script, b.seen))), tmp_path)
    voice = gemini_setup(await aiohttp_server(fake_voice()))
    b.bot = FakeRaspbot(distance_mm=1000)
    arm = FakeArm()
    arm.connect()
    b.app = create_brain_app(
        TeleopLoop(arm=arm, inputs=InputState()),
        Venue("v", ("fake-arm",), True, 0.5),
        chat=chat,
        persona=lambda: Persona(id="p", display_name="P", voice="test", wake_word="hey_jarvis"),
        voices=lambda: {"test": voice},
        robots={"raspbot": RaspbotDesk(b.bot)},
    )
    b.chat, b.task, b.voice = chat, b.app[AI_TASK], b.app[BRAIN].voice
    setup = task_setup(await aiohttp_server(scripted(b.steps, b.task_seen)))
    b.task.settings = lambda: config.AI_TASKS_DEFAULTS | {"on": b.on["tasks"], "model": "arm"}
    b.task.setups = lambda: {"arm": setup}
    b.client = await aiohttp_client(b.app)

    def goal(robot=None, goal="drive to the door"):
        b.script.append(("tool", TASK, {"goal": goal, "robot": robot or b.bot.name}))

    async def ask(text="drive the Raspbot to the door", device="desk"):
        r = await b.client.post("/api/chat", json={"text": text, "device": device})
        events = [json.loads(line) for line in (await r.text()).splitlines() if line]
        return "".join(e["text"] for e in events if e["type"] == "text")

    async def refused(robot=None) -> str:
        """Ask for a task that must not start: what the assistant's AI was told."""
        goal(robot)
        b.script.append(("words", "I can't."))
        assert await ask() == "I can't."
        assert not b.task.running and not b.task_seen and b.app[LOOP].last_command is None
        return [m for m in b.seen[-1]["messages"] if m["role"] == "tool"][-1]["content"]

    b.drove = lambda: any(sent[0] == "drive" for sent in b.bot.sent)
    b.goal, b.ask, b.refused = goal, ask, refused
    return b


async def speak(ws, events) -> None:
    """Hold the mic and talk, until the answer was all sent."""
    await ws.send_json({"type": "listen", "mode": "ask"})
    await until(ws, "listening", events)
    await ws.send_bytes(SECOND)
    await ws.send_bytes(SECOND)
    await ws.send_json({"type": "end"})
    await until(ws, "audio_end", events)


def skip_the_sound(b) -> None:
    """The page played the answer (the test does not wait for its seconds)."""
    for lk in b.voice.links:
        lk._audio_ends = 0.0


# ---------- the start and the result ----------


async def test_a_typed_goal_starts_the_task_and_the_result_comes_back(brain):
    ws = await brain.client.ws_connect("/ws/voice?device=desk")
    other = await brain.client.ws_connect("/ws/voice?device=tv")
    brain.goal()
    assert await brain.ask() == SAID
    assert len(brain.seen) == 1 and TASK in offered(brain.seen[0])  # no second answer
    out = await ended(brain.task)
    assert out["result"] == "done" and out["text"] == "drive to the door"
    assert out["robot"] == brain.bot.name
    events = []
    await until(ws, "audio_end", events)
    assert {"type": "told", "text": TOLD} in events  # shown and said on the screen that asked
    assert "".join(e["text"] + " " for e in events if e["type"] == "audio").strip() == TOLD
    assert brain.chat.messages[-1] == {"role": "assistant", "content": TOLD}
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(other.receive(), 0.2)


async def test_the_robot_waits_until_the_spoken_goal_has_played(brain):
    ws = await brain.client.ws_connect("/ws/voice?device=desk")
    brain.goal()
    events = []
    await speak(ws, events)
    assert next(e for e in events if e["type"] == "audio")["text"] == SAID
    await asyncio.sleep(0.4)
    assert brain.task.running and not brain.task_seen and not brain.drove()
    skip_the_sound(brain)
    await ws.send_json({"type": "played", "done": True})
    assert (await ended(brain.task))["result"] == "done"
    events.clear()
    await until(ws, "audio_end", events)
    assert {"type": "told", "text": TOLD} in events


async def test_a_new_question_during_the_spoken_goal_moves_nothing(brain):
    ws = await brain.client.ws_connect("/ws/voice?device=desk")
    brain.goal()
    await speak(ws, [])
    await ws.send_json({"type": "played", "done": True})  # the press ends the sound first
    await ws.send_json({"type": "listen", "mode": "ask"})
    out = await ended(brain.task)
    assert out["result"] == "stopped" and out["message"] == NOT_STARTED
    assert not brain.task_seen and not brain.drove()
    assert brain.app[LOOP].stops == 0  # no STOP: it would end the new question's moves


async def test_the_result_waits_for_a_person_who_talks(brain):
    ws = await brain.client.ws_connect("/ws/voice?device=desk")
    other = await brain.client.ws_connect("/ws/voice?device=tv")
    brain.goal()
    await brain.ask()
    await other.send_json({"type": "listen", "mode": "ask"})  # someone talks at another screen
    await until(other, "listening", [])
    await ended(brain.task)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(ws.receive(), 0.5)
    await other.send_json({"type": "cancel"})
    assert (await until(ws, "told", []))["text"] == TOLD


async def test_conversation_mode_does_not_hear_the_result(brain):
    """The result goes between two questions, and the microphone listens again after it."""
    ws = await brain.client.ws_connect("/ws/voice?device=desk")
    await ws.send_json({"type": "converse", "on": True})
    await until(ws, "listening", [])
    brain.goal()
    await brain.ask()
    await ended(brain.task)
    await ws.send_json({"type": "cancel"})  # nobody talked for a while
    events = []
    await until(ws, "audio_end", events)
    assert "told" in [e["type"] for e in events]
    with pytest.raises(TimeoutError):  # it plays: nothing listens
        await asyncio.wait_for(ws.receive(), 1.5)
    await ws.send_json({"type": "played", "done": True})
    await until(ws, "listening", [])


async def test_what_is_the_raspbot_doing(brain):
    brain.steps[:] = [call("raspbot_status"), call("raspbot_turn", direction="left", degrees=60)]
    brain.goal()
    await brain.ask()
    await wait_for(lambda: brain.task.state["step"])
    brain.script.append(("words", "It looks for the door."))
    await brain.ask("what is the Raspbot doing?")
    system = brain.seen[-1]["messages"][0]["content"]
    assert f'A task runs now: {brain.bot.name}, the goal "drive to the door"' in system
    assert "Looking first." in system
    brain.goal(goal="turn around")  # one task at a time
    brain.script.append(("words", "It still drives to the door."))
    await brain.ask("turn the Raspbot around")
    assert "A task is running" in brain.seen[-1]["messages"][-1]["content"]
    await brain.app[RASPBOT].stop("a page")
    assert (await ended(brain.task))["result"] == "stopped"


# ---------- STOP and May drive ----------


async def test_stop_ends_the_task_and_the_screen_says_so(brain):
    brain.steps[:] = [call("move_joints", joints={"shoulder_pan": 25}, relative=True)]
    ws = await brain.client.ws_connect("/ws/voice?device=desk")
    brain.app[LOOP].speed_scale = 0.3
    brain.goal(robot=brain.app[TOOLS].name, goal="turn to the left")
    assert "arm" in await brain.ask("turn the arm to the left")
    await wait_for(lambda: brain.app[LOOP].motion is not None)
    brain.app[LOOP].stop()
    assert (await ended(brain.task))["result"] == "stopped"
    told = (await until(ws, "told", []))["text"]
    assert told.endswith("stopped. STOP ended the task.")


async def test_stop_during_the_spoken_goal(brain):
    ws = await brain.client.ws_connect("/ws/voice?device=desk")
    brain.goal()
    await speak(ws, [])
    brain.app[srv.STOP_DESK].stop([ALL], "desk")
    assert (await ended(brain.task, within_s=1))["message"] == "STOP ended the task."
    assert not brain.task_seen and not brain.drove()


async def test_may_drive_taken_away_ends_the_task(brain, another_screen):
    brain.steps[:] = [call("raspbot_turn", direction="left", degrees=60)]
    ws = await brain.client.ws_connect("/ws/voice?device=desk")
    brain.app[srv.DRIVE_FROM].add(HERE)
    brain.goal()
    assert await brain.ask() == SAID
    await wait_for(brain.drove)
    brain.app[srv.DRIVE_FROM].discard(HERE)
    await srv.check_drivers(brain.app)
    assert (await ended(brain.task, within_s=2))["message"] == DRIVE_TAKEN
    assert (await until(ws, "told", []))["text"] == f"The Raspbot car stopped. {DRIVE_TAKEN}"


# ---------- what is missing ----------


async def test_the_assistant_hears_which_setting_is_missing(brain, another_screen):
    brain.on["tasks"] = False
    said = await brain.refused()
    assert "Settings → Assistant → AI Tasks" in said and "May drive" in said
    brain.on["tasks"] = True
    said = await brain.refused()
    assert "AI Tasks" not in said and "May drive" in said
    brain.app[srv.DRIVE_FROM].add(HERE)
    brain.on["arm"] = False
    arm = brain.app[TOOLS].name
    assert "The Assistant May Move the Arm" in await brain.refused(arm)
    brain.goal()
    assert await brain.ask() == SAID  # the car does not need the arm's setting
    await ended(brain.task)


async def test_no_motion_and_a_public_venue(brain):
    arm = brain.app[TOOLS].name
    brain.app[BRAIN].venue = Venue("v", ("fake-arm",), True, 0.5, public=True)
    assert "public venue" in await brain.refused(arm)
    brain.app[BRAIN].venue = Venue("v", ("fake-arm",), False, 0.5)
    assert "Robots May Move" in await brain.refused()


async def test_no_robot_and_an_unknown_robot(brain):
    assert "no robot called 'r2d2'" in await brain.refused("r2d2")
    brain.script.extend([("tool", TASK, {"goal": "drive to the door"}), ("words", "Which robot?")])
    assert await brain.ask("drive to the door") == "Which robot?"
    assert "Ask the person which robot" in brain.seen[-1]["messages"][-1]["content"]


# ---------- the words ----------


def test_the_words():
    def robot(name, title, *models):
        return SimpleNamespace(name=name, profile=SimpleNamespace(title=title, models=models))

    white = robot("so101-white", "SO-101 arm", "so101")
    cars = [
        robot("raspbot1", "Raspbot car", "raspbot"),
        robot("raspbot2", "Raspbot car", "raspbot"),
    ]
    assert spoken(white, [white]) == "the white SO-101 arm"
    assert spoken(cars[0], cars[:1]) == "the Raspbot car"
    assert spoken(cars[0], cars) == "the Raspbot car raspbot1"

    def words(result, message):
        return result_words("the Raspbot car", {"result": result, "message": message})

    assert words("failed", "The door is closed. I tried it.") == (
        "The Raspbot car did not finish the task. The door is closed."
    )
    assert words("time limit", "The task reached its time limit (5 min).").endswith("(5 min).")
    assert words("cannot", "").endswith("can't do the task.")
    assert words("stopped", NOT_STARTED).startswith("The Raspbot car did not move. The task did")


# ---------- the person's words (issue #735) ----------


def test_the_goal_keeps_every_condition():
    """The tool asks for the person's full words, not a short goal."""
    for words in ("own words", "condition", "if you can find it", "very close", "Do not shorten"):
        assert words in GOAL
    assert "short," not in GOAL


async def test_the_tool_offers_the_full_goal_description(brain):
    brain.script.append(("words", "Hello."))
    await brain.ask("hello")
    tool = next(t for t in brain.seen[-1]["tools"] if t["function"]["name"] == TASK)
    assert tool["function"]["parameters"]["properties"]["goal"]["description"] == GOAL


async def test_a_goal_with_a_condition_reaches_the_task_unchanged(brain):
    goal = "just drive to the chair if you can find it, and stop very close to it"
    brain.goal(goal=goal)
    said = await brain.ask(
        "hey jarvis, just drive the Raspbot to the chair if you can find it, and stop very close "
        "to it"
    )
    assert said == f"I start a task with the Raspbot car: {goal}."
    out = await ended(brain.task)
    assert out["text"] == goal  # the Task panel shows this
    assert goal in json.dumps(brain.task_seen)  # the task's AI got the full words
