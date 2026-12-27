"""Issue #478: the ROS 2 robot plug-in, through a fake rosbridge with recorded messages.

The brain's rosbridge client talks to `lab_os.plugins.ros2.fake.FakeRosbridge` over a real
WebSocket. The fake driver stops when the commands stop (a cmd_vel timeout), or not
(`timeout_s=None`): then the stop check refuses to drive."""

import asyncio
import time

import pytest
from robots_of import the_ros2

from lab_os import plugins
from lab_os.devices import Device, Registry, load_registry
from lab_os.hub.app_state import ROBOT_TOOLS
from lab_os.hub.server import BRAIN, create_brain_app
from lab_os.motion_rules import load_rules
from lab_os.plugins.ros2.driver import FAKE_SETTINGS, Ros2Desk, Ros2Robot, Settings
from lab_os.plugins.ros2.fake import FakeRosbridge
from lab_os.plugins.ros2.page import ROS2
from lab_os.plugins.ros2.tools import Ros2Tools
from lab_os.robots.fake import FakeArm
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.teleop.server import ROBOT_PLUGINS
from lab_os.tools.calllog import CallLog


async def until(check, timeout=3.0):
    end = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < end, "timed out"
        await asyncio.sleep(0.02)


@pytest.fixture
async def robot_and_fake(request):
    settings, timeout_s = getattr(request, "param", (FAKE_SETTINGS, 0.3))
    fake = FakeRosbridge(settings, timeout_s=timeout_s)
    url = await fake.start()
    robot = Ros2Robot("bot1", url, settings)
    task = asyncio.create_task(robot.run())
    await until(lambda: robot.connected)
    yield robot, fake
    task.cancel()
    await robot.bridge.close()
    await fake.close()


def test_settings_come_from_devices_yaml():
    reg = load_registry()
    dev = reg.devices["raspbot1-ros"]
    s = Settings.from_pairs(dev.ros2)
    assert dev.kind == "ros2" and dev.port == 9090
    assert s.cmd_vel == "/cmd_vel" and s.urdf_url == "/models/raspbot/Raspbot-V2.urdf"
    assert s.cmd_vel_timeout_s == 0  # not checked in the lab yet: the page refuses to drive
    with pytest.raises(ValueError, match="unknown ros2 settings"):
        Settings.from_pairs((("cmdvel", "/x"),))
    with pytest.raises(ValueError, match="models/"):
        Settings.from_pairs((("urdf", "../secret.urdf"),))
    with pytest.raises(ValueError, match="0 or more"):
        Settings.from_pairs((("max_linear", "-1"),))


async def test_the_readings_come_through_rosbridge(robot_and_fake):
    robot, fake = robot_and_fake
    await until(lambda: robot.distance_mm is not None and robot.camera and robot.battery)
    assert robot.distance_mm == 800 and robot.battery == pytest.approx(7.9)
    assert (await robot.snapshot())[:2] == b"\xff\xd8"
    assert fake.advertised == {"/cmd_vel": "geometry_msgs/msg/Twist"}


async def test_a_held_button_drives_and_the_freeze_sends_a_zero(robot_and_fake):
    robot, fake = robot_and_fake
    desk = Ros2Desk(robot, speed=0.5)
    page = object()
    # the first press runs the stop check (a slow pulse, then no command)
    assert (await desk.press(page, "forward")).startswith("Checking")
    await until(lambda: desk.status()["stop_check"] == "ok", 4)
    await until(lambda: fake.commands[-1] == (0.0, 0.0))  # the check ends with a zero
    assert await desk.press(page, "forward") == ""
    await until(lambda: fake.commands[-1] == (pytest.approx(0.1), 0.0))
    assert desk.driver is page and desk.status(page)["control"] == "you"
    assert await desk.press(object(), "back") == "Another page has control."
    # the input stops: the brain's freeze sends a zero velocity
    await asyncio.sleep(desk.INPUT_TIMEOUT_S + 0.05)
    await desk.tick()
    await until(lambda: fake.commands[-1] == (0.0, 0.0))
    assert desk.moving == ""


async def test_stop_sends_a_zero_at_once_and_the_page_must_let_go(robot_and_fake):
    robot, fake = robot_and_fake
    robot.stop_check = "ok"
    desk = Ros2Desk(robot)
    page = object()
    assert await desk.press(page, "left") == ""
    await until(lambda: fake.commands and fake.commands[-1][1] > 0)
    await desk.stop("test")
    await until(lambda: fake.commands[-1] == (0.0, 0.0), 0.5)
    assert desk.stops == 1
    assert "Let go" in await desk.press(page, "left")
    await desk.release(page)
    assert await desk.press(page, "left") == ""


