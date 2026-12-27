# ruff: noqa: F811 (`key` and `brain` are fixtures, used as arguments)
"""Issue #750: Stop All, a STOP for each robot, and Stop AI, each with its Resume. A STOP stops
exactly what its name says. Fake robots: the fake arm, the fake Raspbot and the fake ROS 2 robot.
LeRobot Control, the trained policy and LeLab: `test_page_stop.py`."""

import asyncio
import contextlib
import json
import shutil
import subprocess
import time

import pytest
from headless import launch
from mcp import Client
from test_ai_task import call, ended, scripted, setup_for, task_app
from test_hub_server import VENUE, make_app
from test_robot_tools import _free_port
from test_ros2_plugin import until
from test_speak_a_goal import brain  # noqa: F401 (a fixture)
from test_voice import key  # noqa: F401 (a fixture)

from lab_os import REPO_ROOT, plugins
from lab_os.ai.task_loop import TaskRefused
from lab_os.devices import Device, Registry
from lab_os.hub import shutdown_api
from lab_os.hub.server import AI_TASK, BRAIN, LOOP, TOOLS, create_brain_app
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.raspbot.page import RASPBOT
from lab_os.plugins.ros2.page import ROS2
from lab_os.plugins.so101 import training
from lab_os.robots.fake import FakeArm
from lab_os.stops import AI, ALL, MARKS, Stops
from lab_os.teleop import server as srv
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.teleop.server import STOP_DESK
from lab_os.tools.mcp_server import McpHttp

ARM, CAR, ROS = "fake-arm", "fake-raspbot", "ros2"  # `ROS` stands for the fake robot's own name
TURN = {"joints": {"shoulder_pan": 5}, "relative": True}
NODE = shutil.which("node")
FAR = {"direction": "back", "cm": 100}  # some seconds of driving


# ---------- the marks ----------


def test_stop_all_then_resume_one_robot():
    m = Stops()
    m.robots = lambda: ("a", "b")
    m.press(ALL, "pi7")
    assert m.stopped("a") and m.stopped("b") and m.stopped(AI)
    m.resume("a")
    assert not m.stopped("a") and m.stopped("b") and m.stopped(AI)
    assert m.why_not("a") == "" and m.why_not("b") == "Stop All is on. Press Resume All first."
    m.press(ALL)  # again: the resumed robot is stopped too
    assert m.stopped("a")


def test_resume_all_keeps_a_robots_own_stop():
    m = Stops()
    m.robots = lambda: ("a", "b")
    m.press("a")
    m.press(ALL)
    assert m.why_not("a") == "Stop a and Stop All are on. Press Resume a first."
    m.resume(ALL)
    assert m.stopped("a") and not m.stopped("b") and not m.stopped(AI)
    m.resume("a")
    assert not m.something


def test_resume_of_a_robot_clears_both_marks():
    m = Stops()
    m.robots = lambda: ("a", "b")
    m.press("a")
    m.press(ALL)
    m.resume("a")
    assert not m.stopped("a") and m.stopped("b")


def test_an_ai_needs_the_robot_and_the_ai_free():
    m = Stops()
    m.press(AI)
    assert m.why_not("a") == "" and m.why_not("a", ai=True).startswith("Stop AI is on.")
    m.resume(AI)
    m.press("a")
    assert m.why_not("a", ai=True) == "Stop a is on. Press Resume a first."
    assert m.why_not("b", ai=True) == ""
    with m.request():  # an AI's own request hears that it cannot press Resume
        assert "Only a person can press it" in m.why_not("a")


def test_a_robot_plugged_in_while_stop_all_is_on_is_stopped():
    m = Stops()
    m.press(ALL)
    assert m.stopped("new-robot")


def test_a_request_stays_ended_after_resume():
    m = Stops()
    with m.request():
        assert not m.ended("a")
        m.press("b")
        assert not m.ended("a") and m.ended("b")
        m.press("a")
        m.resume("a")
        assert m.ended("a")
    assert not m.ended("a")  # a person's own code
    with m.request():
        assert not m.ended("a")  # a new request


def test_one_robot_with_two_names_has_one_stop():
    """raspbot1-ros is raspbot1, reached through ROS 2."""
    m = Stops()
    m.body = lambda name: name.removesuffix("-ros")
    m.press("raspbot1-ros")
    assert m.stopped("raspbot1") and m.stop_name("raspbot1-ros") == "Stop raspbot1"
    m.resume("raspbot1")
    assert not m.stopped("raspbot1-ros")


