# ruff: noqa: F811 (`key` is a fixture from test_voice, used as an argument)
"""Issue #777: which robots each screen may drive, and what an AI may do with each robot (Auto, Ask
or Read-only). Fake robots, a stand-in for the AI, no hardware."""

import asyncio
import contextlib
import json
import time
from collections import deque
from types import SimpleNamespace

import pytest
import sample_robot
from mcp.server.mcpserver import Context
from test_ai_task import call, ended, scripted, setup_for, task_app
from test_arm_desk import ai_service
from test_hub_server import make_app
from test_plugins import brain as plugin_brain
from test_stops import told
from test_two_arms import controller, frame, two_arms
from test_voice import key  # noqa: F401 (a fixture)

from lab_os import config, permissions, plugins, settings
from lab_os.ai.assistant import Assistant
from lab_os.ai.chat import Conversation
from lab_os.ai.spend import SpendLog
from lab_os.devices import Device, Registry
from lab_os.hub import arm_desk, chat_api
from lab_os.hub.server import AI_TASK, ARMS, BRAIN, TOOLS, create_brain_app
from lab_os.motion_rules import MotionRules
from lab_os.permissions import (
    ALL_ROBOTS,
    ASK,
    AUTO,
    NO_ANSWER,
    READ_ONLY,
    SAID_NO,
    AiRequest,
    DriveFrom,
    ai_request,
)
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.so101 import training
from lab_os.stops import AI, ALL, MARKS
from lab_os.teleop import server as srv

HERE = "127.0.0.1"  # the test client's address: "another screen" once is_local says no
ARM, CAR = "fake-arm", "fake-raspbot"
TURN = {"joints": {"shoulder_pan": 2}, "relative": True}


class RealRaspbot(FakeRaspbot):
    is_fake = False  # it counts as a real one, so the screens' permissions apply to it


async def until(ready, within_s: float = 5.0) -> None:
    async with asyncio.timeout(within_s):
        while not ready():
            await asyncio.sleep(0.01)


@pytest.fixture
def another_screen(monkeypatch):
    for module in (srv, chat_api):
        monkeypatch.setattr(module, "is_local", lambda request: False)


@pytest.fixture
async def lab(aiohttp_client):
    """A brain with the fake arm and a car that counts as a real one."""
    car = RaspbotDesk(RealRaspbot(distance_mm=1000))
    on = plugins.active(Registry({ARM: Device(ARM, "fake")}), ["raspbot"])
    app = make_app(robots={"raspbot": [car]}, plugins=on, local_control_only=True)
    client = await aiohttp_client(app)
    server = app[BRAIN].chat.tools.server
    return SimpleNamespace(app=app, client=client, car=car, loop=app[ARMS].right, server=server)


class ClientContext(Context):
    """What the MCP server knows about a call that came over HTTP."""

    _who: tuple[str, str] = ("", "")

    @property
    def headers(self):
        return {"mcp-session-id": self._who[0]}

    @property
    def session(self):
        info = SimpleNamespace(name=self._who[1], title=None)
        return SimpleNamespace(client_params=SimpleNamespace(client_info=info))


def as_client(server, session: str, name: str = "claude-code"):
    """An MCP client's calls: (tool, arguments) → the answer as a dict. ToolError: refused."""

    async def run(tool: str, **args) -> dict:
        context = ClientContext(mcp_server=server)
        context._who = (session, name)
        out = await server.call_tool(tool, args, context)
        return json.loads(out.content[0].text)

    return run


@contextlib.asynccontextmanager
async def answering(modes, allow: bool | None = True, address: str | None = None):
    """A person who answers each question at once. The value: the questions' texts."""
    asked: list[str] = []

    async def person():
        while True:
            for q in list(modes.questions):
                if q.id not in seen:
                    seen.add(q.id)
                    asked.append(q.text)
                    if allow is not None:
                        assert modes.answer(q.id, allow, address) == ""
            await asyncio.sleep(0.005)

    seen: set[int] = set()
    task = asyncio.create_task(person())
    try:
        yield asked
    finally:
        task.cancel()


# ---------- part 1: a screen's robots ----------


def test_all_robots_includes_a_new_one_and_a_chosen_list_does_not():
    screens = DriveFrom({"a": ALL_ROBOTS, "b": ["raspbot1"], "c": []})
    assert screens.drives("a", "a-robot-that-is-added-later")
    assert screens.drives("b", "raspbot1") and not screens.drives("b", "so101-white")
    assert "c" not in screens and not screens.drives("c") and not screens.drives("nobody", "x")
    assert screens.listing() == {"a": "all", "b": ["raspbot1"]}
    assert DriveFrom({HERE}).drives(HERE, "any")  # an old list of addresses: All Robots


