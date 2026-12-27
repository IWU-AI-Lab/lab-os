# ruff: noqa: F811 (`desk` is a fixture from test_arm_desk, used as an argument)
"""Issue #566: a program that remembers (sessions), pictures in a program, preview_move, and each
move's before and after pictures in the AI tool log. On the fake arm and the fake Raspbot."""

import asyncio
import base64
import json

import pytest
from test_arm_desk import STAND, desk  # noqa: F401 (desk: a fixture)
from test_find_object import use_fakes
from test_hub_server import make_app
from test_robot_tools import rig  # noqa: F401 (rig: a fixture)

from lab_os.hub.server import BRAIN, PROGRAMS, TOOLS
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.raspbot.tools import RaspbotTools
from lab_os.robots.profiles import load_profiles
from lab_os.teleop.server import STOP_DESK
from lab_os.tools.calllog import CallLog
from lab_os.tools.mcp_server import create_mcp_server
from lab_os.tools.program import ProgramSessions
from lab_os.tools.robot import Refused


def server_for(desk, sessions=None):
    use_fakes(desk)  # find_cube: the object detector on the stand camera (issue #568)
    return create_mcp_server(desk.robot, sessions=sessions)


async def run(server, code, **kw) -> dict:
    r = await server.call_tool("run_program", {"code": code, **kw})
    assert not r.is_error, r
    return json.loads(r.content[0].text)


FIND = """
cube = find_cube()
def above(c, z):
    return move_to(c["x_cm"], c["y_cm"], z, 180)
print("found", cube)
"""

PICK = """
for i in range(10):
    p = above(cube, 8.5)["gripper_point_cm"]
    if abs(p["x"] - cube["x_cm"]) + abs(p["y"] - cube["y_cm"]) < 1:
        break
result = pick_at(cube["x_cm"], cube["y_cm"], 2.5)["result"]
"""


async def test_the_next_program_uses_what_the_first_one_found(desk):
    sessions = ProgramSessions()
    server = server_for(desk, sessions)
    first = await run(server, FIND)
    assert first["result"] == "done" and first["kept"] == ["above", "cube"]
    found = first["calls"][0]["result"]["found"][0]  # find_cube calls find_object (#568)
    assert isinstance(found["table_cm"]["x"], float)  # a plain number (2026-12-01)
    assert sessions.summary()[0]["variables"] == ["above", "cube"]
    second = await run(server, PICK)  # its own function and variable from the first program
    assert second["result"] == "done", second
    assert second["value"] == "holding"
    numbers = {e.get("program") for e in desk.robot.calls.entries}
    assert numbers == {1, 2}  # each call under its program on AI Control
    ended = await run(server, "", end_session=True)
    assert ended["kept"] == [] and sessions.summary() == []
    again = await run(server, "x = cube")
    assert again["result"] == "error" and "cube" in again["error"]


async def test_two_sessions_keep_apart(desk):
    server = server_for(desk)
    await run(server, "a = 1", session="one")
    out = await run(server, "result = a", session="two")
    assert out["result"] == "error" and "'a'" in out["error"]
    assert (await run(server, "result = a + 1", session="one"))["value"] == 2


async def test_a_program_takes_pictures_and_crops_them(desk):
    server = server_for(desk)
    r = await server.call_tool(
        "run_program",
        {"code": f"p = snapshot('{STAND}')\nc = crop(p, 100, 50, 200, 120)\nresult = c"},
    )
    out = json.loads(r.content[0].text)
    assert out["result"] == "done", out
    assert out["value"]["width_px"] == 200 and out["value"]["height_px"] == 120
    assert out["value"]["crop_of"] == 1 and len(out["pictures"]) == 2
    images = [c for c in r.content if c.type == "image"]
    assert len(images) == 2 and base64.b64decode(images[1].data)[:2] == b"\xff\xd8"
    # the next program crops a picture the first one took
    out = await run(server, "result = crop(p, 0, 0, 64, 64)['picture']")
    assert out["value"] == 3
    out = await run(server, "crop(p, 636, 476, 50, 50)")
    assert out["result"] == "error" and "8 × 8" in out["error"]