# ---------- each button, while people drive every robot ----------


class Lab:
    """A brain with the three fake robots, and a page for each that holds its button."""

    def __init__(self, client, desk):
        self.client, self.app, self.car = client, client.app, desk
        self.ros = client.app[ROS2]
        self.page = {CAR: object(), ROS: object()}
        self.said: dict[str, str] = {}

    @property
    def loop(self) -> TeleopLoop:
        return self.app[LOOP]

    def name(self, robot: str) -> str:
        return self.ros.name if robot == ROS else robot

    def stop(self, *targets) -> None:
        self.app[STOP_DESK].stop([self.name(t) for t in targets], "pi7")

    def resume(self, *targets) -> None:
        self.app[STOP_DESK].resume([self.name(t) for t in targets], "pi7")

    @contextlib.asynccontextmanager
    async def driven_by_hand(self):
        """Each page sends its held button again and again, as the pages do."""

        async def hold(ws):
            while True:
                await ws.send_json({"type": "joint_input", "t": 1, "rates": {"shoulder_pan": 0.1}})
                self.said[CAR] = await self.car.press(self.page[CAR], "forward")
                self.said[ROS] = await self.ros.press(self.page[ROS], "forward")
                await asyncio.sleep(0.03)

        async with self.client.ws_connect("/ws") as ws:
            await ws.send_json({"type": "joint_input", "t": 1, "rates": {}})  # nothing held yet
            await asyncio.sleep(0.05)
            holding = asyncio.create_task(hold(ws))
            try:
                await until(lambda: self.moving() == {ARM, CAR, ROS})
                yield ws
            finally:
                holding.cancel()

    def moving(self) -> set[str]:
        out = set() if self.loop.frozen else {ARM}
        out |= {CAR} if self.car.moving else set()
        return out | ({ROS} if self.ros.moving else set())


@pytest.fixture
async def lab(aiohttp_client):
    on = plugins.active(
        Registry({ARM: Device(ARM, "fake")}),
        ["raspbot", "ros2"],
    )
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    client = await aiohttp_client(make_app(robots={"raspbot": desk}, plugins=on))
    out = Lab(client, desk)
    await until(lambda: out.ros.robot.connected)
    out.ros.robot.stop_check = "ok"
    return out


@pytest.mark.parametrize(
    ("button", "stops"),
    [
        (ALL, {ARM, CAR, ROS}),
        (ARM, {ARM}),
        (CAR, {CAR}),
        (ROS, {ROS}),
        (AI, set()),  # a person drives: it goes on
    ],
)
async def test_a_stop_stops_exactly_what_its_name_says(lab, button, stops):
    async with lab.driven_by_hand():
        lab.stop(button)
        await until(lambda: lab.moving() == {ARM, CAR, ROS} - stops)
        await asyncio.sleep(0.3)  # the buttons are held: the others go on, the stopped ones stay
        assert lab.moving() == {ARM, CAR, ROS} - stops
        lab.resume(button)
        await asyncio.sleep(0.3)
        assert lab.moving() == {ARM, CAR, ROS} - stops  # a held button after Resume moves nothing
        for robot in stops - {ARM}:
            assert "Let go" in lab.said[robot]
    await lab.car.release(lab.page[CAR])
    await lab.ros.release(lab.page[ROS])
    async with lab.driven_by_hand():  # let go, then pressed again: all move
        pass


async def test_stop_all_then_resume_one_robot_moves_only_that_one(lab):
    lab.stop(ALL)
    lab.resume(CAR)
    assert await lab.car.press("a", "forward") == ""
    assert "Stop All is on. Press Resume All first." in await lab.ros.press("b", "forward")
    async with lab.client.ws_connect("/ws") as ws:
        for rates in ({}, *[{"shoulder_pan": 1.0}] * 10):
            await ws.send_json({"type": "joint_input", "t": 1, "rates": rates})
            await asyncio.sleep(0.02)
        assert lab.loop.frozen and "Stop All" in lab.loop.status()["stopped"]


async def test_a_robots_own_stop_stays_after_resume_all(lab):
    lab.stop(CAR)
    lab.stop(ALL)
    lab.resume(ALL)
    assert await lab.ros.press("b", "forward") == ""
    assert f"Stop {CAR} is on" in await lab.car.press("a", "forward")
    lab.resume(CAR)
    await lab.car.release("a")
    assert await lab.car.press("a", "forward") == ""