def test_drive_from_in_place_yaml_keeps_all_robots_for_a_name_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "active_dir", lambda: tmp_path)
    (tmp_path / "place.yaml").write_text(
        "name: x\ndrive_from: [10.0.0.1, 10.0.0.2: [raspbot1, xarm1]]\n"
    )
    assert config.load_place().drive_from == {"10.0.0.1": "all", "10.0.0.2": ("raspbot1", "xarm1")}


async def drive(client, robot: str, allowed: bool, address: str = HERE) -> dict:
    body = {"addresses": [address], "robot": robot, "allowed": allowed}
    r = await client.post("/api/command-center/drive", json=body)
    return await r.json()


async def test_the_command_center_gives_each_robot_by_itself(lab):
    state = await (await lab.client.get("/api/command-center")).json()
    assert state["robots"][0] == ARM and CAR in state["robots"] and state["drive_from"] == {}
    other = "192.168.8.50"
    assert (await drive(lab.client, CAR, True, other))["drive_from"] == {other: [CAR]}
    assert config.load_place().drive_from[other] == (CAR,)  # kept for the next start
    assert (await drive(lab.client, ARM, True, other))["drive_from"] == {other: [ARM, CAR]}
    assert (await drive(lab.client, "all", True, other))["drive_from"] == {other: "all"}
    assert config.load_place().drive_from[other] == "all"
    out = await drive(lab.client, ARM, False, other)  # All Robots without one: the others stay
    assert ARM not in out["drive_from"][other] and CAR in out["drive_from"][other]
    assert (await drive(lab.client, "all", False, other))["drive_from"] == {}
    assert other not in config.load_place().drive_from
    assert not (await drive(lab.client, "no-such-robot", True, other))["ok"]


async def test_a_screen_with_only_the_car_does_not_move_the_arm(lab, another_screen, ai_modes):
    lab.app[srv.DRIVE_FROM].add(HERE, [CAR])
    async with lab.client.ws_connect("/ws") as ws:
        await ws.send_json({"type": "joint_input", "t": 1, "rates": {"shoulder_pan": 1.0}})
        async with asyncio.timeout(3):
            while (m := await ws.receive_json()).get("type") != "status":
                pass
        assert m["may_drive"] is False and m["may_drive_arms"] == []
        assert lab.app[srv.CONTROL]["ws"] is None and lab.loop.last_command is None
    lab.app[AI_TASK].settings = lambda: config.AI_TASKS_DEFAULTS | {"on": True}
    body = {"task": "Turn", "model": "arm", "robot": ARM}
    r = await lab.client.post("/api/ai-task/start", json=body)
    assert r.status == 403 and "may not drive that robot" in (await r.json())["message"]
    for path, value in ((f"speed/{ARM}", {"max_speed": 0.5}), (f"ai-mode/{ARM}", {"mode": AUTO})):
        assert (await lab.client.post(f"/api/{path}", json=value)).status == 403
    for path, value in ((f"speed/{CAR}", {"max_speed": 0.5}), (f"ai-mode/{CAR}", {"mode": AUTO})):
        assert (await lab.client.post(f"/api/{path}", json=value)).status == 200
    async with lab.client.ws_connect("/ws/raspbot") as ws:
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: lab.car.moving == "forward")


async def test_a_robot_taken_away_holds_still_and_the_others_go_on(lab, another_screen):
    lab.app[srv.DRIVE_FROM].add(HERE, [ARM, CAR])
    async with lab.client.ws_connect("/ws/raspbot") as ws:
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: lab.car.moving == "forward")
        await drive(lab.client, ARM, False)
        await ws.send_json({"type": "drive", "dir": "forward"})
        assert lab.car.driver is not None  # another robot was taken away: the car goes on
        await drive(lab.client, CAR, False)
        assert lab.car.driver is None and lab.car.moving == ""
        assert lab.car.bot.last == ("stop",) and lab.car.stops == 0  # no STOP is on


