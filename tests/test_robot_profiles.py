"""Robot profiles (issue #565): each kind of robot's profile in config/robots/, the tools that read
it (skills, cameras, pick numbers), the xArm through the same code as the SO-101, and a new robot
from a profile file alone. The fake arm and the fake Raspbot; no hardware."""

import ast
import asyncio
import json
import math
from pathlib import Path

import pytest
from mcp.server.mcpserver import MCPServer

from lab_os import REPO_ROOT
from lab_os.motion_rules import MotionRules
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.raspbot.tools import RaspbotTools, add_raspbot_tools
from lab_os.plugins.xarm.driver import load_limits
from lab_os.robots import profiles
from lab_os.robots.fake import FakeArm
from lab_os.robots.profiles import ProfileError, parse, profile_for
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.tools.calllog import CallLog
from lab_os.tools.robot import Refused, RobotTools, load_poses

FAST = {"deg_per_s": 900}


async def make(arm: FakeArm, poses: dict | None = None):
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState(), speed_scale=1.0)
    rules = MotionRules((arm.name,), True, ai_tools=FAST)
    tools = RobotTools(loop, rules, {"ws": None}, poses=poses)
    return tools, asyncio.create_task(loop.run())


def test_every_robot_kind_has_a_profile():
    found = profiles.load_profiles()
    assert {"so101", "xarm", "raspbot", "fake"} <= set(found)
    for model, name in (("so101", "so101"), ("xarm1s", "xarm"), ("raspbot", "raspbot")):
        assert profile_for(model).name == name
    assert profile_for("fake").name == "fake"
    assert profile_for("so101").make_kinematics() and profile_for("xarm1s").make_kinematics()
    assert profile_for("fake").make_kinematics() is None


def test_the_shared_robot_tools_name_no_robot():
    """Nothing in the shared code names one robot: no SO-101 or xArm names or numbers outside the
    comments and docstrings of the robot tools (their numbers are in the profiles)."""
    for path in (
        "src/lab_os/tools/robot.py",
        "src/lab_os/tools/robot_rules.py",
        "src/lab_os/tools/robot_pick.py",
        "src/lab_os/tools/robot_pictures.py",
        "src/lab_os/tools/pose_view.py",
    ):
        tree = ast.parse((REPO_ROOT / path).read_text())
        docs = {
            id(n.body[0].value)
            for n in ast.walk(tree)
            if isinstance(n, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
            and n.body
            and isinstance(n.body[0], ast.Expr)
        }
        words = [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)]
        words += [n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)]
        words += [
            n.value
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs
        ]
        named = [w for w in words if "so101" in w.lower() or "xarm" in w.lower()]
        assert not named, (path, named)


def test_a_bad_profile_says_what_is_wrong():
    with pytest.raises(ProfileError, match="needs a kinematics"):
        parse("bot", {"gripper": {}, "skills": ["move_to", "gripper", "pick_at"]})
    with pytest.raises(ProfileError, match="pick_at needs the skills"):
        raw = {"kinematics": {"class": "lab_os.kinematics:XArmKinematics"}, "gripper": {}}
        parse("bot", raw | {"skills": ["pick_at"]})
    with pytest.raises(ProfileError, match="unknown fields"):
        parse("bot", {"wheels": 4})


async def test_arm_status_lists_the_robot_and_its_skills():
    tools, task = await make(FakeArm())
    try:
        s = await tools.arm_status()
    finally:
        task.cancel()
    assert s["robot"] == "so101" and s["robot_title"] == "SO-101 arm"
    assert {"move_to", "pick_at", "place_at", "pose_view"} <= set(s["skills"])
    assert s["reach_cm"] == [4, 38]
    assert s["cameras"] == []  # devices.yaml has no fake-arm-cam-*
    assert s["model"] == "so101" and "joints_deg" in s  # the old answer is still all there


async def test_the_arm_s_cameras_come_from_devices_yaml():
    tools, task = await make(FakeArm(name="so101-white"))
    task.cancel()
    assert tools.cameras() == ["so101-white-cam-stand", "so101-white-cam-wrist"]


async def test_a_robot_without_a_skill_refuses_it_and_moves_nothing():
    arm = FakeArm(model="fake")  # the bare software robot: joints, poses and a gripper
    tools, task = await make(arm, poses={"fake": {"up": {"shoulder_lift": 0}}})
    try:
        assert (await tools.arm_status())["skills"] == ["move_joints", "gripper", "go_to_pose"]
        before = arm.read_joints()
        for tool, args in (
            ("move_to", {"x_cm": 20, "y_cm": 0, "z_cm": 5}),
            ("pick_at", {"x_cm": 20, "y_cm": 0}),
            ("place_at", {"x_cm": 20, "y_cm": 0}),
            ("pose_view", {}),
        ):
            with pytest.raises(Refused, match=f"no {tool} skill"):
                await tools.call(tool, **args)
        assert arm.read_joints() == before
        r = await tools.call("move_joints", joints={"shoulder_pan": 10})
        assert r["result"] == "arrived"
        assert (await tools.call("go_to_pose", name="up"))["result"] == "arrived"
        assert (await tools.call("gripper", open_pct=50))["result"] == "arrived"
    finally:
        task.cancel()