async def test_a_page_that_does_not_know_its_robot_stops_all(lab):
    """The safe side: no target, or a robot that is not here."""
    lab.app[STOP_DESK].stop([], "")
    assert MARKS.stopped(ARM) and MARKS.stopped(CAR) and MARKS.stopped(AI)
    lab.resume(ALL)
    lab.app[STOP_DESK].stop(["no-such-robot"], "")
    assert MARKS.stopped(ALL)


async def test_a_new_start_of_the_brain_has_no_marks(lab):
    lab.stop(ALL)
    make_app()
    assert not MARKS.something


async def test_with_two_arms_each_has_its_own_stop():
    inputs = InputState()
    loops = []
    for name in ("right", "left"):
        arm = FakeArm(name=name)
        arm.connect()
        loops.append(TeleopLoop(arm=arm, inputs=inputs))
    loops[0].left = loops[1]
    app = srv.create_app(loops[0], plugins=[])
    app[STOP_DESK].stop(["left"], "")
    assert loops[1].stops and not loops[0].stops and MARKS.stopped("left")
    app[STOP_DESK].stop(["right", "left"], "")  # Arm Control's one button
    assert loops[0].stops and MARKS.stopped("right") and not MARKS.stopped(ALL)


# ---------- each button, while an AI moves a robot ----------


async def stop_while_an_ai_drives(lab, button) -> tuple[str, float]:
    """An MCP client drives the car. How its move ended, and how long after the press."""
    async with Client(lab.app[BRAIN].chat.tools.server) as ai:
        moving = asyncio.create_task(ai.call_tool("raspbot_drive", FAR))
        await until(lambda: lab.car.moving)
        t0 = time.monotonic()
        lab.stop(button)
        await until(lambda: not lab.car.moving)
        took = time.monotonic() - t0
        r = await asyncio.wait_for(moving, 2)
        return json.loads(r.content[0].text)["result"], took


@pytest.mark.parametrize("button", [ALL, CAR, AI])
async def test_a_stop_ends_an_ais_move(lab, button):
    result, took = await stop_while_an_ai_drives(lab, button)
    assert result == "stopped" and took < 0.2
    assert ("stop",) in lab.car.bot.sent


@pytest.mark.parametrize("button", [ARM, ROS])
async def test_another_robots_stop_does_not_end_an_ais_move(lab, button):
    async with Client(lab.app[BRAIN].chat.tools.server) as ai:
        moving = asyncio.create_task(ai.call_tool("raspbot_drive", {"direction": "back", "cm": 10}))
        await until(lambda: lab.car.moving)
        lab.stop(button)
        assert json.loads((await moving).content[0].text)["result"] != "stopped"
        assert not MARKS.stopped(CAR)


async def test_stop_ai_while_a_person_drives_one_robot_and_an_ai_another(lab):
    page = object()

    async def hold():
        while True:
            await lab.ros.press(page, "forward")
            await asyncio.sleep(0.05)

    holding = asyncio.create_task(hold())
    try:
        await until(lambda: lab.ros.moving)
        assert (await stop_while_an_ai_drives(lab, AI))[0] == "stopped"
        await asyncio.sleep(0.2)
        assert lab.ros.moving and lab.ros.driver is page
    finally:
        holding.cancel()


@pytest.mark.parametrize("button", [ALL, AI])
async def test_every_move_tool_is_refused_and_the_others_work(lab, button):
    preview = {"moves": [{"tool": "move_joints", "joints": {"shoulder_pan": 5}}]}
    async with Client(lab.app[BRAIN].chat.tools.server) as ai:
        tools = (await ai.list_tools()).tools
        assert not [t.name for t in tools if "resume" in t.name]
        moves = {t.name for t in tools if t.annotations and t.annotations.open_world_hint}
        assert {"move_to", "run_program", "wave_arm", "raspbot_drive", "ros2_drive"} <= moves
        lab.stop(button)
        lab.car.bot.sent.clear()
        name = MARKS.resume_name(button)
        for tool in sorted(moves):
            r = await ai.call_tool(tool, {})
            assert r.is_error and f"Press {name} first." in r.content[0].text, tool
        last = lab.app[TOOLS].calls.entries[-1]  # AI Control shows it
        assert last["outcome"] == "refused"
        assert lab.loop.motion is None
        assert not any(m[0] == "drive" for m in lab.car.bot.sent)
        for tool in ("arm_status", "list_poses", "raspbot_status", "ros2_status"):
            assert not (await ai.call_tool(tool, {})).is_error, tool
        r = json.loads((await ai.call_tool("preview_move", preview)).content[0].text)
        assert r["result"] == "ok" and r["can_move_now"] is False and name in r["now"]
        for tool in ("stop", "raspbot_stop", "ros2_stop"):
            assert not (await ai.call_tool(tool, {})).is_error, tool
        assert MARKS.stopped(AI)  # an AI's stop does not end a person's STOP
        lab.resume(button)
        assert not (await ai.call_tool("move_joints", TURN)).is_error
        back = {"direction": "back", "cm": 1}
        assert not (await ai.call_tool("raspbot_drive", back)).is_error


