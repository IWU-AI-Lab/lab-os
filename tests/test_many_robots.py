"""Issue #781: any number of robots of each type. Another robot of a type that lab-os knows needs
only an entry in devices.yaml. Three fake Raspbots, three ROS 2 robots and three of the sample
plug-in."""

import argparse
import asyncio
import json

import pytest
import sample_robot
from mcp.server.mcpserver.exceptions import ToolError
from test_raspbot_exact import known
from test_ros2_plugin import until

from lab_os import config, devices, plugins
from lab_os.ai.task_loop import _arguments
from lab_os.ai.tools import ChatTools
from lab_os.asker import for_task_robot
from lab_os.devices import Device, Registry
from lab_os.hub import server
from lab_os.hub.app_state import ROBOT_TOOLS
from lab_os.hub.server import BRAIN, create_brain_app
from lab_os.motion_rules import load_rules
from lab_os.permissions import PERMISSIONS
from lab_os.plugins.raspbot import calibration
from lab_os.plugins.raspbot.brain import which_car
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk, TcpRaspbot, from_registry
from lab_os.plugins.raspbot.page import CARS
from lab_os.plugins.ros2.page import ROS2
from lab_os.robots.fake import FakeArm
from lab_os.speeds import LIMITS
from lab_os.stops import AI, ALL, MARKS
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.teleop.server import SPEED_DESK, STOP_DESK

NAMES = ["raspbot1", "raspbot2", "raspbot3"]
ROS = ["ros-a", "ros-b", "ros-c"]
SAMPLES = ["sample1", "sample2", "sample3"]


@pytest.fixture
def sample():
    plugins.register(sample_robot.PLUGIN)
    yield sample_robot.PLUGIN
    plugins.unregister("sample")


def three(kind: str, names: list[str]) -> dict[str, Device]:
    return {n: Device(n, kind, host=f"10.0.{len(n)}.{i}") for i, n in enumerate(names, 1)}


def brain(monkeypatch, *found: dict[str, Device], robots=None):
    """A brain in the lab with these devices. The robots are fake, and an AI needs no question."""
    registry = Registry({k: d for some in found for k, d in some.items()})
    monkeypatch.setattr(server, "load_registry", lambda: registry)
    monkeypatch.setattr(devices, "load_registry", lambda: registry)
    monkeypatch.setattr(PERMISSIONS, "mode", lambda robot: "auto")
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState())
    on = plugins.active(registry)
    return create_brain_app(loop, load_rules(), internet=None, plugins=on, robots=robots)


def simulated(monkeypatch, name: str, found: dict[str, Device]) -> list:
    """The plug-in's robots as the test mode makes them, one for each device."""
    with monkeypatch.context() as m:
        m.setattr(config, "simulating", lambda: True)
        return plugins.discover()[name].connect(Registry(found))


def cars() -> list[RaspbotDesk]:
    return [RaspbotDesk(FakeRaspbot(name=n, distance_mm=1000)) for n in NAMES]


@pytest.fixture
async def lab(aiohttp_client, monkeypatch):
    """Three fake Raspbots."""
    app = brain(monkeypatch, three("raspbot", NAMES), robots={"raspbot": cars()})
    return await aiohttp_client(app)


def desk(client, name: str) -> RaspbotDesk:
    return client.app[CARS][name].desk


async def status(ws) -> dict:
    async with asyncio.timeout(5):
        while True:
            msg = await ws.receive_json()
            if msg["type"].endswith("_status"):
                return msg


# ---------- every type that lab-os finds ----------


async def test_no_page_robot_type_takes_only_the_first_one(aiohttp_client, monkeypatch, sample):
    """It reads the plug-ins, so a new type that takes only its first device fails here."""
    types = [p for p in plugins.discover().values() if p.live_kind == "robot" and p.pages]
    assert {"raspbot", "ros2", "sample"} <= {p.name for p in types}
    for p in types:
        names = [f"{p.name}-{i}" for i in (1, 2, 3)]
        found = three(p.kinds[0], names)
        robots = {p.name: simulated(monkeypatch, p.name, found)}
        assert len(robots[p.name]) == 3, p.name
        client = await aiohttp_client(brain(monkeypatch, found, robots=robots))
        assert [n for n in client.app[STOP_DESK].names() if n in names] == names, p.name
        cards = (await (await client.get("/api/diagnostics")).json())["devices"]
        assert {c["id"] for c in cards} >= set(names), p.name
        hub = await (await client.get("/api/hub")).json()
        assert len([v for v in hub["views"] if v["id"] == p.pages[0].id]) == 1  # one for each type


