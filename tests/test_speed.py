"""Issue #776: one speed system for every robot. Each robot has a Speed and its own Max Speed, and
one Master Max Speed limits them all. On fake robots."""

import asyncio
import json
import shutil
import subprocess

import pytest
from test_hub_server import SRC, make_app
from test_robot_tools import FAST

from lab_os import config, permissions, plugins
from lab_os.asker import for_task_robot
from lab_os.devices import Device, Registry
from lab_os.hub.server import BRAIN, SPEED_DESK, TOOLS
from lab_os.hub.settings_api import change_setting, switch_venue
from lab_os.kinematics import so101_kinematics
from lab_os.plugins.base import RobotPlugin
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.ros2.driver import FAKE_SETTINGS, Ros2Desk, Ros2Robot
from lab_os.robots.fake import FakeArm
from lab_os.speeds import FILE, LIMITS
from lab_os.teleop import server as teleop
from lab_os.teleop.loop import InputState, Motion, TeleopLoop
from lab_os.teleop.mapping import ClutchMapper
from lab_os.teleop.messages import parse_joint_frame
from lab_os.teleop.server import ARMS
from lab_os.tools.mcp_server import LabServer
from lab_os.tools.robot import RobotTools
from lab_os.venues import Venue

DT = 0.02


def arm_loop(name: str = "arm-1", **kw) -> TeleopLoop:
    arm = FakeArm(name=name)
    arm.connect()
    mapper = ClutchMapper(kinematics=so101_kinematics())
    return TeleopLoop(arm=arm, inputs=InputState(), mapper=mapper, follow_deg_per_s=180.0, **kw)


def lab_app(**kw):
    """The hub with the fake arm and the fake car."""
    return make_app(robots={"raspbot": [RaspbotDesk(FakeRaspbot(distance_mm=1000))]}, **kw)


def server_of(app) -> LabServer:
    return app[BRAIN].chat.tools.server


async def ai_sets(app, robot: str, percent: float) -> dict:
    out = await server_of(app).call_tool("set_max_speed", {"robot": robot, "percent": percent})
    return json.loads(out.content[0].text)


# ---- the limits ----


def test_a_robots_limit_is_the_lower_one_and_not_the_product():
    LIMITS.set_master(0.3)
    LIMITS.set_max("so101-white", 0.8)
    LIMITS.set_max("raspbot1", 0.2)
    assert LIMITS.limit("so101-white") == 0.3 and LIMITS.limit("raspbot1") == 0.2
    assert LIMITS.own("so101-white") == 0.8 and LIMITS.limit("nobody-changed-it") == 0.3
    LIMITS.set_master(1.0)  # each robot has its own value again
    assert (LIMITS.limit("so101-white"), LIMITS.limit("raspbot1")) == (0.8, 0.2)
    assert LIMITS.limit("nobody-changed-it") == 1.0


def test_a_limit_is_a_number_from_1_to_100_percent():
    assert LIMITS.set_max("r", 7) == 1.0 and LIMITS.set_max("r", -1) == 0.01
    for bad in (float("nan"), float("inf"), "x", None, True):
        with pytest.raises((ValueError, TypeError)):
            LIMITS.set_max("r", bad)
    assert LIMITS.own("r") == 0.01


def test_a_restart_keeps_the_values_and_each_venue_has_its_own():
    (config.local_dir() / "place.yaml").write_text("master_max_speed: 90\n")
    LIMITS.load("lab")
    LIMITS.set_max("so101-white", 0.355)
    LIMITS.use_venue("visit-day")
    assert LIMITS.own("so101-white") == 1.0
    LIMITS.set_max("so101-white", 0.1)
    LIMITS.__init__()
    LIMITS.load("lab")
    assert LIMITS.own("so101-white") == 0.355 and LIMITS.master == 0.9
    LIMITS.use_venue("visit-day")
    assert LIMITS.own("so101-white") == 0.1


def test_a_wrong_value_in_the_file_is_named_and_no_limit_goes_away():
    for bad in ("max_speed: {lab: {r: fast}}", "max_speed: {lab: 3}", "max_speed: 3", "{"):
        (config.local_dir() / FILE).write_text(bad)
        with pytest.raises(config.ConfigError):
            LIMITS.load("lab")
    (config.local_dir() / FILE).unlink()
    (config.local_dir() / "place.yaml").write_text("master_max_speed: slow\n")
    with pytest.raises(config.ConfigError, match="master_max_speed"):
        LIMITS.load("lab")