async def test_a_robots_stop_refuses_only_its_own_tools(lab):
    async with Client(lab.app[BRAIN].chat.tools.server) as ai:
        lab.stop(CAR)
        r = await ai.call_tool("raspbot_drive", {"direction": "back", "cm": 1})
        assert r.is_error and f"Press Resume {CAR} first." in r.content[0].text
        assert not (await ai.call_tool("move_joints", TURN)).is_error


async def test_an_ais_own_stop_stops_only_its_robot_and_sets_no_mark(lab):
    async with lab.driven_by_hand(), Client(lab.app[BRAIN].chat.tools.server) as ai:
        await ai.call_tool("raspbot_stop", {})
        await until(lambda: lab.moving() == {ARM, ROS})
        assert not MARKS.something
        assert not (await ai.call_tool("raspbot_drive", {"direction": "back", "cm": 1})).is_error


async def test_a_program_ends_and_starts_no_other_move(lab):
    """The program's own loop asks again and again: after the STOP nothing moves, also after
    Resume."""
    code = "for i in range(50):\n    move_joints({'shoulder_pan': 3}, relative=True)\n"
    async with Client(lab.app[BRAIN].chat.tools.server) as ai:
        running = asyncio.create_task(ai.call_tool("run_program", {"code": code}))
        await until(lambda: lab.loop.motion_active, 10)
        lab.stop(AI)
        lab.resume(AI)
        r = await asyncio.wait_for(running, 5)
        assert json.loads(r.content[0].text)["result"] == "stopped"
        assert not lab.loop.motion_active


async def test_no_ai_tool_ends_a_stop(aiohttp_client, monkeypatch):
    """A restart has no marks any more, and LeRobot Control moves the green arm."""
    done = []

    async def did(*a, **kw):
        done.append(a)
        return {"ok": True}

    monkeypatch.setattr(shutdown_api, "stop_brain", did)
    monkeypatch.setattr(training, "lerobot_start", did)
    monkeypatch.setattr(training, "lerobot_stop", did)
    registry = Registry({"so101-white": Device("so101-white", "so101")})
    app = make_app(plugins=plugins.active(registry, []))
    await aiohttp_client(app)
    async with Client(app[BRAIN].chat.tools.server) as ai:
        app[STOP_DESK].stop([AI], "")
        assert (await ai.call_tool("restart_lab_os", {})).is_error
        assert (await ai.call_tool("training_lerobot_teleop", {"on": True})).is_error
        assert not done
        assert not (await ai.call_tool("training_lerobot_teleop", {"on": False})).is_error
        app[STOP_DESK].resume([AI], "")
        assert not (await ai.call_tool("restart_lab_os", {})).is_error
        assert len(done) == 2


async def test_stop_between_two_calls_over_http(aiohttp_client):
    """As Claude Code connects."""
    app = make_app()
    await aiohttp_client(app)
    http = McpHttp(app[BRAIN].chat.tools.server, _free_port())
    serving = asyncio.create_task(http.serve())
    try:
        await until(lambda: http.uvicorn.started)
        async with Client(http.url) as ai:
            assert not (await ai.call_tool("move_joints", TURN)).is_error
            app[STOP_DESK].stop([AI], "")  # nothing moves now
            pan = app[LOOP].arm.read_joints()["shoulder_pan"]
            for _ in range(2):  # each time, not only the next call
                assert (await ai.call_tool("move_joints", TURN)).is_error
            app[STOP_DESK].resume([AI], "")
            await asyncio.sleep(0.2)
            assert app[LOOP].arm.read_joints()["shoulder_pan"] == pan  # Resume moves nothing
            assert not (await ai.call_tool("move_joints", TURN)).is_error
    finally:
        await http.shutdown()
        await asyncio.wait_for(serving, 5)


