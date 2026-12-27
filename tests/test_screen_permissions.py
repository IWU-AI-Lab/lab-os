# ruff: noqa: F811 (`key` is a fixture from test_voice, used as an argument)
"""Issue #626: Full Access gives the assistant no more than the asking screen may do, Deploy and the
Raspbot's program buttons work on the brain's computer only, and Forget needs May drive."""

import asyncio
from collections import deque

import pytest
from robots_of import the_car
from test_full_access import MOVES, PICTURES, SYSTEM, chat_app, offered
from test_hub_server import make_app
from test_voice import SECOND, key, until, voice_app  # noqa: F401 (key: a fixture)

from lab_os import config
from lab_os.ai.tools import ANY_SCREEN, BRAIN, DRIVE, DRIVING_SCREEN, MISSING, needs
from lab_os.hub import chat_api, voice
from lab_os.hub.server import ARMS, TOOLS
from lab_os.hub.server import PROGRAMS as SESSIONS
from lab_os.plugins.raspbot import page as raspbot_page
from lab_os.teleop import server as srv

HERE = "127.0.0.1"  # the test client's address: "another screen" once is_local says no
TRAINING = {"training_lelab", "training_lerobot_teleop"}
SETTINGS = {"change_setting", "visitor_mode", "restart_lab_os", "shut_down_lab_os", "quest_view"}
DRIVES = MOVES - {"stop"} | {"run_program", "wave_arm"} | DRIVING_SCREEN


@pytest.fixture
def another_screen(monkeypatch):
    for module in (srv, chat_api, voice, raspbot_page):
        monkeypatch.setattr(module, "is_local", lambda request: False)


@pytest.fixture
async def full(aiohttp_server, aiohttp_client, tmp_path, key, monkeypatch):
    """Full Access on: the app, ask(text), the AI's script and the requests it got."""
    monkeypatch.setattr(config, "assistant_full_access", lambda: True)
    script, seen = deque(), []
    app, ask = await chat_app(aiohttp_server, aiohttp_client, tmp_path, script, seen)
    return app, ask, script, seen


def tool_result(request) -> str:
    return [m for m in request["messages"] if m["role"] == "tool"][-1]["content"]


async def test_a_screen_that_may_not_drive_gets_no_tool_that_acts(full, another_screen):
    app, ask, script, seen = full
    # the model asks for a move, training and a setting anyway: each one is refused
    for name, args, need in (
        ("gripper", {"open_pct": 100}, DRIVE),
        ("teleop_speed", {"speed_scale": 0.11}, DRIVE),
        ("training_lelab", {"on": True}, BRAIN),
        ("change_setting", {"key": "place:assistant_full_access", "value": False}, BRAIN),
    ):
        script.extend([("tool", name, args), ("words", "This screen may not do that.")])
        await ask(f"do {name}")
        assert MISSING[need] in tool_result(seen[-1]), name
    assert not app[TOOLS].right.calls.entries and app[ARMS].right.speed_scale != 0.11
    tools = offered(seen[0])
    assert not tools & (DRIVES | TRAINING | SETTINGS)
    assert not tools & {"raspbot_drive", "raspbot_turn", "raspbot_look", "raspbot_approach"}
    # STOP, the pictures and the screens stay
    assert tools >= PICTURES | ANY_SCREEN | {"stop", "hub_screens", "list_settings"}
    system = seen[0]["messages"][0]["content"]
    for need, name in ((DRIVE, "gripper"), (BRAIN, "change_setting")):
        line = next(x for x in system.splitlines() if MISSING[need] in x)
        assert name in line


async def test_a_screen_with_may_drive_moves_but_changes_no_settings(full, another_screen):
    app, ask, script, seen = full
    app[srv.DRIVE_FROM].add(HERE)
    script.extend([("tool", "gripper", {"open_pct": 100}), ("words", "Open.")])
    await ask("open the gripper")
    assert [e["tool"] for e in app[TOOLS].right.calls.entries] == ["gripper"]
    tools = offered(seen[0])
    assert tools >= DRIVES and not tools & (TRAINING | SETTINGS)
    system = seen[0]["messages"][0]["content"]
    assert MISSING[BRAIN] in system and MISSING[DRIVE] not in system