async def test_stop_during_the_stop_check_ends_an_ai_drive(robot_and_fake):
    """Issue #625: the AI's drive waits for the stop check; after STOP, no new check starts."""
    robot, fake = robot_and_fake
    desk = Ros2Desk(robot)
    tools = Ros2Tools(desk, CallLog(), lambda: True)
    task = asyncio.create_task(tools.call("drive", direction="forward", seconds=0.2))
    await until(lambda: any(c != (0.0, 0.0) for c in fake.commands))  # the check's slow pulse
    await desk.stop("a page")
    assert (await asyncio.wait_for(task, 1))["result"] == "stopped"
    await until(lambda: fake.commands[-1] == (0.0, 0.0), 0.5)
    sent = len(fake.commands)
    await asyncio.sleep(0.3)
    assert all(c == (0.0, 0.0) for c in fake.commands[sent:])


def pulsing(fake):
    """The stop check's slow pulse moves the fake robot now."""
    return bool(fake.commands) and fake.commands[-1] != (0.0, 0.0)


async def stays_still(fake, seconds=0.5):
    """The fake robot got a zero velocity, and no other velocity comes after it."""
    await until(lambda: fake.commands[-1] == (0.0, 0.0))
    sent = len(fake.commands)
    await asyncio.sleep(seconds)
    assert all(c == (0.0, 0.0) for c in fake.commands[sent:])


# The fake driver never stops by itself here: only the brain's zero velocity stops it.
@pytest.mark.parametrize("robot_and_fake", [(FAKE_SETTINGS, None)], indirect=True)
async def test_letting_go_cancels_the_stop_check(robot_and_fake):
    """Issue #629: the page is not the driver yet, but its press moves the robot."""
    robot, fake = robot_and_fake
    desk = Ros2Desk(robot)
    page = object()
    await desk.press(page, "forward")
    await until(lambda: pulsing(fake))
    await desk.release(object())  # another page lets go: the check goes on
    assert desk.status()["stop_check"] == "checking"
    await desk.release(page)
    await stays_still(fake)
    assert fake.velocity == (0.0, 0.0)
    assert desk._check.cancelled() and desk.status()["stop_check"] == "not_yet"
    # the next press checks again
    assert (await desk.press(page, "forward")).startswith("Checking")
    await until(lambda: pulsing(fake))
    await desk.release(page)


async def test_after_stop_in_the_stop_check_the_page_must_let_go(robot_and_fake):
    """Issue #629: the held button sends again every 100 ms; it starts no new check after STOP."""
    robot, fake = robot_and_fake
    desk = Ros2Desk(robot)
    page = object()
    await desk.press(page, "forward")
    await until(lambda: pulsing(fake))
    await desk.stop("another page")
    check = desk._check
    for _ in range(3):
        assert "Let go" in await desk.press(page, "forward")
        await asyncio.sleep(0.05)
    await stays_still(fake, 0.2)
    assert desk._check is check and check.cancelled()
    await desk.release(page)
    assert (await desk.press(page, "forward")).startswith("Checking")
    await until(lambda: desk.status()["stop_check"] == "ok", 4)
    # STOP after the check's end, before the held button's next message: it does not drive
    assert desk.driver is None
    await desk.stop("another page")
    assert "Let go" in await desk.press(page, "forward")
    await desk.release(page)
    assert await desk.press(page, "forward") == ""


@pytest.mark.parametrize("robot_and_fake", [(FAKE_SETTINGS, None)], indirect=True)
async def test_a_driver_that_does_not_stop_is_refused(robot_and_fake):
    robot, fake = robot_and_fake
    desk = Ros2Desk(robot)
    page = object()
    await desk.press(page, "forward")
    await until(lambda: desk.status()["stop_check"] == "failed", 5)
    assert "did not stop when the commands stopped" in robot.stop_check
    assert desk.status()["stop_check"] == "failed"
    assert "did not stop" in await desk.press(page, "forward")
    await until(lambda: fake.commands[-1] == (0.0, 0.0))  # the check sent a zero at its end


NO_ODOM = Settings(cmd_vel="/cmd_vel", range="/ultrasonic")


@pytest.mark.parametrize("robot_and_fake", [(NO_ODOM, 0.3)], indirect=True)
async def test_without_odom_only_a_checked_timeout_lets_it_drive(robot_and_fake):
    robot, fake = robot_and_fake
    desk = Ros2Desk(robot)
    page = object()
    await desk.press(page, "forward")
    await until(lambda: robot.stop_check != "")
    assert "does not know if bot1 stops" in robot.stop_check
    assert not fake.commands or set(fake.commands) == {(0.0, 0.0)}  # nothing moved
    robot.settings = Settings(cmd_vel="/cmd_vel", cmd_vel_timeout_s=0.5)  # the lab checked it
    robot.stop_check = ""
    await desk.press(page, "forward")
    await until(lambda: robot.stop_check == "ok")
    assert await desk.press(page, "forward") == ""