# ---------- the assistant and the AI tasks ----------


@pytest.mark.parametrize(("button", "ends"), [(ALL, True), (AI, True), (ARM, True), (CAR, False)])
async def test_which_stop_ends_an_ai_task(aiohttp_server, aiohttp_client, button, ends):
    """A task with the arm: an AI that thinks for a long time."""
    server = await aiohttp_server(scripted([call("arm_status")], [], delay=1.0))
    app, task = task_app(setup_for(server), raspbot=RaspbotDesk(FakeRaspbot(distance_mm=1000)))
    await aiohttp_client(app)
    task.start("Look", "arm", ARM)
    await asyncio.sleep(0.2)
    app[STOP_DESK].stop([button], "")
    if not ends:
        await asyncio.sleep(0.3)
        assert task.running
        return
    assert (await ended(task, within_s=0.5))["result"] == "stopped"
    with pytest.raises(TaskRefused, match=MARKS.resume_name(button)):
        task.start("Look", "arm", ARM)
    app[STOP_DESK].resume([button], "")
    await asyncio.sleep(0.2)
    assert not task.running  # Resume starts nothing again
    task.start("Look", "arm", ARM)
    await task.close()


async def test_a_stop_does_not_wait_for_a_tasks_running_tool(aiohttp_server, aiohttp_client):
    """The turn of 2026-12-08: the car went on for 4.6 s, until the turn was done."""
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    server = await aiohttp_server(
        scripted([call("raspbot_turn", direction="left", degrees=90)], [])
    )
    app, task = task_app(setup_for(server), raspbot=desk)
    await aiohttp_client(app)
    task.start("Turn", "arm", CAR)
    await until(lambda: desk.moving)
    t0 = time.monotonic()
    app[STOP_DESK].stop([AI], "")
    await until(lambda: ("stop",) in desk.bot.sent)
    assert time.monotonic() - t0 < 0.2
    assert (await ended(task, within_s=0.5))["result"] == "stopped"


@pytest.mark.parametrize("button", [ALL, AI])
async def test_the_assistant_still_answers_and_opens_a_page(brain, button):
    brain.chat.tools.full_access = lambda: True  # only then it has the robots' move tools
    brain.app[STOP_DESK].stop([button], "pi7")
    brain.script.append(("tool", "raspbot_drive", {"direction": "back", "cm": 5}))
    brain.script.append(("words", "I can't move it."))
    assert await brain.ask("drive back") == "I can't move it."
    told = [m["content"] for m in brain.seen[-1]["messages"] if m["role"] == "tool"]
    assert f"{MARKS.stop_name(button)} is on" in told[0]
    assert f"Press {MARKS.resume_name(button)} first." in told[0]
    assert not brain.drove()
    brain.script.append(("tool", "open_page", {"page": "ai"}))
    said = {"text": "open AI Control", "device": "desk", "pages": {"ai": "AI Control"}}
    r = await brain.client.post("/api/chat", json=said)
    assert '"type": "open"' in await r.text()
    # a goal: no task starts, and the assistant hears why
    assert f"Press {MARKS.resume_name(button)} first." in await brain.refused()
    brain.app[STOP_DESK].resume([button], "pi7")
    brain.goal()
    await brain.ask()
    assert (await ended(brain.task))["result"] == "done"


# ---------- the pages ----------


async def told(ws, kind="stops") -> dict:
    async with asyncio.timeout(5):
        while (msg := await ws.receive_json())["type"] != kind:
            pass
    return msg


async def test_the_pages_send_stop_and_resume_and_are_told(lab):
    async with lab.client.ws_connect("/ws?role=monitor") as ws:  # it only watches
        first = await told(ws)
        assert set(first["robots"]) == {ARM, CAR, lab.ros.name} and all(
            first["may_resume"].values()
        )
        assert not first["all"]["stopped"] and first["all"]["said"] == ""
        await ws.send_json({"type": "stop", "targets": [CAR], "device": "pi7"})
        msg = await told(ws)
        while not msg["robots"][CAR]["stopped"]:
            msg = await told(ws)
        assert msg["robots"][CAR]["said"].startswith(f"Stop {CAR} is on (pi7, ")
        assert not msg["robots"][ARM]["stopped"] and not msg["ai"]["stopped"]
        await ws.send_json({"type": "resume", "targets": [CAR], "device": "pi7"})
        await until(lambda: not MARKS.something)
    events = (await (await lab.client.get("/api/activity")).json())["events"]
    words = [e["text"] for e in events]
    assert f"Stop {CAR} pressed on pi7" in words and f"Resume {CAR} pressed on pi7" in words