async def test_a_task_ends_only_when_its_own_robot_is_taken_away(
    aiohttp_server, aiohttp_client, another_screen
):
    steps = [call("move_joints", joints={"shoulder_pan": 25}, relative=True)]
    app, task = task_app(setup_for(await aiohttp_server(scripted(steps, []))))
    client = await aiohttp_client(app)
    arm = app[TOOLS].right.name
    app[srv.DRIVE_FROM].add(HERE, [arm, CAR])
    app[ARMS].right.speed_scale = 0.1
    body = {"task": "Turn", "model": "arm", "robot": arm}
    assert (await client.post("/api/ai-task/start", json=body)).status == 200
    await until(lambda: app[ARMS].right.motion is not None)
    await drive(client, CAR, False)
    await asyncio.sleep(0.2)
    assert task.running and app[ARMS].right.motion is not None
    await drive(client, arm, False)
    assert (await ended(task, within_s=2))["message"].startswith("May drive was taken away")
    assert app[ARMS].right.motion is None and app[ARMS].right.stops == 0


def test_with_one_of_two_arms_a_page_drives_only_that_one():
    right, left = two_arms()
    left.barred = True
    now = 0.0
    for i in range(60):
        now += 0.02
        x = min(i, 40) * 0.0025
        raw = frame(controller(x=x, grip=1.0), controller(x=x, grip=1.0))
        right.inputs.update(srv.parse_frame(raw), now=now)
        right.step(now, 0.02)
        left.step(now, 0.02)
    assert abs(right.arm.read_joints()["shoulder_pan"]) > 1
    assert left.arm.read_joints()["shoulder_pan"] == 0.0 and left.frozen


async def test_the_brain_bars_the_arm_that_the_screen_may_not_drive(another_screen):
    right, left = two_arms()
    app = srv.create_app(right, local_control_only=True, drive_from={HERE: ["fake-left"]})
    page = object()
    app[srv.ARM_PAGES][page] = lambda arm: app[srv.DRIVE_FROM].drives(HERE, arm)
    raw = frame(controller(grip=1.0), controller(grip=1.0))
    assert srv.handle_message(app, raw, page)
    assert right.barred and not left.barred
    speed = right.speed_scale
    srv.handle_message(app, {"type": "set_speed", "speed_scale": 0.2}, page)
    assert (right.speed_scale, left.speed_scale) == (speed, 0.2)
    srv._release_control(app, page)
    assert not right.barred


async def test_resume_needs_the_robot_and_resume_all_needs_each_connected_one(lab, another_screen):
    lab.app[srv.DRIVE_FROM].add(HERE, [CAR])
    async with lab.client.ws_connect("/ws?role=monitor") as ws:
        may = (await told(ws))["may_resume"]
        assert may[CAR] and not (may[ARM] or may[ALL] or may[AI])
        for target in (ARM, CAR, AI):  # every screen may press every STOP
            await ws.send_json({"type": "stop", "targets": [target]})
        await until(lambda: all(MARKS.own_mark(t) for t in (ARM, CAR, AI)))
        for target in (ARM, AI, ALL, CAR):
            await ws.send_json({"type": "resume", "targets": [target]})
        await until(lambda: not MARKS.stopped(CAR))
        assert MARKS.stopped(ARM) and MARKS.stopped(AI)
        lab.app[srv.DRIVE_FROM].add(HERE, [CAR, ARM])
        await ws.send_json({"type": "resume", "targets": [AI]})
        await until(lambda: not MARKS.stopped(AI))
        lab.app[srv.DRIVE_FROM].add(HERE, [CAR])
        lab.loop.arm_connected = False  # not connected: Resume All does not need it
        await ws.send_json({"type": "stop", "targets": [ALL]})
        await until(lambda: MARKS.stopped(ALL))
        await ws.send_json({"type": "resume", "targets": [ALL]})
        await until(lambda: not MARKS.stopped(ALL))


# ---------- part 2: the modes ----------


def test_the_defaults_and_a_wrong_mode(ai_modes, tmp_path, monkeypatch):
    assert ai_modes.default == ASK and ai_modes.mode("raspbot1") == AUTO
    assert {ai_modes.mode(n) for n in ("so101-white", "raspbot1-ros", "added-later")} == {ASK}
    monkeypatch.setattr(config, "active_dir", lambda: tmp_path)
    (tmp_path / "place.yaml").write_text("name: x\nai_modes: {default: sometimes}\n")
    with pytest.raises(config.ConfigError, match="default must be one of auto, ask, read-only"):
        ai_modes.load()


def test_a_mode_is_kept_over_a_restart_and_default_takes_the_own_mode_away(ai_modes):
    ai_modes.set_mode("so101-white", READ_ONLY)
    ai_modes.set_mode("raspbot1", "default")
    ai_modes.load()  # the next start
    assert (ai_modes.mode("so101-white"), ai_modes.mode("raspbot1")) == (READ_ONLY, ASK)
    ai_modes.set_default(AUTO)
    assert ai_modes.mode("raspbot1") == AUTO and ai_modes.mode("so101-white") == READ_ONLY
    with pytest.raises(ValueError):
        ai_modes.set_mode("raspbot1", "sometimes")