async def test_a_plug_in_without_a_desk_stops_and_drives_one(aiohttp_client, monkeypatch, sample):
    found = three("sample-bot", SAMPLES)
    robots = {"sample": sample.connect(Registry(found))}
    client = await aiohttp_client(brain(monkeypatch, found, robots=robots))
    bots, stops = client.app[sample_robot.BOTS], client.app[STOP_DESK]
    call = client.app[BRAIN].chat.tools.server.call_tool
    with pytest.raises(ToolError, match="sample1, sample2, sample3"):
        await call("sample_drive", {})
    await call("sample_drive", {"robot": "sample2"})
    assert [b.drives for b in bots.values()] == [0, 1, 0]
    stops.stop(["sample2"])
    await until(lambda: bots["sample2"].stops == 1)
    assert [b.stops for b in bots.values()] == [0, 1, 0]
    with pytest.raises(ToolError, match="Stop sample2"):
        await call("sample_drive", {"robot": "sample2"})
    await call("sample_drive", {"robot": "sample3"})
    live = sample.live(client.app, Registry(found))
    assert [d["id"] for d in live] == SAMPLES
    r = await client.get("/api/sample/status?robot=sample3")
    assert (await r.json())["name"] == "sample3"


# ---------- the pages ----------


async def test_the_address_names_the_robot(lab):
    async with lab.ws_connect("/ws/raspbot?robot=raspbot2") as ws:
        s = await status(ws)
        assert s["name"] == "raspbot2"
        assert s["robots"] == [{"name": n, "connected": True} for n in NAMES]
        assert [x["robot"] for x in s["speeds"]] == ["raspbot2"]
    desk(lab, "raspbot1").bot.connected = False
    async with lab.ws_connect("/ws/raspbot") as ws:  # no name: the first one that is connected
        assert (await status(ws))["name"] == "raspbot2"
    for name in NAMES:
        desk(lab, name).bot.connected = False
    async with lab.ws_connect("/ws/raspbot") as ws:  # none is: the first in the list
        assert (await status(ws))["name"] == "raspbot1"
    async with lab.ws_connect("/ws/raspbot?robot=raspbot9") as ws:  # never another one
        m = await ws.receive_json()
        assert m["type"] == "no_robot" and "raspbot9" in m["message"]
    assert (await lab.get("/api/raspbot/camera.mjpg?robot=raspbot9")).status == 404


async def test_two_screens_drive_two_cars_and_stop_ends_only_one(lab):
    one, two, other = (desk(lab, n) for n in NAMES)
    async with (
        lab.ws_connect("/ws/raspbot?robot=raspbot1") as a,
        lab.ws_connect("/ws/raspbot?robot=raspbot2") as b,
        lab.ws_connect("/ws/raspbot?robot=raspbot3") as c,
    ):
        held = {a, b, c}

        async def hold():
            while True:
                for ws in held:
                    await ws.send_json({"type": "drive", "dir": "back"})
                await asyncio.sleep(0.05)

        holding = asyncio.create_task(hold())
        try:
            await until(lambda: one.moving and two.moving and other.moving)
            lab.app[STOP_DESK].stop(["raspbot2"], "pi7")
            await until(lambda: not two.moving)
            await asyncio.sleep(0.3)
            assert one.moving and other.moving and not two.moving
            assert MARKS.stopped("raspbot2") and not MARKS.stopped("raspbot1")
            lab.app[STOP_DESK].stop([ALL])
            await until(lambda: not (one.moving or two.moving or other.moving))
        finally:
            holding.cancel()