async def test_every_screen_stops_and_only_one_that_may_drive_resumes(lab, monkeypatch):
    monkeypatch.setattr(srv, "is_local", lambda request: False)
    async with lab.client.ws_connect("/ws?role=monitor") as ws:
        assert not any((await told(ws))["may_resume"].values())
        await ws.send_json({"type": "stop", "targets": [ALL]})
        await until(lambda: MARKS.stopped(ALL))
        await ws.send_json({"type": "resume", "targets": [ALL]})
        await asyncio.sleep(0.2)
        assert MARKS.stopped(ALL)
        lab.app[srv.DRIVE_FROM].add("127.0.0.1")
        await ws.send_json({"type": "resume", "targets": [ALL]})
        await until(lambda: not MARKS.something)


async def test_a_stop_that_is_not_confirmed_is_said_for_its_robot(lab, monkeypatch):
    async def no_answer():
        raise OSError("no answer")

    works = lab.car.bot.stop
    monkeypatch.setattr(lab.car.bot, "stop", no_answer)
    lab.stop(ALL)
    state = lab.app[STOP_DESK].state
    await until(lambda: state()["robots"][CAR]["failed"])
    assert not state()["robots"][ARM]["failed"]
    monkeypatch.setattr(lab.car.bot, "stop", works)
    lab.stop(CAR)
    await until(lambda: not state()["robots"][CAR]["failed"])


async def test_no_robots_stop_waits_for_another(lab, monkeypatch):
    async def hangs():
        await asyncio.sleep(30)

    monkeypatch.setattr(lab.car.bot, "stop", hangs)
    async with lab.driven_by_hand():
        t0 = time.monotonic()
        lab.stop(ALL)
        await until(lambda: not lab.moving() & {ARM, ROS})
        assert time.monotonic() - t0 < 0.2
    await until(lambda: lab.app[STOP_DESK].state()["robots"][CAR]["failed"])


HAND = {"pos": [0, 1, 0], "quat": [0, 0, 0, 1], "grip": 0, "trigger": 0}


def buttons(**down) -> dict:
    hands = {h: HAND | {"buttons": {"a": down.get(h, False)}} for h in ("right", "left")}
    return {"type": "xr_input", "t": 1, "hands": hands}


async def test_a_or_x_on_arm_control_stops_the_arm_and_both_stop_all(lab):
    """The first press acts at once: it does not wait for the second."""
    async with lab.client.ws_connect("/ws") as ws:
        await ws.send_json(buttons(right=True))
        await until(lambda: MARKS.stopped(ARM))
        assert not MARKS.stopped(ALL) and not MARKS.stopped(CAR)
        count = MARKS.count(ARM)
        for _ in range(3):  # held: one press is one STOP
            await ws.send_json(buttons(right=True))
        await asyncio.sleep(0.1)
        assert MARKS.count(ARM) == count
        await ws.send_json(buttons(right=True, left=True))
        await until(lambda: MARKS.stopped(ALL))
        assert MARKS.stopped(CAR)


# ---------- the brain's answer to a STOP (issue #772) ----------


async def answer(ws) -> str:
    """The number of the next STOP that the brain says it received."""
    return (await told(ws, "stop_received"))["number"]


@pytest.mark.parametrize("button", [ALL, AI, ARM, CAR])
async def test_each_stop_gets_its_answer(lab, button):
    async with lab.client.ws_connect("/ws?role=monitor") as ws:  # it only watches
        await ws.send_json({"type": "stop", "targets": [button], "number": "n1"})
        assert await answer(ws) == "n1"
        assert MARKS.stopped(button)