async def test_ask_asks_an_mcp_client_once_for_each_robot(lab, ai_modes):
    claude = as_client(lab.server, "s1")
    async with answering(ai_modes) as asked:
        out = await claude("move_joints", goal="pick up the red cube", **TURN)
        assert out["result"] == "arrived"
        await claude("move_joints", goal="another goal", **TURN)
        assert asked == [f"Claude Code wants to move {ARM}: pick up the red cube."]
        await claude("raspbot_look", direction="left", degrees=5)  # another robot: a new question
        assert len(asked) == 2 and asked[1].startswith(f"Claude Code wants to move {CAR}: ")
        await as_client(lab.server, "s2", "codex-mcp-client")(
            "move_joints", **TURN
        )  # another client
        assert len(asked) == 3 and asked[2].startswith(f"Codex wants to move {ARM}: move joints")


async def test_auto_asks_nothing_and_read_only_moves_nothing(lab, ai_modes):
    claude = as_client(lab.server, "s1")
    async with answering(ai_modes) as asked:
        ai_modes.set_mode(ARM, AUTO)
        assert (await claude("move_joints", **TURN))["result"] == "arrived"
        ai_modes.set_mode(ARM, READ_ONLY)
        ai_modes.set_mode(CAR, READ_ONLY)
        for tool, args in (("move_joints", TURN), ("raspbot_look", {"direction": "ahead"})):
            with pytest.raises(Exception, match="Read-only for an AI.*AI Control of Robots"):
                await claude(tool, **args)
        assert (await claude("arm_status"))["connected"]  # it can look
        assert (await claude("stop"))["result"] == "stopped"  # its own stop is always permitted
        out = await claude("run_program", code="move_joints({'shoulder_pan': 9})")
        assert "Read-only" in json.dumps(out)
    assert asked == []


async def test_a_no_is_not_asked_again_for_the_same_request(lab, ai_modes):
    claude = as_client(lab.server, "s1")
    async with answering(ai_modes, allow=False) as asked:
        for _ in range(2):
            with pytest.raises(Exception, match=SAID_NO):
                await claude("move_joints", goal="turn", **TURN)
        assert len(asked) == 1 and lab.loop.last_command is None
        with pytest.raises(Exception, match=SAID_NO):
            await claude("move_joints", goal="pick up the cube", **TURN)
        assert len(asked) == 2  # another request


async def test_nobody_answers(lab, ai_modes, monkeypatch):
    monkeypatch.setattr(permissions, "ANSWER_S", 0.2)
    move = asyncio.create_task(as_client(lab.server, "s1")("move_joints", **TURN))
    await until(lambda: ai_modes.questions)
    # nothing is reserved while the question waits: a person can drive
    assert lab.app[TOOLS].right.who_has_control() == "free" and lab.loop.motion is None
    with pytest.raises(Exception, match=NO_ANSWER):
        await move
    assert not ai_modes.questions and lab.loop.last_command is None


async def test_two_questions_at_the_same_time(lab, ai_modes):
    arm = asyncio.create_task(as_client(lab.server, "s1")("move_joints", **TURN))
    look = {"direction": "left", "degrees": 5}
    car = asyncio.create_task(
        as_client(lab.server, "s2", "codex-mcp-client")("raspbot_look", **look)
    )
    await until(lambda: len(ai_modes.questions) == 2)
    by_robot = {q.robot: q for q in ai_modes.questions}
    assert ai_modes.answer(by_robot[CAR].id, True, None) == ""
    assert (await car)["result"] == "done" and not arm.done()
    assert ai_modes.answer(by_robot[ARM].id, False, None) == ""
    with pytest.raises(Exception, match=SAID_NO):
        await arm
    assert ai_modes.answer(by_robot[ARM].id, True, None) == "This question is over."


async def test_two_calls_of_one_client_wait_for_one_answer(lab, ai_modes):
    claude = as_client(lab.server, "s1")
    looks = [
        asyncio.create_task(claude("raspbot_look", goal="look", direction=d, degrees=3))
        for d in ("left", "right")
    ]
    async with answering(ai_modes) as asked:
        for out in await asyncio.gather(*looks):
            assert out["result"] == "done"
    assert len(asked) == 1