async def test_a_page_that_leaves_a_car_lets_it_go(lab):
    one, two = desk(lab, "raspbot1"), desk(lab, "raspbot2")
    async with lab.ws_connect("/ws/raspbot?robot=raspbot1") as ws:
        await ws.send_json({"type": "drive", "dir": "back"})
        await until(lambda: one.moving)
    await until(lambda: not one.moving and one.driver is None)
    async with lab.ws_connect("/ws/raspbot?robot=raspbot2") as ws:
        await status(ws)
        assert two.driver is None and not two.moving and not two.bot.sent


async def test_a_car_that_is_off_slows_nothing(aiohttp_client, monkeypatch):
    monkeypatch.setenv("LAB_OS_RASPBOT_KEY", "k")
    found = {n: Device(n, "raspbot", host="127.0.0.1", port=9) for n in NAMES}
    robots = from_registry(Registry(found))
    assert [(d.name, type(d.bot)) for d in robots] == [(n, TcpRaspbot) for n in NAMES]
    robots[1] = RaspbotDesk(FakeRaspbot(name="raspbot2", distance_mm=1000))
    client = await aiohttp_client(brain(monkeypatch, found, robots={"raspbot": robots}))
    async with client.ws_connect("/ws/raspbot?robot=raspbot1") as ws:
        s = await status(ws)
        assert not s["connected"] and "raspbot1" in s["message"]
        assert [r["connected"] for r in s["robots"]] == [False, True, False]
    assert await robots[1].press(object(), "back") == ""


async def test_one_item_for_each_car(lab, monkeypatch):
    plugin = plugins.discover()["raspbot"]
    for name in NAMES:
        desk(lab, name).bot.camera_port = 1
    streams = [c["stream"] for c in plugin.cameras(lab.app)]
    assert streams == [f"/api/raspbot/camera.mjpg?robot={n}" for n in NAMES]
    monkeypatch.setattr(FakeRaspbot, "is_fake", False)
    assert [d["id"] for d in plugin.live(lab.app, Registry())] == NAMES
    plugin.simulate(lab.app, {"raspbot2"})
    assert [desk(lab, n).connected for n in NAMES] == [True, False, True]
    assert [d["id"] for d in plugin.live(lab.app, Registry())] == ["raspbot1", "raspbot3"]


async def test_speed_and_calibration_are_of_one_car(lab):
    LIMITS.set_max("raspbot2", 0.3)
    speeds = [lab.app[SPEED_DESK].state(n)["limit"] for n in NAMES]
    assert speeds == [1.0, 0.3, 1.0]
    for n, focal in (("raspbot1", 0.8), ("raspbot2", 0.9)):
        cal = known()
        cal.focal = focal
        calibration.save(n, cal)
    assert [d.calibration.focal for d in cars()] == [
        0.8,
        0.9,
        calibration.Calibration().focal,  # raspbot3 has none: never another car's
    ]


async def test_three_ros2_robots(aiohttp_client, monkeypatch):
    found = three("ros2", ROS)
    robots = {"ros2": simulated(monkeypatch, "ros2", found)}
    client = await aiohttp_client(brain(monkeypatch, found, robots=robots))
    desks = client.app[ROS2]
    await until(lambda: all(d.connected for d in desks.values()), 5)
    async with client.ws_connect("/ws/ros2?robot=ros-b") as ws:
        s = await status(ws)
        assert s["name"] == "ros-b" and [r["name"] for r in s["robots"]] == ROS
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: any(v != (0.0, 0.0) for v in desks["ros-b"].fake_bridge.commands))
    assert not any(v != (0.0, 0.0) for v in desks["ros-a"].fake_bridge.commands)
    assert (await (await client.get("/api/ros2/status?robot=ros-c")).json())["name"] == "ros-c"
    assert (await (await client.get("/api/ros2/status")).json())["name"] == "ros-a"
    call = client.app[BRAIN].chat.tools.server.call_tool
    with pytest.raises(ToolError, match="ros-a, ros-b, ros-c"):
        await call("ros2_drive", {"direction": "forward"})