async def test_a_slow_robot_does_not_delay_the_answer(lab, monkeypatch):
    async def hangs():
        await asyncio.sleep(30)

    monkeypatch.setattr(lab.car.bot, "stop", hangs)
    async with lab.client.ws_connect("/ws") as ws:
        t0 = time.monotonic()
        await ws.send_json({"type": "stop", "targets": [ALL], "number": "n1"})
        assert await answer(ws) == "n1"
        assert time.monotonic() - t0 < 0.5
        await until(lambda: lab.app[STOP_DESK].state()["robots"][CAR]["failed"])


@pytest.mark.parametrize("slow_page", [False, True])
async def test_the_answer_goes_first_and_the_stop_command_does_not_wait(
    lab, monkeypatch, slow_page
):
    """An arm's stop command can hold up the whole brain, so the answer is already on its way. A
    page that takes nothing does not hold up the stop command."""
    did, free = [], asyncio.Event()

    class Page:
        async def send_str(self, text):
            did.append(json.loads(text))
            if slow_page:
                await free.wait()

    monkeypatch.setattr(lab.app[LOOP].arm, "stop", lambda: did.append("stop command"))
    srv.handle_message(lab.app, {"type": "stop", "targets": [ARM], "number": "n1"}, Page())
    assert did == [{"type": "stop_received", "number": "n1"}, "stop command"]
    free.set()


async def test_the_same_number_counts_once_also_after_resume(lab):
    msg = {"type": "stop", "targets": [ARM], "device": "pi7", "number": "n1"}
    async with lab.client.ws_connect("/ws") as ws:
        await ws.send_json(msg)
        assert await answer(ws) == "n1" and MARKS.stopped(ARM)
        await ws.send_json({"type": "resume", "targets": [ARM]})
        await until(lambda: not MARKS.something)
    async with lab.client.ws_connect("/ws") as ws:  # the copy, on the page's new connection
        await ws.send_json(msg)
        assert await answer(ws) == "n1"  # answered again
        await asyncio.sleep(0.1)
        assert not MARKS.something
        await ws.send_json(msg | {"number": "n2"})  # another press
        assert await answer(ws) == "n2" and MARKS.stopped(ARM)


async def test_a_and_x_in_xr_input_get_an_answer(lab):
    one, both = buttons(right=True) | {"stop": "n1"}, buttons(right=True, left=True)
    both |= {"stop": "n2"}
    async with lab.client.ws_connect("/ws") as ws:
        await ws.send_json(one)
        assert await answer(ws) == "n1"
        assert MARKS.stopped(ARM) and not MARKS.stopped(ALL)
        for msg in (one, one, both):  # held: no other answer
            await ws.send_json(msg)
        assert await answer(ws) == "n2" and MARKS.stopped(ALL)
        await ws.send_json({"type": "resume", "targets": [ALL]})
        await ws.send_json({"type": "resume", "targets": [ARM]})
        await until(lambda: not MARKS.something)
    async with lab.client.ws_connect("/ws") as ws:  # a new connection, and A and X still down
        await ws.send_json({"type": "stop", "targets": [ALL], "number": "n2"})
        await ws.send_json(both)
        assert await answer(ws) == await answer(ws) == "n2"
        await asyncio.sleep(0.1)
        assert not MARKS.something
        await ws.send_json(buttons() | {"stop": ""})
        await ws.send_json(buttons(left=True) | {"stop": "n3"})  # the next press
        assert await answer(ws) == "n3" and MARKS.stopped(ARM)


@pytest.mark.skipif(NODE is None, reason="node isn't installed")
def test_a_and_x_in_the_headsets_windows():
    """The page's part, for each window: the first press at once, the second one adds Stop All."""
    js = (REPO_ROOT / "src/lab_os/web/stops-xr.js").read_text()
    code = js[js.index("export class HeadsetStops") :].replace("export ", "")
    script = f"""const ALL = "all", sent = [], pressStop = (t) => sent.push(t);
      {code}
      const hand = (handedness, pressed) => ({{ handedness, gamepad: {{
        buttons: [0, 0, 0, 0, {{ pressed }}] }} }});
      const s = new HeadsetStops(), car = ["raspbot1"];
      const step = (r, l, t) => s.step([hand("right", r), hand("left", l)], t);
      step(true, false, car); step(true, false, car);  // held: one STOP
      step(true, true, car); step(true, true, car);
      step(false, false, car); step(false, true, car);
      step(false, false, []); step(true, false, []);  // no robot window: nothing
      step(true, true, []);
      console.log(JSON.stringify(sent));"""
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [["raspbot1"], ["all"], ["raspbot1"], ["all"]]