async def test_an_mcp_clients_yes_ends_after_10_minutes_and_at_a_stop(lab, ai_modes, monkeypatch):
    claude = as_client(lab.server, "s1")
    async with answering(ai_modes) as asked:
        await claude("move_joints", **TURN)
        request = lab.server.clients["s1"]
        now = time.monotonic()
        clock = SimpleNamespace(monotonic=lambda: now + 599, time=time.time)
        monkeypatch.setattr(permissions, "time", clock)
        assert request.allowed(ARM)
        clock.monotonic = lambda: now + 700
        assert not request.allowed(ARM)
        monkeypatch.setattr(permissions, "time", time)
        for target in (ARM, AI, ALL):
            assert request.allowed(ARM)
            lab.app[srv.STOP_DESK].stop([target])
            lab.app[srv.STOP_DESK].resume([target])
            assert not request.allowed(ARM)
            await claude("move_joints", **TURN)
        assert len(asked) == 4
        lab.app[srv.STOP_DESK].stop([CAR])  # another robot's STOP
        assert request.allowed(ARM)


async def test_a_stop_during_the_question_ends_it(lab, ai_modes):
    move = asyncio.create_task(as_client(lab.server, "s1")("move_joints", **TURN))
    await until(lambda: ai_modes.questions)
    lab.app[srv.STOP_DESK].stop([ARM])
    with pytest.raises(Exception, match="STOP"):
        await move
    assert not ai_modes.questions


async def test_read_only_during_a_move_ends_it_and_a_person_can_drive(lab, ai_modes):
    lab.loop.speed_scale = 0.1
    claude = as_client(lab.server, "s1")
    async with answering(ai_modes):
        big = {"joints": {"shoulder_pan": 25}, "relative": True}
        move = asyncio.create_task(claude("move_joints", **big))
        await until(lambda: lab.loop.motion is not None)
        r = await lab.client.post(f"/api/ai-mode/{ARM}", json={"mode": READ_ONLY})
        assert (await r.json()) == {"ok": True, "own": READ_ONLY, "mode": READ_ONLY}
        out = await asyncio.wait_for(move, 2)
        assert out["result"] == "stopped" and "Read-only" in json.dumps(out)
        assert lab.loop.frozen and not MARKS.something
        turn = asyncio.create_task(claude("raspbot_turn", direction="left", degrees=90))
        await until(lambda: lab.car.moving == "left")
        await lab.client.post(f"/api/ai-mode/{CAR}", json={"mode": READ_ONLY})
        assert lab.car.moving == "" and lab.car.stops == 0
        out = await asyncio.wait_for(turn, 5)
        assert out["result"] == "stopped" and "Read-only" in out["message"]
    assert await lab.car.press("a page", "forward") == ""  # a person drives


async def test_the_default_in_settings_changes_only_robots_with_no_mode_of_their_own(lab, ai_modes):
    ai_modes.set_mode(CAR, AUTO)
    lab.loop.speed_scale = 0.1
    async with answering(ai_modes):
        big = {"joints": {"shoulder_pan": 25}, "relative": True}
        move = asyncio.create_task(as_client(lab.server, "s1")("move_joints", **big))
        await until(lambda: lab.loop.motion is not None)
        body = {"key": settings.AI_MODE, "value": READ_ONLY}
        assert (await lab.client.post("/api/settings", json=body)).status == 200
        assert (await asyncio.wait_for(move, 2))["result"] == "stopped"
    assert ai_modes.mode(ARM) == READ_ONLY and ai_modes.mode(CAR) == AUTO


async def test_max_speed_up_asks_each_time_in_every_mode(lab, ai_modes):
    claude = as_client(lab.server, "s1")
    ai_modes.set_mode(CAR, AUTO)
    async with answering(ai_modes) as asked:
        out = await claude("set_max_speed", robot=CAR, percent=50)
        assert out["max_speed_pct"] == 50 and asked == []  # down: no question
        for pct, before in ((80, 50), (90, 80)):
            out = await claude("set_max_speed", robot=CAR, percent=pct)
            assert out["max_speed_pct"] == pct
            words = f"Claude Code wants to raise {CAR}'s Max Speed from {before} % to {pct} %."
            assert asked[-1] == words
        assert len(asked) == 2
        ai_modes.set_mode(CAR, READ_ONLY)
        for pct in (30, 100):
            with pytest.raises(Exception, match="Read-only"):
                await claude("set_max_speed", robot=CAR, percent=pct)
    async with answering(ai_modes, allow=False):
        ai_modes.set_mode(CAR, ASK)
        with pytest.raises(Exception, match=SAID_NO):
            await claude("set_max_speed", robot=CAR, percent=100)


