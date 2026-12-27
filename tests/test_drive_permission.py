"""Issue #624: who may drive, for pages that are open already. A real arm plugged in after the
start, May drive taken away in the Command Center, and the venue's motion rule on the pages."""

import asyncio
import dataclasses

import pytest
from robots_of import the_ros2
from test_hub_server import VENUE, _app_with_a_new_arm, make_app  # same folder
from test_ros2_plugin import brain as ros2_brain
from test_ros2_plugin import until
from test_teleop_server import FRAME, next_of

from lab_os.devices import Device, Registry
from lab_os.hub.new_arms import take_new_arms
from lab_os.hub.server import BRAIN
from lab_os.plugins.base import NO_MOTION
from lab_os.plugins.raspbot import page as raspbot_page
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.stops import ALL, MARKS
from lab_os.teleop import server as srv

HERE = "127.0.0.1"  # the test client's address: "another screen" once is_local says no
JOG = {"type": "joint_input", "t": 1, "rates": {"shoulder_pan": 1.0}}


class RealRaspbot(FakeRaspbot):
    """A software car that counts as a real one, so May drive applies to it."""

    is_fake = False


@pytest.fixture(autouse=True)
def another_screen(monkeypatch):
    for module in (srv, raspbot_page):
        monkeypatch.setattr(module, "is_local", lambda request: False)
    monkeypatch.setattr("lab_os.hub.new_arms.EVERY_S", 3600)


async def may_drive(client, allowed: bool) -> None:
    body = {"addresses": [HERE], "allowed": allowed}
    assert (await (await client.post("/api/command-center/drive", json=body)).json())["ok"]


async def message_with(ws, **want) -> dict:
    """The next message with these values."""
    async with asyncio.timeout(3):
        while True:
            m = await ws.receive_json()
            if all(m.get(k) == v for k, v in want.items()):
                return m


def no_motion(app) -> None:
    app[BRAIN].venue = dataclasses.replace(app[BRAIN].venue, motion_allowed=False)


# ---------- 1. a real arm plugged in after the start ----------


async def test_open_pages_become_view_only_when_a_real_arm_comes(aiohttp_client):
    app, _, _ = _app_with_a_new_arm()
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws")
    await message_with(ws, type="status", may_drive=True)  # the fake arm: every screen
    assert await take_new_arms(app)
    assert "view only" in (await next_of(ws, "error"))["message"]
    s = await message_with(ws, type="status", may_drive=False)
    assert s["address"] == HERE and s["arm"]["name"] == "so101-white"
    loop = app[srv.ARMS].right
    await ws.send_json(JOG)
    await ws.send_json({"type": "stop"})  # STOP still works, and comes after the input
    await until(lambda: MARKS.stopped(loop.arm.name))
    assert app[srv.CONTROL]["ws"] is None and loop.inputs.latest is None
    late = await client.ws_connect("/ws")  # a page that opens later too
    assert "view only" in (await next_of(late, "error"))["message"]
    await ws.close()
    await late.close()


async def test_a_listed_screen_drives_the_arm_that_came_later(aiohttp_client):
    app, _, _ = _app_with_a_new_arm(drive_from=frozenset({HERE}))
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws")
    await message_with(ws, type="status", may_drive=True)
    assert await take_new_arms(app)
    await ws.send_json(FRAME)
    await until(lambda: app[srv.CONTROL]["ws"] is not None)
    await ws.close()


# ---------- 2. May drive taken away ----------


async def test_arm_control_loses_may_drive_while_it_drives(aiohttp_client):
    app = make_app(local_control_only=True, drive_from=frozenset({HERE}))
    client = await aiohttp_client(app)
    loop = app[srv.ARMS].right
    loop.stale_after = 60  # the freeze below is May drive's, not the missing input's
    ws = await client.ws_connect("/ws")
    await ws.send_json(JOG | {"rates": {}})  # nothing held, then a key: the arm moves
    await until(lambda: loop.input_kind == "joints" and not loop.jog.needs_release)
    await ws.send_json(JOG)
    await until(lambda: loop.last_command is not None)
    assert not loop.frozen
    await may_drive(client, False)
    assert app[srv.CONTROL]["ws"] is None
    await until(lambda: loop.frozen)
    s = await message_with(ws, type="status", may_drive=False)
    assert s["address"] == HERE and s["control"] == "free"
    last = loop.last_command
    await ws.send_json(JOG)
    await ws.send_json({"type": "stop"})
    await until(lambda: MARKS.stopped(loop.arm.name))
    assert app[srv.CONTROL]["ws"] is None and loop.last_command is last

    await ws.send_json({"type": "resume", "targets": ["all"]})  # a screen that may not drive cannot
    await asyncio.sleep(0.05)
    assert MARKS.stopped(loop.arm.name)
    app[srv.STOP_DESK].resume([ALL], "")
    await may_drive(client, True)  # given back: at once, but a held key does not move the arm
    await message_with(ws, type="status", may_drive=True)
    await ws.send_json(JOG)
    await until(lambda: app[srv.CONTROL]["ws"] is not None)
    await asyncio.sleep(0.1)
    assert loop.last_command is last and loop.jog.needs_release
    await ws.close()