# ---------- the buttons on the pages, in a browser ----------

BUTTONS = """() => [...document.querySelectorAll('button')]
  .filter((b) => b.offsetWidth && /^(Stop|Resume) /i.test(b.innerText.trim()))
  .map((b) => b.innerText.replace(/\\s+/g, ' ').replace(/ ?\\(.*$/, '').trim().toLowerCase())"""


@pytest.mark.parametrize(
    ("path", "own"),
    [
        ("/raspbot", CAR),
        ("/monitor/raspbot", CAR),
        ("/ros2", ROS),
        ("/arm-control", ARM),
        ("/monitor/so101", ""),  # no SO-101 here
        ("/ai", "AI"),
        ("/remote", ""),
        ("/settings", ""),
    ],
)
async def test_each_page_has_stop_all_and_its_own_stop_with_resume(aiohttp_server, path, own):
    on = plugins.active(Registry({ARM: Device(ARM, "fake")}), ["raspbot", "ros2", "so101"])
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    app = make_app(robots={"raspbot": desk}, plugins=on)
    server = await aiohttp_server(app)
    own = app[ROS2].name if own == ROS else own
    p, browser = await launch("--enable-unsafe-swiftshader")
    try:
        page = await browser.new_page(viewport={"width": 1000, "height": 640})
        await page.goto(f"http://127.0.0.1:{server.port}{path}", wait_until="domcontentloaded")

        async def shows(*words):
            async with asyncio.timeout(20):
                while not {w.lower() for w in words} <= set(await page.evaluate(BUTTONS)):
                    await asyncio.sleep(0.1)

        await shows("Stop All", *([f"Stop {own}"] if own else []))
        assert not [b for b in await page.evaluate(BUTTONS) if b.startswith("resume")]
        app[STOP_DESK].stop([ALL], "pi7")
        await shows("Resume All", *([f"Resume {own}"] if own else []))
        app[STOP_DESK].resume([ALL], "pi7")
        await page.wait_for_function(
            f"() => !({BUTTONS})().some((b) => b.startsWith('resume'))", timeout=20_000
        )
        if own:  # one press, no dialog
            app[STOP_DESK].stop([AI if own == "AI" else own], "pi7")
            await shows(f"Resume {own}")
            assert "resume all" not in await page.evaluate(BUTTONS)
            await page.get_by_role("button", name=f"Resume {own}").first.click()
            await until(lambda: not MARKS.something, 10)
    finally:
        await browser.close()
        await p.stop()


async def test_one_button_stops_both_arms_and_the_keyboard_stops_the_pages_robot(aiohttp_server):
    inputs = InputState()
    loops = []
    for name in ("arm-1", "arm-2"):
        arm = FakeArm(name=name)
        arm.connect()
        loops.append(TeleopLoop(arm=arm, inputs=inputs))
    loops[0].left, loops[1].is_left = loops[1], True
    on = plugins.active(Registry({}), ["raspbot"])
    app = create_brain_app(loops[0], VENUE, internet=None, plugins=on)
    server = await aiohttp_server(app)
    p, browser = await launch("--enable-unsafe-swiftshader")
    try:
        page = await browser.new_page(viewport={"width": 1000, "height": 640})
        await page.goto(f"http://127.0.0.1:{server.port}/arm-control")
        await page.wait_for_function(
            "() => document.querySelector('#stop').innerText.toLowerCase().includes('both arms')",
            timeout=20_000,
        )
        await page.click("#stop")
        await until(lambda: MARKS.own_mark("arm-1") and MARKS.own_mark("arm-2"), 5)
        assert not MARKS.stopped(ALL) and not MARKS.stopped(app[RASPBOT].name)
        await page.goto(f"http://127.0.0.1:{server.port}/raspbot")
        await page.wait_for_function(
            "() => !document.querySelector('#stop').hidden", timeout=20_000
        )
        await page.keyboard.press("Space")
        await until(lambda: MARKS.own_mark(app[RASPBOT].name), 5)
        assert not MARKS.stopped(ALL)
    finally:
        await browser.close()
        await p.stop()


async def test_the_task_desk_and_the_car_use_the_same_marks():
    """One place keeps them: no second list of STOPs beside it."""
    app = make_app()
    app[STOP_DESK].stop([AI], "")
    assert app[AI_TASK] is not None and app[RASPBOT].stops == MARKS.count(app[RASPBOT].name)