async def test_no_ai_changes_a_mode(lab, ai_modes, monkeypatch):
    monkeypatch.setattr(config, "assistant_full_access", lambda: True)
    claude = as_client(lab.server, "s1")
    with pytest.raises(Exception, match="Only a person can change this"):
        await claude("change_setting", key=settings.AI_MODE, value=AUTO)
    tools = await lab.server.list_tools()
    assert not [t.name for t in tools if "mode" in t.name and "ai" in t.name.split("_")]
    out = await claude("run_program", code="set_mode('fake-arm', 'auto')")
    assert out["result"] == "error"
    for key_ in ("ai_modes", "ai_mode", settings.AI_MODE):
        with contextlib.suppress(Exception):
            await claude("change_device_setting", device="desk", key=key_, value=AUTO)
    assert ai_modes.mode(ARM) == ASK and ai_modes.default == ASK


async def test_a_program_asks_for_each_robot_and_its_time_limit_waits(lab, ai_modes):
    claude = as_client(lab.server, "s1")
    code = f"gripper(40, arm='{ARM}')\nlook('left', 5, robot='{CAR}')\nlook('ahead', robot='{CAR}')"
    program = asyncio.create_task(claude("run_program", code=code, time_limit_s=1, goal="tidy up"))
    await until(lambda: ai_modes.questions)
    await asyncio.sleep(1.2)  # longer than the time limit
    async with answering(ai_modes) as asked:
        out = await asyncio.wait_for(program, 10)
    assert out["result"] == "done", out
    assert asked == [f"Claude Code wants to move {r}: tidy up." for r in (ARM, CAR)]


async def test_a_program_ends_at_a_no(lab, ai_modes):
    claude = as_client(lab.server, "s1")
    async with answering(ai_modes, allow=False):
        out = await claude("run_program", code="gripper(40)\ngripper(90)", goal="open")
    assert out["result"] == "error" and SAID_NO in out["error"]
    assert lab.loop.last_command is None


# ---------- who sees the question, and who answers ----------


async def questions_on(lab, kind: str, device: str):
    ws = await lab.client.ws_connect("/ws?role=monitor")
    await ws.send_json({"type": "watch", "questions": kind, "device": device})
    return ws


async def shown(ws, within_s: float = 1.0) -> list[str]:
    with contextlib.suppress(TimeoutError):
        async with asyncio.timeout(within_s):
            while True:
                m = await ws.receive_json()
                if m.get("type") == "ai_questions" and m["questions"]:
                    return m["questions"]
    return []


async def test_an_ai_tools_question_shows_on_ai_control_and_the_brains_hub(lab, ai_modes):
    pages = {k: await questions_on(lab, k, "desk") for k in ("ai", "hub", "page")}
    move = asyncio.create_task(as_client(lab.server, "s1")("move_joints", goal="go", **TURN))
    [q] = await shown(pages["ai"])
    assert q["text"] == f"Claude Code wants to move {ARM}: go." and await shown(pages["hub"])
    assert await shown(pages["page"], 0.4) == []
    r = await lab.client.post(f"/api/ai-questions/{q['id']}", json={"allow": True})
    assert (await r.json())["ok"] and (await move)["result"] == "arrived"
    r = await lab.client.post(f"/api/ai-questions/{q['id']}", json={"allow": True})
    assert r.status == 409


async def test_only_a_screen_that_may_drive_the_robot_sees_it_and_answers(
    lab, ai_modes, another_screen
):
    lab.app[srv.DRIVE_FROM].add(HERE, [CAR])
    page = await questions_on(lab, "ai", "phone")
    move = asyncio.create_task(as_client(lab.server, "s1")("move_joints", **TURN))
    await until(lambda: ai_modes.questions)
    assert await shown(page, 0.5) == []
    url = f"/api/ai-questions/{ai_modes.questions[0].id}"
    r = await lab.client.post(url, json={"allow": True})
    assert r.status == 409 and "Only a screen that may drive" in (await r.json())["message"]
    lab.app[srv.DRIVE_FROM].add(HERE, [CAR, ARM])
    assert (await lab.client.post(url, json={"allow": True})).status == 200
    assert (await move)["result"] == "arrived"