def test_a_limit_that_cannot_be_saved_is_still_valid(monkeypatch, tmp_path):
    (tmp_path / "file").write_text("")
    LIMITS.load("lab")
    monkeypatch.setattr(config, "local_dir", lambda: tmp_path / "file")
    desk = RaspbotDesk(FakeRaspbot())
    assert LIMITS.set_max(desk.name, 0.2) == 0.2 and desk.speed == 0.2


# ---- every robot ----


def every_robot() -> list:
    ros2 = Ros2Desk(Ros2Robot("bot1", "ws://bot1:9090", FAKE_SETTINGS))
    return [arm_loop(), RaspbotDesk(FakeRaspbot(name="car1")), ros2]


def speed_of(robot) -> float:
    return robot.speed_scale if isinstance(robot, TeleopLoop) else robot.speed


def name_of(robot) -> str:
    return robot.arm.name if isinstance(robot, TeleopLoop) else robot.name


def test_a_lower_limit_takes_speed_down_and_a_higher_one_leaves_it():
    robots = every_robot()
    for r in robots:
        assert speed_of(r) == 0.5  # as before, and the limit is 100 %
        r.set_speed(0.9)
        assert speed_of(r) == 0.9
        LIMITS.set_max(name_of(r), 0.6)
        assert speed_of(r) == 0.6
        LIMITS.set_max(name_of(r), 0.8)
        assert speed_of(r) == 0.6
        r.set_speed(1.0)
        assert speed_of(r) == 0.8
    LIMITS.set_master(0.2)  # every robot at once
    assert [speed_of(r) for r in robots] == [0.2] * 3
    LIMITS.set_master(1.0)
    assert [speed_of(r) for r in robots] == [0.2] * 3
    for r in robots:
        r.set_speed(1.0)
        assert speed_of(r) == 0.8  # its own value again


def test_the_slider_keeps_its_lowest_value():
    arm, car, ros2 = every_robot()
    for r, lowest in ((arm, 0.05), (car, 0.0), (ros2, 0.0)):
        r.set_speed(0)
        assert speed_of(r) == lowest
        with pytest.raises(ValueError):
            r.set_speed(float("nan"))
    LIMITS.set_max("arm-1", 0.01)  # a limit under the slider's lowest value wins
    arm.set_speed(1.0)
    assert arm.speed_scale == 0.01


def jogged(loop: TeleopLoop, seconds: float = 0.2) -> float:
    """How far a held key turns the joint."""
    before = loop.arm.read_joints()["shoulder_pan"]
    now = 10.0
    for _ in range(round(seconds / DT)):
        now += DT
        frame = parse_joint_frame({"type": "joint_input", "t": 1, "rates": {"shoulder_pan": 1}})
        loop.inputs.update(frame, now=now)
        loop.step(now, DT)
    return loop.arm.read_joints()["shoulder_pan"] - before


def test_what_100_percent_means_for_an_arm():
    loop = arm_loop()
    loop.jog.needs_release = False
    loop.set_speed(1.0)
    assert jogged(loop) == pytest.approx(60 * 0.2)  # keys: 60°/s
    loop.set_speed(0.5)
    assert jogged(loop) == pytest.approx(30 * 0.2)
    assert (loop.relative_cap(), loop.one_to_one_cap()) == (90, 180)  # 50 % is 90°/s
    LIMITS.set_max("arm-1", 0.5)
    assert (loop.relative_cap(), loop.one_to_one_cap()) == (90, 90)  # 1:1 follows the limit
    loop.use_one_to_one(False)
    assert loop.relative_cap() is None and loop.modes() == ["relative"]


def test_an_ai_move_slows_down_when_the_limit_goes_down():
    loop = arm_loop()
    loop.set_speed(1.0)
    loop.start_motion(Motion(path=[{"shoulder_pan": 60.0}], deg_per_s=60))

    def turned() -> float:
        before = loop.arm.read_joints()["shoulder_pan"]
        loop.step(0.0, DT)
        return loop.arm.read_joints()["shoulder_pan"] - before

    assert turned() == pytest.approx(60 * DT)
    LIMITS.set_master(0.5)
    assert turned() == pytest.approx(30 * DT)
    LIMITS.set_max("arm-1", 0.1)
    assert turned() == pytest.approx(6 * DT)
    LIMITS.set_max("arm-1", 1.0)
    LIMITS.set_master(1.0)
    assert turned() == pytest.approx(6 * DT)  # not faster by itself