def fake_xarm() -> FakeArm:
    """A software xArm 1S: its model, its default joint limits, its home pose."""
    limits = load_limits("no-such-xarm", Path("/nonexistent"))
    arm = FakeArm(name="fake-xarm1", model="xarm1s", limits=limits)
    arm.joints = dict(load_poses()["xarm1s"]["home"])
    return arm


async def test_the_xarm_goes_home_moves_to_and_picks_through_the_same_code():
    arm = fake_xarm()
    tools, task = await make(arm)
    try:
        assert tools.profile.name == "xarm"
        assert (await tools.call("go_to_pose", name="upright"))["result"] in ("arrived", "clipped")
        for _ in range(4):
            await tools.call("go_to_pose", name="home")
        spot = (21.0, 0.0)
        angle, above, _ = tools.pick_plan(*spot, 2.5)
        assert 120 <= angle < 180  # its long hand tilts: straight down doesn't reach the table here
        for _ in range(3):  # to the point above it first, like the AI does
            r = await tools.call(
                "move_to", x_cm=above[0], y_cm=above[1], z_cm=above[2], tool_angle_deg=angle
            )
        assert r["result"] == "arrived", r
        r = await tools.call("pick_at", x_cm=spot[0], y_cm=spot[1])
    finally:
        task.cancel()
    assert [s["step"][:3] for s in r["steps"]] == ["1/5", "2/5", "3/5", "4/5", "5/5"]
    assert r["result"] == "missed"  # the fake jaws shut all the way
    grip = next(s for s in r["steps"] if s["step"].startswith("3/5"))["gripper_point_cm"]
    # Its gripper point is between the fingers: it comes down on the object's middle, as deep as
    # the xArm's jaws reach (its profile), not the SO-101's.
    assert math.dist((grip["x"], grip["y"]), spot) < 0.6
    assert grip["z"] == pytest.approx(max(2.5 - tools.grip.jaw_depth_cm, 1.0), abs=0.6)


async def test_a_new_robot_is_a_profile_file(tmp_path, monkeypatch):
    """A new kind of arm in a place's robots/ folder gets move_to with no change in the code."""
    (tmp_path / "robots").mkdir()
    (tmp_path / "robots" / "newbot.yaml").write_text(
        "title: New arm\n"
        "models: [newbot]\n"
        "kinematics: {urdf: models/so101/so101_new_calib.urdf, tip: gripper_frame_link}\n"
        "skills: [move_joints, move_to]\n"
    )
    monkeypatch.setattr(profiles.config, "active_dir", lambda: tmp_path)
    tools, task = await make(FakeArm(name="newbot1", model="newbot"))
    try:
        assert tools.profile.title == "New arm"
        start = tools._where()["gripper_point_cm"]
        r = await tools.call("move_to", x_cm=start["x"] + 3, y_cm=start["y"], z_cm=start["z"])
        assert r["result"] == "arrived"
        with pytest.raises(Refused, match="no pick_at skill"):
            await tools.call("pick_at", x_cm=20, y_cm=0)
    finally:
        task.cancel()


async def test_the_raspbot_tools_read_its_profile(monkeypatch):
    class Turnless(FakeRaspbot):
        model = "turnless"

    turnless = parse("turnless", {"title": "Car", "models": ["turnless"], "skills": ["drive"]})
    found = profiles.load_profiles() | {"turnless": turnless}
    monkeypatch.setattr(profiles, "load_profiles", lambda: found)

    async def snapshot() -> bytes:
        return b""

    for bot, skills in (
        (FakeRaspbot(), ["drive", "turn", "look", "approach", "camera"]),
        (Turnless(), []),
    ):
        server = MCPServer(name="t")
        calls = CallLog()
        car = RaspbotTools(RaspbotDesk(bot), snapshot, calls, lambda: True)
        add_raspbot_tools(server, [car])
        result = await server.call_tool("raspbot_status", {})
        status = result.structured_content or json.loads(result.content[0].text)
        if skills:
            assert status["robot"] == "raspbot" and status["skills"] == skills
            continue
        assert status["skills"] == ["drive"]
        for tool, args in (
            ("raspbot_turn", {"direction": "left", "degrees": 9}),
            ("raspbot_look", {"direction": "left", "degrees": 9}),
            ("raspbot_camera", {}),
        ):
            with pytest.raises(Exception, match="no (turn|look|camera) skill"):
                await server.call_tool(tool, args)
        assert not bot.sent and calls.entries[-1]["outcome"] == "refused"