def test_a_question_shows_on_the_screen_that_asked(ai_modes):
    def view(kind="page", device="", address="10.0.0.5", local=False):
        return permissions.View(kind, device, address, local)

    ai_modes.screens = DriveFrom({"10.0.0.5", "10.0.0.6"})
    phone = AiRequest(device="phone", address="10.0.0.5")
    ai_modes.questions = [permissions.Question(1, phone, ARM, "May I?", ("move", ARM))]
    assert ai_modes.shown_on(view(device="phone")) == [{"id": 1, "text": "May I?"}]
    assert ai_modes.shown_on(view(device="tablet")) == []
    assert ai_modes.shown_on(view(kind="ai", device="phone", address="10.0.0.6")) == []
    assert ai_modes.shown_on(view(kind="hub", local=True, address=HERE)) == []
    desk = AiRequest(device="desk")  # the brain's own computer
    ai_modes.questions = [permissions.Question(2, desk, ARM, "May I?", ("move", ARM))]
    assert ai_modes.shown_on(view(device="desk", local=True, address=HERE))
    assert ai_modes.shown_on(view(device="desk")) == []


# ---------- the assistant, AI tasks and the other ways ----------


@pytest.fixture
async def assistant(aiohttp_server, aiohttp_client, tmp_path, key):
    """The hub's assistant with a scripted AI: ask(text) gives the answer's words."""
    script, seen = deque(), []
    setup = setup_for(await aiohttp_server(ai_service(script, seen)))
    chat = Conversation(Assistant(), SpendLog(tmp_path / "spend"), setups=lambda: {"main": setup})
    arm = make_app()[ARMS].right.arm
    app = create_brain_app(
        srv.TeleopLoop(arm=arm, inputs=make_app()[ARMS].right.inputs),
        MotionRules((ARM,), True),
        chat=chat,
        robots={"raspbot": [RaspbotDesk(FakeRaspbot(distance_mm=1000))]},
    )
    task = app[AI_TASK]
    task.settings = lambda: config.AI_TASKS_DEFAULTS | {"on": True, "model": "arm"}
    steps = [call("move_joints", joints={"shoulder_pan": 3}, relative=True)]
    steps.append(call("finish", result="done", summary="Turned."))
    model = setup_for(await aiohttp_server(scripted(steps, [])))
    task.setups = lambda: {"arm": model}
    client = await aiohttp_client(app)

    async def ask(text: str) -> str:
        r = await client.post("/api/chat", json={"text": text, "device": "desk"})
        events = [json.loads(x) for x in (await r.text()).splitlines() if x]
        return "".join(e["text"] for e in events if e["type"] == "text")

    def told_the_ai() -> str:
        return [m for m in seen[-1]["messages"] if m["role"] == "tool"][-1]["content"]

    return SimpleNamespace(app=app, script=script, ask=ask, task=task, told=told_the_ai)


async def test_a_goal_in_words_asks_once_and_the_task_moves_until_its_end(assistant, ai_modes):
    a = assistant
    a.script.append(("tool", "start_robot_task", {"goal": "turn a little", "robot": ARM}))
    async with answering(ai_modes) as asked:
        said = await a.ask("turn the arm a little")
        assert "I start a task" in said and "wants to move" not in said  # typed: not said aloud
        assert (await ended(a.task))["result"] == "done"
    assert len(asked) == 1 and asked[0].endswith(f"wants to move {ARM}: turn a little.")
    a.script.append(("tool", "start_robot_task", {"goal": "turn again", "robot": ARM}))
    a.script.append(("words", "I do not do it."))
    async with answering(ai_modes, allow=False) as asked:
        await a.ask("turn again")
    assert SAID_NO in a.told() and len(asked) == 1 and not a.task.running


async def test_the_assistants_question_waits_and_no_task_runs(assistant, ai_modes):
    a = assistant
    a.script.append(("tool", "start_robot_task", {"goal": "turn", "robot": ARM}))
    asking = asyncio.create_task(a.ask("turn"))
    await until(lambda: ai_modes.questions)
    assert not a.task.running and ai_modes.questions[0].request.device == "desk"
    ai_modes.answer(ai_modes.questions[0].id, True, None)
    await asking
    await ended(a.task)


async def test_the_task_panels_start_is_the_yes_and_read_only_starts_nothing(
    aiohttp_server, aiohttp_client, ai_modes
):
    steps = [
        call("move_joints", joints={"shoulder_pan": 3}, relative=True),
        call("run_program", code="gripper(40)\nresult = 'ok'"),
        call("finish", result="done", summary="Turned."),
    ]
    app, task = task_app(setup_for(await aiohttp_server(scripted(steps, []))))
    client = await aiohttp_client(app)
    arm = app[TOOLS].right.name
    body = {"task": "Turn", "model": "arm", "robot": arm}
    async with answering(ai_modes) as asked:
        assert (await client.post("/api/ai-task/start", json=body)).status == 200
        assert (await ended(task))["result"] == "done"
        assert asked == []
        moves = [e["tool"] for e in app[TOOLS].right.calls.entries if e["outcome"] == "ok"]
        assert {"move_joints", "gripper"} <= set(moves)
    ai_modes.set_mode(arm, READ_ONLY)
    r = await client.post("/api/ai-task/start", json=body)
    assert r.status == 409 and "Read-only" in (await r.json())["message"]