async def test_an_arm_move_that_becomes_slow_is_not_too_late(monkeypatch):
    """The move's time limit follows the arm's Speed: a lower limit slows the move, no more."""
    loop = arm_loop()
    loop.set_speed(1.0)
    tools = RobotTools(loop, Venue("test", ("arm-1",), True, ai_tools=FAST), {"ws": None})
    motion = Motion(path=[{"shoulder_pan": 1.0}], deg_per_s=10.0)
    monkeypatch.setattr("lab_os.tools.robot.WAIT_STEP_S", 0.01)
    LIMITS.set_max("arm-1", 0.1)  # 1° at 1°/s: 1 s, not 0.1 s
    waiting = asyncio.create_task(tools._until_done(motion, 1.0, 0.05))
    await asyncio.sleep(0.4)
    assert not waiting.done()
    motion.finish("arrived")
    await asyncio.wait_for(waiting, 1)
    with pytest.raises(TimeoutError):  # and a move that never ends still ends
        await tools._until_done(Motion(path=[{"shoulder_pan": 1.0}]), 0.0, 0.05)


async def test_the_ros2_robots_ai_has_the_persons_speed():
    """The AI's own limit of half speed is gone; the stop check's pulse obeys the limit too."""
    robot = Ros2Robot("bot1", "ws://bot1:9090", FAKE_SETTINGS, fake=True)
    sent = []

    async def drive(linear, angular):
        sent.append((linear, angular))
        return True

    robot.drive = drive
    robot.bridge.connected = True
    robot.stop_check = "ok"
    robot._was_connected = True
    desk = Ros2Desk(robot)
    desk.set_speed(0.9)
    assert await desk.press(object(), "forward", ai=True) == ""
    assert sent[-1][0] == pytest.approx(0.9 * FAKE_SETTINGS.max_linear)
    await desk.stop()
    sent.clear()
    LIMITS.set_max("bot1", 0.05)
    robot.odom, robot.odom_at = (0.0, 0.0), asyncio.get_running_loop().time() + 10
    said = await robot.check_stops("forward", desk.limit)
    assert max(abs(lin) for lin, _ in sent) <= 0.05 * FAKE_SETTINGS.max_linear + 1e-9
    assert "speed limit of 5 %" in said
    LIMITS.set_max("bot1", 0.5)
    assert robot.stop_check == ""  # the next press checks again


# ---- the pages' data ----


async def test_two_arms_with_a_different_max_speed(aiohttp_client):
    app = make_app()
    app[ARMS].add(arm_loop("arm-left"))
    app[ARMS].choose("fake-arm", "arm-left")
    client = await aiohttp_client(app)
    await client.post("/api/speed/arm-left", json={"max_speed": 0.8})
    await client.post("/api/speed/fake-arm", json={"max_speed": 0.3})
    async with client.ws_connect("/ws") as ws:
        await ws.send_json({"type": "set_speed", "speed_scale": 1})
        async with asyncio.timeout(3):
            while True:
                m = await ws.receive_json()
                if m["type"] == "status" and m["speed_scale"] == 0.8:
                    break
    assert m["max_speed_scale"] == 0.8  # the slider ends at the higher limit
    right, left = m["speeds"]
    assert (right["robot"], right["speed"], right["max_speed"]) == ("fake-arm", 0.3, 0.3)
    assert (left["robot"], left["speed"], left["max_speed"]) == ("arm-left", 0.8, 0.8)
    assert right["lowest"] == 0.05 and "60°/s" in right["top"]["Keys and mouse"]


async def test_the_arms_max_speed_follows_arm_controls_rule(aiohttp_client, monkeypatch):
    app = make_app(local_control_only=True)
    client = await aiohttp_client(app)
    monkeypatch.setattr(teleop, "is_local", lambda request: False)
    assert (await client.post("/api/speed/fake-arm", json={"max_speed": 0.3})).status == 403
    assert LIMITS.own("fake-arm") == 1.0
    app[teleop.DRIVE_FROM].add("127.0.0.1")  # May drive
    assert (await client.post("/api/speed/fake-arm", json={"max_speed": 0.3})).status == 200
    assert (await client.get("/api/speed/nobody")).status == 404