async def test_raspbot_control_loses_may_drive_while_it_drives(aiohttp_client):
    desk = RaspbotDesk(RealRaspbot())
    app = make_app(robots={"raspbot": [desk]}, drive_from=frozenset({HERE}))
    client = await aiohttp_client(app)
    desk.INPUT_TIMEOUT_S = 60  # the stop below is May drive's, not the missing input's
    async with client.ws_connect("/ws/raspbot") as ws:
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: desk.moving == "forward")
        await may_drive(client, False)
        assert desk.driver is None and desk.bot.last == ("stop",)
        assert (await message_with(ws, may_drive=False))["address"] == HERE
        await ws.send_json({"type": "drive", "dir": "forward"})
        await ws.send_json({"type": "look", "pan": 20, "tilt": 0})
        assert (await message_with(ws, type="error"))["message"] == "View only."
        app[srv.STOP_DESK].stop([desk.name], "")
        await until(lambda: desk.stops)
        assert desk.bot.last == ("stop",) and desk.bot.looked == (0, 0)
        await may_drive(client, True)
        app[srv.STOP_DESK].resume([desk.name], "")
        await ws.send_json({"type": "drive", "dir": "forward"})  # still held: not yet
        assert "Let go" in (await message_with(ws, type="error"))["message"]
        await ws.send_json({"type": "release"})
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: desk.moving == "forward")


async def test_another_pages_drive_goes_on(aiohttp_client):
    """Only the screen that lost May drive stops: another page keeps the car."""
    desk = RaspbotDesk(RealRaspbot())
    app = make_app(robots={"raspbot": [desk]}, drive_from=frozenset({HERE}))
    client = await aiohttp_client(app)
    async with client.ws_connect("/ws/raspbot") as ws:
        await ws.receive_json()
        owner = object()
        assert await desk.press(owner, "forward") == ""
        await may_drive(client, False)
        assert desk.driver is owner


@pytest.fixture
async def ros2(aiohttp_client):
    app = ros2_brain(Registry({"fake-arm": Device("fake-arm", "fake")}), ["ros2"])
    client = await aiohttp_client(app)
    desk = the_ros2(app)
    await until(lambda: desk.robot.connected)
    desk.robot.is_fake = False  # counts as a real one
    app[srv.DRIVE_FROM].add(HERE)
    return client, desk


async def test_ros2_control_loses_may_drive_while_it_drives(ros2):
    client, desk = ros2
    desk.robot.stop_check = "ok"
    desk.INPUT_TIMEOUT_S = 60
    fake = the_ros2(client.app).fake_bridge
    async with client.ws_connect("/ws/ros2") as ws:
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: desk.moving == "forward")
        await may_drive(client, False)
        assert desk.driver is None and desk.moving == ""
        await until(lambda: fake.commands[-1] == (0.0, 0.0))
        assert (await message_with(ws, may_drive=False))["page_address"] == HERE
        await ws.send_json({"type": "drive", "dir": "forward"})
        assert (await message_with(ws, type="error"))["message"] == "View only."


async def test_ros2_stop_check_ends_when_its_page_loses_may_drive(ros2):
    """The stop check moves the robot too, before the page has control."""
    client, desk = ros2
    fake = the_ros2(client.app).fake_bridge
    async with client.ws_connect("/ws/ros2") as ws:
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: fake.commands and fake.commands[-1] != (0.0, 0.0))
        await may_drive(client, False)
        await until(lambda: desk._check.done() and fake.commands[-1] == (0.0, 0.0))
        assert desk._check.cancelled() and desk.robot.stop_check == ""


# ---------- 3. the venue's motion rule ----------


async def test_arm_control_refuses_when_the_venue_permits_no_motion(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    loop = app[srv.ARMS].right
    ws = await client.ws_connect("/ws")
    await ws.send_json(JOG)
    await until(lambda: app[srv.CONTROL]["ws"] is not None)
    no_motion(app)  # while it drives
    await ws.send_json(JOG)
    assert (await next_of(ws, "error"))["message"] == NO_MOTION
    assert app[srv.CONTROL]["ws"] is None and not loop.inputs.connected
    assert (await message_with(ws, type="status", motion_allowed=False))["may_drive"]
    await ws.send_json({"type": "stop"})
    await until(lambda: MARKS.stopped(loop.arm.name))
    await ws.close()


async def test_raspbot_control_refuses_when_the_venue_permits_no_motion(aiohttp_client):
    desk = RaspbotDesk(FakeRaspbot())
    app = make_app(robots={"raspbot": [desk]})
    client = await aiohttp_client(app)
    async with client.ws_connect("/ws/raspbot") as ws:
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: desk.moving == "forward")
        no_motion(app)
        for move in ({"type": "drive", "dir": "forward"}, {"type": "look", "pan": 9, "tilt": 0}):
            await ws.send_json(move)
            assert (await message_with(ws, type="error"))["message"] == NO_MOTION
        assert desk.driver is None and desk.bot.last == ("stop",) and desk.bot.looked == (0, 0)


async def test_ros2_control_refuses_when_the_venue_permits_no_motion(ros2):
    client, desk = ros2
    no_motion(client.app)
    async with client.ws_connect("/ws/ros2") as ws:
        await ws.send_json({"type": "drive", "dir": "forward"})
        assert (await message_with(ws, type="error"))["message"] == NO_MOTION
        assert desk.driver is None and desk._check is None  # not even the stop check's pulse


async def test_the_training_pages_programs_refuse_too(aiohttp_client, monkeypatch):
    from lab_os import lerobot_teleop, trained_policy
    from lab_os.green import Check
    from lab_os.plugins.so101 import training

    started = []
    for module in (lerobot_teleop, trained_policy):
        monkeypatch.setattr(module, "check", lambda **kw: (Check([(True, "fine")]), None))
        monkeypatch.setattr(module.RUNNER, "start", lambda plan: started.append(plan) or "started")
    monkeypatch.setattr(training, "is_local", lambda request: True)
    client = await aiohttp_client(make_app(venue=dataclasses.replace(VENUE, motion_allowed=False)))
    for path in ("/api/lerobot-teleop/start", "/api/trained-policy/start"):
        said = (await (await client.post(path)).json())["said"]
        assert said == f"Not started. {NO_MOTION}"
    assert not started