async def test_may_drive_taken_away_during_the_question(full, another_screen, monkeypatch):
    app, ask, script, seen = full
    app[srv.DRIVE_FROM].add(HERE)
    tools = app[chat_api.BRAIN].chat.tools
    listed = tools.openai_tools

    async def then_off(**kw):
        out = await listed(**kw)
        app[srv.DRIVE_FROM].discard(HERE)
        return out

    monkeypatch.setattr(tools, "openai_tools", then_off)
    script.extend([("tool", "gripper", {"open_pct": 100}), ("words", "I may not.")])
    await ask("open the gripper")
    assert "gripper" in offered(seen[0])
    assert MISSING[DRIVE] in tool_result(seen[-1]) and not app[TOOLS].right.calls.entries


async def test_the_brains_computer_keeps_every_tool(full):
    _, ask, script, seen = full
    script.append(("words", "Hello."))
    await ask("what can you do?")
    assert offered(seen[0]) >= MOVES | PICTURES | SYSTEM | {"run_program", "raspbot_drive"}
    assert not any(why in seen[0]["messages"][0]["content"] for why in MISSING.values())


async def test_every_tool_that_acts_needs_a_permission(full):
    """A new tool that changes something needs the brain's computer, until a list says less."""
    app, *_ = full
    tools = {t.name: t for t in await app[chat_api.BRAIN].chat.tools.server.list_tools()}
    free = {n for n, t in tools.items() if not needs(t) and not t.annotations.read_only_hint}
    assert free == ANY_SCREEN | {"stop", "raspbot_stop", "ros2_stop"}
    assert {n for n, t in tools.items() if needs(t) == BRAIN} == TRAINING | SETTINGS


async def test_a_spoken_question_has_its_screens_permission(
    aiohttp_client, aiohttp_server, key, tmp_path, monkeypatch, another_screen
):
    app, conv, _ = await voice_app(aiohttp_server, tmp_path)
    asked = []
    ask = conv.ask

    def note(*args, **kw):
        asked.append((kw["local"], kw["may_drive"]))
        return ask(*args, **kw)

    monkeypatch.setattr(conv, "ask", note)
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws/voice")
    await ws.send_json({"type": "listen", "mode": "ask"})
    await until(ws, "listening", [])
    await ws.send_bytes(SECOND)
    await ws.send_bytes(SECOND)
    await ws.send_json({"type": "end"})
    await until(ws, "audio_end", [])
    [(local, may_drive)] = asked
    assert not local and not may_drive()
    app[srv.DRIVE_FROM].add(HERE)  # the Command Center turns May drive on: at once
    assert may_drive()
    await ws.close()


async def test_the_raspbots_programs_only_on_the_brains_computer(aiohttp_client, another_screen):
    app = make_app()
    app[srv.DRIVE_FROM].add(HERE)  # May drive is not enough
    client = await aiohttp_client(app)
    async with client.ws_connect("/ws/raspbot") as ws, asyncio.timeout(5):
        status = await ws.receive_json()
        assert status["may_drive"] and not status["may_program"]
        for action in ("deploy", "start-yahboom", "stop-lab"):
            await ws.send_json({"type": "program", "action": action})
            while (reply := await ws.receive_json())["type"] != "programs":
                pass
            assert reply["message"] == raspbot_page.BRAIN_ONLY
    assert the_car(app).programs.calls == []


async def test_forget_needs_may_drive(aiohttp_client, another_screen):
    app = make_app()
    client = await aiohttp_client(app)
    app[SESSIONS].get("main").glb["cube"] = 1

    async def forget():
        return await client.post("/api/ai-programs/end", json={"session": "main"})

    assert (await (await client.get("/api/ai-calls")).json())["may_forget"] is False
    r = await forget()
    assert r.status == 403 and "may drive" in (await r.json())["message"]
    assert app[SESSIONS].summary()
    app[srv.DRIVE_FROM].add(HERE)
    assert (await (await client.get("/api/ai-calls")).json())["may_forget"] is True
    assert (await (await forget()).json())["ok"] and not app[SESSIONS].summary()


async def test_ai_control_says_if_this_screen_may_drive(aiohttp_client, another_screen):
    """Issue #695: /api/ai-calls says Robots May Move and this screen's permission apart."""
    app = make_app()
    client = await aiohttp_client(app)
    d = await (await client.get("/api/ai-calls")).json()
    assert d["may_drive"] is False and "motion_allowed" in d
    app[srv.DRIVE_FROM].add(HERE)
    assert (await (await client.get("/api/ai-calls")).json())["may_drive"] is True