async def test_the_arm_tools_ask_once_and_let_go_is_the_same_task(ai_modes, lab, monkeypatch):
    desk = arm_desk.ArmDesk(lab.app[TOOLS].right)

    async def hand_over():
        desk.holding = True
        return "bringing"

    monkeypatch.setattr(desk, "_hand_over", hand_over)
    async with answering(ai_modes) as asked:
        with ai_request(AiRequest("J.A.R.V.I.S.", "hand me the cube")):
            assert await desk.call(arm_desk.HAND, True) == ("bringing", [])
        with ai_request(AiRequest("J.A.R.V.I.S.", "let go")):
            result, _ = await desk.call(arm_desk.LET_GO, True)
        assert "gripper is open" in result
        assert asked == [f"J.A.R.V.I.S. wants to move {ARM}: hand me the cube."]


async def test_the_visitors_wave_has_no_question_but_not_in_read_only(lab, ai_modes):
    from lab_os.hub.settings_api import visitors_wave

    async with answering(ai_modes) as asked:
        with MARKS.request():
            await visitors_wave(lab.app)
        await until(lambda: lab.loop.motion is not None)
        lab.loop.stop()
        assert asked == []
        ai_modes.set_mode(ARM, READ_ONLY)
        with MARKS.request(), pytest.raises(ValueError, match="Read-only"):
            await visitors_wave(lab.app)


async def test_the_trained_policy_does_not_start_in_read_only(lab, ai_modes, monkeypatch):
    ai_modes.set_mode(training.ROBOT, READ_ONLY)

    def check(**_kw):
        raise AssertionError("it must not look at the arm")

    said = await training._start_on_green(
        lab.app, training.trained_policy.RUNNER, check, (training.ROBOT,), "", ai=True
    )
    assert said.startswith("Not started.") and "Read-only" in said


async def test_robots_may_move_wins_over_each_mode(aiohttp_client, ai_modes):
    app = make_app(rules=MotionRules((ARM,), False))
    await aiohttp_client(app)
    claude = as_client(app[BRAIN].chat.tools.server, "s1")
    for mode in (AUTO, ASK):
        ai_modes.set_mode(ARM, mode)
        with pytest.raises(Exception, match="Robots May Move is off"):
            await claude("move_joints", **TURN)
        assert not ai_modes.questions


async def test_a_made_up_plug_in_gets_both_parts(ai_modes, monkeypatch):
    """The sample robot has no code for permissions."""
    plugins.register(sample_robot.PLUGIN)
    try:
        devices = {ARM: Device(ARM, "fake"), "sample1": Device("sample1", "sample-bot")}
        registry = Registry(devices)
        monkeypatch.setattr("lab_os.hub.server.load_registry", lambda: registry)
        app = plugin_brain(registry)
        server = app[BRAIN].chat.tools.server
        claude = as_client(server, "s1")
        async with answering(ai_modes) as asked:
            await claude("sample_drive")
            await claude("sample_drive")
            assert asked == ["Claude Code wants to move sample1: sample drive."]
            ai_modes.set_mode("sample1", READ_ONLY)
            with pytest.raises(Exception, match="Read-only"):
                await claude("sample_drive")
            assert app[sample_robot.BOTS]["sample1"].drives == 2
        assert "sample1" in app[srv.STOP_DESK].connected()
    finally:
        plugins.unregister("sample")


async def test_an_mcp_clients_move_tools_take_the_goal(lab, ai_modes):
    out = await lab.server._handle_list_tools(None, None)
    fields = {t.name: t.input_schema.get("properties", {}) for t in out.tools}
    assert "goal" in fields["move_joints"] and "goal" in fields["raspbot_drive"]
    assert "goal" in fields["run_program"] and "goal" not in fields["arm_status"]
    inside = {t.name: t.input_schema for t in await lab.server.list_tools()}
    assert "goal" not in inside["move_joints"].get("properties", {})  # the assistant and the tasks
    async with answering(ai_modes) as asked:
        await lab.server.call_tool("move_joints", TURN | {"goal": "look left"})
    assert asked == [f"The assistant wants to move {ARM}: look left."]