async def test_preview_moves_nothing_and_checks_the_path(rig):
    before = rig.arm.read_joints()
    p = rig._where()["gripper_point_cm"]
    out = await rig.call(
        "preview_move",
        moves=[
            {"tool": "move_to", "x_cm": p["x"] - 3, "y_cm": p["y"], "z_cm": p["z"]},
            {"tool": "move_to", "x_cm": p["x"] - 3, "y_cm": p["y"] + 3, "z_cm": p["z"]},
            {"tool": "move_joints", "joints": {"shoulder_pan": 120}},
        ],
    )
    assert rig.arm.read_joints() == before and rig.last_target is None  # nothing moved
    assert out["result"] == "clipped" and out["can_move_now"]
    first, second, third = out["moves"]
    assert first["result"] == second["result"] == "would_arrive"
    assert second["target_cm"]["y"] == round(p["y"] + 3, 1)  # planned from the first's end
    assert abs(second["gripper_point_cm"]["y"] - (p["y"] + 3)) < 0.6
    assert "lowest_cm" in first and "largest_change_deg" in first
    assert third["clipped"] and "warning" not in third  # at most 30° a call: no big swing
    assert [e["tool"] for e in rig.calls.entries] == ["preview_move"]  # one log entry, a read

    out = await rig.preview_move([{"tool": "move_to", "x_cm": 20, "y_cm": 0, "z_cm": -3}])
    assert out["result"] == "refused" and "floor" in out["moves"][0]["why"]
    out = await rig.preview_move(
        [{"tool": "go_to_pose", "name": "nowhere"}, {"tool": "gripper", "open_pct": 0}]
    )
    assert out["result"] == "refused" and "not_checked" in out["moves"][-1]


async def test_preview_says_when_the_arm_cant_move_now(rig):
    rig.control["ws"] = object()  # a person drives it on Arm Control
    out = await rig.preview_move([{"tool": "gripper", "open_pct": 50}])
    assert not out["can_move_now"] and "person has control" in out["now"]
    assert out["moves"][0]["result"] == "would_arrive"


async def test_preview_of_a_pick_says_each_step(desk):
    tools = desk.robot
    x, y = 18.0, 10.0
    plan = tools.pick_plan(x, y, 2.5)
    angle, above, _ = plan
    out = await tools.preview_move(
        [
            {
                "tool": "move_to",
                "x_cm": above[0],
                "y_cm": above[1],
                "z_cm": above[2],
                "tool_angle_deg": angle,
            },
            {"tool": "pick_at", "x_cm": x, "y_cm": y},
        ]
    )
    pick = out["moves"][1]
    assert pick["result"] == "would_pick" and len(pick["steps"]) == 5, out
    assert not [e for e in tools.calls.entries if e["tool"] == "pick_at"]  # no step logged


async def test_each_move_has_its_before_and_after_pictures(rig, tmp_path):
    rig.calls = CallLog(tmp_path / "run.jsonl")
    rig.cameras = lambda: ["cam-a", "cam-b"]
    shots = []

    async def take(cameras):
        shots.append(cameras)
        return {c: f"jpeg {c} {len(shots)}".encode() for c in cameras if c == "cam-a"}

    rig.take_pictures = take
    await rig.call("arm_status")  # a read: no pictures
    r = await rig.call("move_joints", joints={"shoulder_pan": 5}, relative=True)
    entry = rig.calls.entries[-1]
    assert len(shots) == 2 and set(entry["pictures"]) == {"before", "after"}
    name = entry["pictures"]["before"]["cam-a"]
    assert rig.calls.picture(name) == b"jpeg cam-a 1"
    assert rig.calls.picture(entry["pictures"]["after"]["cam-a"]) == b"jpeg cam-a 2"
    assert (tmp_path / "run" / name).is_file() and r["pictures"]["before"] == [
        str(tmp_path / "run" / name)
    ]
    assert "pictures" not in entry["result"]  # named once, in the entry
    assert rig.calls.picture("../run.jsonl") is None
    # a refused move keeps no pictures
    with pytest.raises(Refused):
        await rig.call("go_to_pose", name="nowhere")
    assert "pictures" not in rig.calls.entries[-1]


async def test_a_pick_takes_one_pair_of_pictures(desk):
    tools = desk.robot
    tools.cameras = lambda: ["cam-a"]
    shots = []

    async def take(cameras):
        shots.append(1)
        return {"cam-a": b"x"}

    tools.take_pictures = take
    plan = tools.pick_plan(18.0, 10.0, 2.5)
    angle, above, _ = plan
    await tools.call("move_to", x_cm=above[0], y_cm=above[1], z_cm=above[2], tool_angle_deg=angle)
    shots.clear()
    await tools.call("pick_at", x_cm=18.0, y_cm=10.0)
    assert len(shots) == 2  # before and after the whole pick, not each of its steps