async def test_a_lost_connection_checks_again(robot_and_fake):
    robot, fake = robot_and_fake
    robot.stop_check = "ok"
    assert robot.connected
    await fake.unplug(True)
    await until(lambda: not robot.connected)
    assert robot.stop_check == ""
    desk = Ros2Desk(robot)
    assert desk.status()["message"]


def brain(registry, fakes=()):
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState())
    return create_brain_app(
        loop, load_rules(), internet=None, plugins=plugins.active(registry, fakes)
    )


async def test_fake_ros2_on_the_hub_with_its_page_tools_and_card(aiohttp_client):
    client = await aiohttp_client(
        brain(Registry({"fake-arm": Device("fake-arm", "fake")}), ["ros2"])
    )
    desk = the_ros2(client.app)
    await until(lambda: desk.robot.connected)
    hub = await (await client.get("/api/hub")).json()
    assert "/ros2" in {p["path"] for p in hub["pages"]}
    assert "ROS 2 Control" in await (await client.get("/ros2")).text()
    assert (await client.get("/plugins/ros2/model.js")).status == 200
    tools = {t.name for t in await client.app[BRAIN].chat.tools.server.list_tools()}
    assert {"ros2_status", "ros2_camera", "ros2_drive", "ros2_stop"} <= tools
    diag = await (await client.get("/api/diagnostics")).json()
    card = next(d for d in diag["devices"] if d["name"] == desk.name)
    assert card["panel"]["ros2"]["stop_check"] == "not_yet"
    # the live device list and the Cameras page show only a real robot (as the Raspbot's)
    from lab_os.plugins.ros2 import brain as hooks

    assert hooks.live(client.app, Registry()) == [] and hooks.cameras(client.app) == []
    desk.robot.is_fake = False
    try:
        assert hooks.live(client.app, Registry())[0]["model"] == "ros2"
        assert hooks.cameras(client.app)[0]["stream"] == f"/api/ros2/camera.mjpg?robot={desk.name}"
    finally:
        desk.robot.is_fake = True
    status = await (await client.get("/api/ros2/status")).json()
    assert status["urdf"] == "/models/raspbot/Raspbot-V2.urdf"

    # the page drives: the stop check first, then the commands; closing the page sends a zero
    async with client.ws_connect("/ws/ros2") as ws:
        assert (await ws.receive_json())["type"] == "ros2_status"
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: desk.robot.stop_check == "ok", 4)
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: desk.moving == "forward")
    await until(lambda: desk.moving == "" and desk.driver is None)

    # the AI drives through the same desk, and the shared STOP reaches it
    ai = next(t for t in client.app[ROBOT_TOOLS] if t.name == desk.name)
    assert sorted(ai.ai_tools()) == ["ros2_camera", "ros2_drive", "ros2_status"]
    out = await ai.call("drive", direction="forward", seconds=0.2)
    assert out["result"] == "done" and desk.driver is None
    await plugins.stop_every_robot(client.app, client.app[ROBOT_PLUGINS])
    assert desk.stops == 1


@pytest.mark.parametrize("how", ["release", "close"])
async def test_the_page_cancels_its_stop_check(aiohttp_client, how):
    """Issue #629, through the page's WebSocket: letting go or closing the page."""
    client = await aiohttp_client(
        brain(Registry({"fake-arm": Device("fake-arm", "fake")}), ["ros2"])
    )
    desk, fake = the_ros2(client.app), the_ros2(client.app).fake_bridge
    fake.timeout_s = None  # only the brain's zero velocity stops the robot
    await until(lambda: desk.robot.connected)
    async with client.ws_connect("/ws/ros2") as ws:
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: pulsing(fake))
        if how == "release":
            await ws.send_json({"type": "release"})
            await stays_still(fake)
            assert desk._check.cancelled()
    await stays_still(fake)
    assert desk._check.cancelled() and desk.robot.stop_check == ""


def test_its_startup_summary_line_and_log_tag(monkeypatch):
    """Issue #604: the ROS2 tag and the ROS 2 line of the startup summary."""
    from lab_os import config, logparts
    from lab_os.plugins.ros2.driver import _summary

    assert logparts.tag_of("lab_os.plugins.ros2.rosbridge") == "ROS2"
    assert _summary(logparts.Start(app={})) == []  # the plug-in is off
    real = Ros2Desk(Ros2Robot("robot1", "ws://robot1:9090", FAKE_SETTINGS))
    (line,) = _summary(logparts.Start(app={ROS2: {"robot1": real}}))
    assert line == logparts.Line("ok", "ROS 2", "robot1 at ws://robot1:9090")
    fake = Ros2Desk(Ros2Robot("fake-ros2", "", FAKE_SETTINGS, fake=True))
    assert _summary(logparts.Start(app={ROS2: {"fake-ros2": fake}}))[0].mark == "off"
    monkeypatch.setattr(config, "simulating", lambda: True)
    assert (
        _summary(logparts.Start(app={ROS2: {"fake-ros2": fake}}))[0].text == "fake-ros2 (simulated)"
    )