async def test_a_raspbot_and_its_ros2_entry_are_one_robot(aiohttp_client, monkeypatch):
    found = {
        "raspbot1": Device("raspbot1", "raspbot", host="10.0.0.1"),
        "raspbot2": Device("raspbot2", "raspbot", host="10.0.0.2"),
        "raspbot2-ros": Device("raspbot2-ros", "ros2", host="10.0.0.2"),
    }
    robots = {n: simulated(monkeypatch, n, found) for n in ("raspbot", "ros2")}
    client = await aiohttp_client(brain(monkeypatch, found, robots=robots))
    client.app[STOP_DESK].stop(["raspbot2-ros"])
    assert MARKS.stopped("raspbot2") and not MARKS.stopped("raspbot1")


# ---------- the AI ----------


async def test_an_ai_tool_never_picks_a_car(lab):
    call = lab.app[BRAIN].chat.tools.server.call_tool
    for tool, args in (
        ("raspbot_status", {}),
        ("raspbot_turn", {"direction": "left", "degrees": 5}),
        ("raspbot_stop", {}),
    ):
        with pytest.raises(ToolError, match="raspbot1, raspbot2, raspbot3"):
            await call(tool, args)
    with pytest.raises(ToolError, match="no Raspbot robot called 'raspbot9'"):
        await call("raspbot_turn", {"direction": "left", "degrees": 5, "robot": "raspbot9"})
    assert not any(desk(lab, n).bot.sent for n in NAMES)
    out = await call("raspbot_status", {"robot": "raspbot3"})
    assert json.loads(out.content[0].text)["name"] == "raspbot3"


async def test_a_task_moves_only_its_car(lab):
    call = lab.app[BRAIN].chat.tools.server.call_tool
    with for_task_robot("raspbot2"):
        out = await call("raspbot_status", {})  # left out: the task's car
        assert json.loads(out.content[0].text)["name"] == "raspbot2"
        with pytest.raises(ToolError, match="This task is for raspbot2"):
            await call("raspbot_turn", {"direction": "left", "degrees": 5, "robot": "raspbot1"})
        await call("raspbot_turn", {"direction": "left", "degrees": 5})
    assert desk(lab, "raspbot2").bot.sent and not desk(lab, "raspbot1").bot.sent
    names = [t.name for t in lab.app[ROBOT_TOOLS]]
    assert names == NAMES


def test_a_tasks_call_gets_its_cars_name():
    class Call:
        name, arguments = "raspbot_camera", "{}"

    class Car:
        name, robot_arg = "raspbot2", "robot"

    params = {"raspbot_camera": {"robot": {}}, "set_max_speed": {"robot": {}}}
    assert json.loads(_arguments(Call(), Car(), params, 9))["robot"] == "raspbot2"
    Call.name, Call.arguments = "set_max_speed", '{"robot": "raspbot1"}'  # refused there
    assert json.loads(_arguments(Call(), Car(), params, 9))["robot"] == "raspbot1"


async def test_a_call_that_names_no_car_has_no_robot_for_the_permission(lab):
    tools = ChatTools(lab.app[BRAIN].chat.tools.server)
    assert tools.robot_of("raspbot_turn", "{}") == ""
    assert tools.robot_of("raspbot_turn", '{"robot": "raspbot2"}') == "raspbot2"


async def test_stop_ai_ends_the_ais_car_only(lab):
    one, two = desk(lab, "raspbot1"), desk(lab, "raspbot2")
    page, ai = object(), object()
    assert await one.press(page, "back") == ""
    with MARKS.request():
        assert await two.press(ai, "back", ai=True) == ""
    lab.app[STOP_DESK].stop([AI])
    await until(lambda: not two.moving)
    assert one.driver is page


# ---------- the command ----------


def test_deploy_asks_for_a_name_with_more_than_one_car():
    one = Registry(three("raspbot", NAMES[:1]))
    every = Registry(three("raspbot", NAMES))
    assert which_car(one, None) == "raspbot1" and which_car(every, "raspbot2") == "raspbot2"
    with pytest.raises(ValueError, match="deploy raspbot3"):
        which_car(every, None)
    with pytest.raises(ValueError, match="no Raspbot called raspbot9"):
        which_car(every, "raspbot9")
    with pytest.raises(ValueError, match="Add it first"):
        which_car(Registry(), None)
    parser = argparse.ArgumentParser()
    plugins.discover()["raspbot"].commands(parser.add_subparsers())
    assert parser.parse_args(["raspbot", "deploy", "raspbot2"]).name == "raspbot2"