async def test_a_new_robot_type_gives_only_its_top_speeds(aiohttp_client):
    """A made-up plug-in with no page, no desk and no start: it has the slider's and the box's
    data, and its driver reads its Speed."""

    async def stop(_app, _robot):
        return None

    blimp = RobotPlugin("blimp", "Blimp", ("blimp",), stop, top_speeds={"Fly": "2 m/s"})
    app = make_app(plugins=[blimp])
    client = await aiohttp_client(app)
    url = "/api/speed/blimp"
    s = await (await client.get(url)).json()
    assert s == {
        "robot": "blimp",
        "speed": 0.5,
        "lowest": 0.0,
        "max_speed": 1.0,
        "limit": 1.0,
        "master": 1.0,
        "top": {"Fly": "2 m/s"},
        "may_change": True,
    }
    await client.post(url, json={"speed": 0.9})
    assert app[SPEED_DESK].robot("blimp").speed == 0.9
    await client.post(url, json={"max_speed": 0.4})
    assert app[SPEED_DESK].robot("blimp").speed == 0.4
    LIMITS.set_master(0.1)
    s = await (await client.get(url)).json()
    assert (s["speed"], s["max_speed"], s["limit"], s["master"]) == (0.1, 0.4, 0.1, 0.1)
    assert (await ai_sets(app, "blimp", 20))["speed_limit_pct"] == 10


def test_every_plug_in_says_what_100_percent_means():
    registry = Registry({"bot1": Device("bot1", "ros2", ros2=(("max_linear", "0.3"),))})
    for p in plugins.discover().values():
        assert p.top_speeds, p.name
    ros2 = plugins.discover()["ros2"]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("lab_os.devices.load_registry", lambda: registry)
        assert ros2.top_speeds("bot1")["Drive"] == "0.3 m/s"


async def test_one_car_with_two_names_has_one_max_speed(monkeypatch):
    """raspbot1-ros is raspbot1 through ROS 2 (the same address in devices.yaml): one STOP, and one
    Max Speed. Each page keeps its own slider."""
    registry = Registry(
        {
            "raspbot1": Device("raspbot1", "raspbot", host="10.0.0.5"),
            "raspbot1-ros": Device("raspbot1-ros", "ros2", host="10.0.0.5"),
        }
    )
    monkeypatch.setattr("lab_os.hub.server.load_registry", lambda: registry)
    ros2 = Ros2Desk(Ros2Robot("raspbot1-ros", "ws://10.0.0.5:9090", FAKE_SETTINGS))
    car = RaspbotDesk(FakeRaspbot(name="raspbot1"))
    kinds = plugins.discover()
    app = make_app(
        plugins=[kinds["raspbot"], kinds["ros2"]], robots={"raspbot": [car], "ros2": [ros2]}
    )
    LIMITS.set_max("raspbot1-ros", 0.2)
    assert (car.speed, ros2.speed) == (0.2, 0.2)
    ros2.set_speed(0.1)
    assert car.speed == 0.2
    assert app[SPEED_DESK].state("raspbot1")["max_speed"] == 0.2


# ---- the venue and the settings ----


async def test_another_venue_has_its_own_max_speeds():
    app = lab_app()
    switch_venue(app, "lab")
    app[ARMS].right.set_speed(1.0)
    LIMITS.use_venue("visit-day")
    LIMITS.set_max("fake-arm", 0.4)
    LIMITS.use_venue("lab")
    app[ARMS].right.set_speed(1.0)
    switch_venue(app, "visit-day")
    assert app[ARMS].right.speed_scale == 0.4
    switch_venue(app, "lab")
    assert app[ARMS].right.limit == 1.0 and app[ARMS].right.speed_scale == 0.4


async def test_the_master_max_speed_is_valid_at_once_and_kept(aiohttp_client):
    app = lab_app()
    client = await aiohttp_client(app)
    key = "place:master_max_speed"
    r = await client.post("/api/settings", json={"key": key, "value": 30})
    assert r.status == 200 and (await r.json())["restart_needed"] == []
    assert app[ARMS].right.speed_scale == 0.3 and LIMITS.limit("fake-raspbot") == 0.3
    assert "master_max_speed: 30" in (config.local_dir() / "place.yaml").read_text()
    # an AI's tool never changes it, up or down
    for value in (10, 100):
        with pytest.raises(Exception, match="Only a person can change the Master Max Speed"):
            await server_of(app).call_tool("change_setting", {"key": key, "value": value})
    assert (await change_setting(app, key, 20, by="an AI"))[0] == 403
    assert LIMITS.master == 0.3
    await client.post("/api/settings/reset", json={"keys": [key]})
    assert LIMITS.master == 1.0 and app[ARMS].right.speed_scale == 0.3


# ---- the AI ----