async def test_a_program_offers_only_the_robots_skills(rig):
    rig.profile = load_profiles()["fake"]  # joints, the gripper and poses only
    server = create_mcp_server(rig)
    out = await run(server, "move_joints({'shoulder_pan': 3}, relative=True)")
    assert out["result"] == "done"
    assert "move_joints" in out["functions"] and "move_to" not in out["functions"]
    out = await run(server, "move_to(20, 0, 10)")
    assert out["result"] == "error" and "move_to" in out["error"]


async def test_a_program_drives_the_fake_raspbot():
    bot = FakeRaspbot(distance_mm=1000)
    app = make_app(robots={"raspbot": [RaspbotDesk(bot)]})
    server = app[BRAIN].chat.tools.server
    out = await run(server, "r = turn('right', 2)\nresult = r['result']")
    assert out["result"] == "done" and out["value"] == "done", out
    assert {"drive", "turn", "look", "approach", "move_to"} <= set(out["functions"])
    assert bot.sent[-1] == ("stop",)
    tools = [e["tool"] for e in app[TOOLS].right.calls.entries]
    assert tools == ["run_program", "raspbot_turn", "run_program"]
    out = await run(server, "turn('right', 2, robot='no-such-car')")
    assert out["result"] == "error" and "no robot called" in out["error"]
    out = await run(server, "snapshot('fake-raspbot')")  # the fake car has no camera
    assert out["result"] == "error"


@pytest.mark.parametrize("button", ["all", "ai", "fake-raspbot"])
async def test_stop_ends_a_program_between_two_drives(button):
    """Issue #625: a program's wait moves nothing. The Raspbot's own STOP ends the program at its
    next move of the Raspbot (issue #750)."""
    bot = FakeRaspbot(distance_mm=1000)
    car = RaspbotDesk(bot)
    app = make_app(robots={"raspbot": [car]})
    server = app[BRAIN].chat.tools.server
    code = "print('waits')\nwait(1.5)\nturn('right', 2)"  # STOP comes during the wait
    task = asyncio.create_task(run(server, code))
    async with asyncio.timeout(5):
        while not app[TOOLS].right.calls.entries:  # the program started
            await asyncio.sleep(0.01)
    await asyncio.sleep(0.2)
    app[STOP_DESK].stop([button], "a page")
    app[STOP_DESK].resume([button], "a page")
    out = await asyncio.wait_for(task, 5)
    assert out["result"] == "stopped" and out["calls"] == []
    assert not any(c[0] == "drive" for c in bot.sent)


async def test_stop_during_the_raspbots_first_picture_then_nothing_drives():
    """Issue #625: a drive takes a picture first; STOP then ends the drive before it starts."""
    bot = FakeRaspbot(distance_mm=1000)
    car = RaspbotDesk(bot)
    asked, come = asyncio.Event(), asyncio.Event()

    async def snapshot() -> bytes:
        asked.set()
        await come.wait()
        return b"\xff\xd8 picture"

    tools = RaspbotTools(car, snapshot, CallLog(), lambda: True)
    task = asyncio.create_task(tools.call("turn", direction="right", degrees=2))
    await asyncio.wait_for(asked.wait(), 2)
    await car.stop("a page")
    come.set()
    assert (await asyncio.wait_for(task, 2))["result"] == "stopped"
    assert not any(c[0] == "drive" for c in bot.sent)
    assert (await tools.call("turn", direction="right", degrees=2))["result"] == "done"


async def test_ai_control_shows_and_forgets_the_sessions(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    app[PROGRAMS].get("main").glb["cube"] = {"x_cm": 1}
    d = await (await client.get("/api/ai-calls")).json()
    assert d["programs"][0]["session"] == "main" and d["programs"][0]["variables"] == ["cube"]
    r = await (await client.post("/api/ai-programs/end", json={"session": "main"})).json()
    assert r["ok"] and r["programs"] == []
    names = app[TOOLS].right.calls.save_pictures("before", {"cam": b"\xff\xd8 picture"})
    resp = await client.get(f"/api/ai-pictures/{names['cam']}")
    assert resp.status == 200 and await resp.read() == b"\xff\xd8 picture"
    assert (await client.get("/api/ai-pictures/0001-before-nope.jpg")).status == 404


async def test_one_program_at_a_time_in_a_session(desk):
    server = server_for(desk)
    slow = asyncio.create_task(run(server, "wait(0.5)"))
    await asyncio.sleep(0.1)
    out = await run(server, "x = 1")
    assert out["result"] == "error" and "still running" in out["error"]
    assert (await slow)["result"] == "done"