async def test_an_ai_lowers_max_speed_and_raises_it_only_with_a_yes(monkeypatch):
    monkeypatch.setattr(permissions, "ANSWER_S", 0.1)  # nobody answers: no (issue #777)
    app = lab_app()
    for robot in ("fake-arm", "fake-raspbot"):
        out = await ai_sets(app, robot, 40)
        assert out["max_speed_pct"] == 40 and "message" not in out
        assert LIMITS.own(robot) == 0.4
        with pytest.raises(Exception, match="Nobody answered"):
            await ai_sets(app, robot, 41)
        assert LIMITS.own(robot) == 0.4
        for bad in (0, 101, float("nan")):
            with pytest.raises(Exception, match="percent"):
                await ai_sets(app, robot, bad)
    LIMITS.set_master(0.1)
    out = await ai_sets(app, "fake-arm", 30)
    assert out["max_speed_pct"] == 30 and out["speed_limit_pct"] == 10
    assert "Master Max Speed limits fake-arm to 10 %" in out["message"]
    status = await app[TOOLS].right.call("arm_status")
    assert (status["max_speed_pct"], status["speed_limit_pct"]) == (30, 10)


async def test_an_ai_changes_only_a_robot_that_it_may_drive():
    app = lab_app()
    with pytest.raises(Exception, match="No robot called"):
        await ai_sets(app, "nobody", 10)
    with for_task_robot("fake-arm"):  # an AI task moves only its own robot
        with pytest.raises(Exception, match="This task is for fake-arm"):
            await ai_sets(app, "fake-raspbot", 10)
        assert (await ai_sets(app, "fake-arm", 10))["max_speed_pct"] == 10
    still = lab_app(venue=Venue("still", ("fake-arm",), False))
    with pytest.raises(Exception, match="does not permit motion"):
        await ai_sets(still, "fake-raspbot", 10)
    assert LIMITS.own("fake-raspbot") == 1.0


# ---- the shared page parts ----

SCRIPT = """
import { register } from "node:module";
const root = process.argv[1];
register("data:text/javascript," + encodeURIComponent(`export function resolve(s, c, next) {
  return next(s.startsWith("/web/") ? ${JSON.stringify(root)} + s.slice(4) : s, c); }`));
const { limitedBy, speedSlider } = await import(root + "/speed.js");
class Input extends EventTarget { value = 50; blur() {} }
let t = 0;
const sent = [], seen = [], input = new Input(), out = {};
const slider = speedSlider(input, out, (v) => sent.push(v), () => t);
const arm = (speed, max_speed, master = 1) =>
  ({ speed, lowest: 0.05, max_speed, limit: Math.min(max_speed, master), master, top: {} });
const see = () => seen.push([input.min, input.max, input.value, input.disabled]);
slider.show([arm(0.3, 0.3), arm(0.8, 0.8)]); see();
input.value = 60; input.dispatchEvent(new Event("input"));
slider.show([arm(0.8, 0.8)]); see();          // an older value, still on its way
t = 1000; slider.show([arm(0.01, 0.01)], false); see();
slider.show(null); see();
const lines = [limitedBy(arm(0, 0.8, 0.3)), limitedBy(arm(0, 0.2, 0.3))];
console.log(JSON.stringify({ sent, seen, lines }));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node isn't installed")
def test_the_slider_ends_at_the_higher_limit_and_the_box_names_the_master():
    node = [shutil.which("node"), "--input-type=module", "-e", SCRIPT, (SRC / "web").as_uri()]
    got = json.loads(subprocess.run(node, capture_output=True, text=True, check=True).stdout)
    assert got["sent"] == [0.6]
    assert got["seen"] == [
        [5, 80, 80, False],
        [5, 80, 60, False],
        [1, 1, 1, True],
        [1, 1, 1, True],
    ]
    assert got["lines"] == ["Limited to 30 % by Master Max Speed", ""]


async def test_every_robots_page_uses_the_shared_slider_and_box(aiohttp_client):
    client = await aiohttp_client(lab_app())
    web = [
        SRC / "teleop" / "web" / "teleop-page.js",
        SRC / "plugins" / "raspbot" / "web" / "raspbot.html",
        SRC / "plugins" / "ros2" / "web" / "ros2.html",
    ]
    for path in web:
        text = path.read_text()
        assert "speedSlider(" in text and "maxSpeedBoxes(" in text, path
    for path in web[1:]:  # the arrow keys in the box do not drive the robot
        assert 'e.target.matches?.("input")' in path.read_text(), path
    assert "maxSpeedBoxes(" in (SRC / "hub" / "web" / "ai.js").read_text()
    webcam = (SRC / "teleop" / "web" / "webcam.js").read_text()
    assert 'import { speedSlider } from "/web/speed.js";' in webcam
    assert (await client.get("/web/speed.js")).status == 200
    assert (await client.get("/api/raspbot/max-speed")).status == 404
