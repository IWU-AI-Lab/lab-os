"""pick_at: one call for a whole pick (focus item 6, decision 2026-11-16) on the fake SO-101: the
steps in order and announced before they move, holding vs missed, the checks before anything
moves, STOP mid-pick. No hardware."""

import asyncio
import math

import pytest

from lab_os.motion_rules import MotionRules
from lab_os.robots.fake import FakeArm
from lab_os.robots.profiles import profile_for
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.tools.robot import Refused, RobotTools

FAST = {"deg_per_s": 900}
SPOT = (20.0, 0.0)  # a cube 20 cm in front of the base
GRIP = profile_for("so101").gripper  # the SO-101's pick numbers (config/robots/so101.yaml)
PICK_JAW_SIDE_CM, SO101_OPEN_DIR = GRIP.jaw_side_cm, GRIP.open_dir


class CubeInTheJaws(FakeArm):
    """The jaws stop on something `width` degrees open once they close at the spot."""

    def __init__(self, stop_deg: float):
        super().__init__()
        self.stop_deg = stop_deg

    def move_joints(self, targets, speed_scale, deg_per_s=None):
        if "gripper" in targets:
            targets = dict(targets) | {"gripper": max(targets["gripper"], self.stop_deg)}
        super().move_joints(targets, speed_scale, deg_per_s)


async def make(arm=None, **ai_tools):
    arm = arm or FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState(), speed_scale=1.0)
    rules = MotionRules(("fake-arm",), True, ai_tools=FAST | ai_tools)
    return RobotTools(loop, rules, {"ws": None}, poses={}), asyncio.create_task(loop.run())


async def near_the_spot(tools):
    """Like the AI would: move_to above the spot first (within the 10 cm a call allows)."""
    for _ in range(4):
        await tools.call("move_to", x_cm=SPOT[0], y_cm=SPOT[1], z_cm=8.5, tool_angle_deg=180)


async def test_a_pick_runs_the_five_steps_in_order_each_announced_first():
    tools, task = await make()
    try:
        await near_the_spot(tools)
        n = len(tools.calls.entries)
        r = await tools.call("pick_at", x_cm=SPOT[0], y_cm=SPOT[1])
    finally:
        task.cancel()
    log = [(e["tool"], e["outcome"]) for e in tools.calls.entries[n:]]
    pairs = [(log[i], log[i + 1]) for i in range(0, 10, 2)]
    assert [a for a, _ in pairs] == [("pick_at", "next")] * 5  # said before each move
    assert [b[0] for _, b in pairs] == ["gripper", "move_to", "move_to", "gripper", "move_to"]
    assert log[-1] == ("pick_at", "ok")
    assert [s["step"][:3] for s in r["steps"]] == ["1/5", "2/5", "3/5", "4/5", "5/5"]
    assert r["result"] == "missed" and "closed on nothing" in r["message"]  # fake jaws shut
    p = r["gripper_point_cm"]  # on the fixed jaw: beside the object, not over its middle
    assert math.dist((p["x"], p["y"]), SPOT) == pytest.approx(PICK_JAW_SIDE_CM, abs=0.5)
    assert p["z"] == pytest.approx(8.5, abs=0.5)


async def test_jaws_stopped_on_something_say_holding():
    probe = FakeArm()
    lo, hi = probe.limits["gripper"].low + 3, probe.limits["gripper"].high - 3
    tools, task = await make(CubeInTheJaws(stop_deg=lo + (hi - lo) * 0.3))  # stops at 30 %
    try:
        await near_the_spot(tools)
        r = await tools.call("pick_at", x_cm=SPOT[0], y_cm=SPOT[1])
    finally:
        task.cancel()
    assert r["result"] == "holding" and "holding something" in r["message"]
    assert len(r["steps"]) == 5


async def stop_at(pct: float) -> dict:
    """pick_at's answer when the jaws stop `pct` % open (the tools' gripper scale)."""
    probe = FakeArm()
    lo, hi = probe.limits["gripper"].low + 3, probe.limits["gripper"].high - 3
    tools, task = await make(CubeInTheJaws(stop_deg=lo + (hi - lo) * pct / 100))
    try:
        await near_the_spot(tools)
        return await tools.call("pick_at", x_cm=SPOT[0], y_cm=SPOT[1])
    finally:
        task.cancel()


async def test_a_thin_object_10_pct_open_counts_as_holding():
    # Issue #734: a 1 cm pen stopped the SO-101's jaws at 10 %, under the old 15 % mark.
    assert GRIP.empty_close_pct < 10
    r = await stop_at(10)
    assert r["result"] == "holding"
    assert "stopped at 10.0 % open" in r["message"]  # the true number
    assert "shut all the way" not in r["message"]


async def test_an_empty_close_is_missed_and_says_the_true_number():
    r = await stop_at(0)
    assert r["result"] == "missed"
    assert f"({r['gripper_open_pct']:.1f} % open)" in r["message"]
    assert "shut all the way" in r["message"]


async def test_too_far_away_is_refused_before_anything_moves():
    tools, task = await make()
    try:
        before = tools.arm.read_joints()
        with pytest.raises(Refused, match="move_to near it first"):
            await tools.call("pick_at", x_cm=30, y_cm=-15)
        assert tools.arm.read_joints() == before
    finally:
        task.cancel()


async def test_out_of_reach_and_odd_sizes_are_refused():
    tools, task = await make(max_move_cm=1000)  # the per-call limit off: only reach counts
    try:
        before = tools.arm.read_joints()
        with pytest.raises(Refused, match="can't reach"):
            await tools.call("pick_at", x_cm=60, y_cm=0)
        with pytest.raises(Refused, match="0.5–8 cm tall"):
            await tools.call("pick_at", x_cm=20, y_cm=0, height_cm=12)
        with pytest.raises(Refused):
            await tools.call("pick_at", x_cm=float("nan"), y_cm=0)
        assert tools.arm.read_joints() == before
    finally:
        task.cancel()


async def test_stop_mid_pick_ends_it_there():
    tools, task = await make()
    try:
        await near_the_spot(tools)
        tools.limits = type(tools.limits)(deg_per_s=20)  # slow, so STOP lands mid-pick
        pick = asyncio.create_task(tools.call("pick_at", x_cm=SPOT[0], y_cm=SPOT[1]))
        await asyncio.sleep(0.5)
        tools.loop.stop()  # STOP on any page
        r = await pick
    finally:
        task.cancel()
    assert r["result"] == "stopped" and "Don't move again" in r["message"]
    assert len(r["steps"]) < 5


async def test_the_jaws_close_as_deep_as_they_reach():
    """Quick job 51 (lab check 3b.5): half the height held the cube with the jaw tips only. The
    jaws now close the profile's jaw_depth_cm below the top, never below the floor: the floor for
    a 3 cm cube; with shorter jaws (here 1 cm, as for a tall object) above it, so the gripper's body
    stays clear of the top. (Straight down reaches only a thin ring, so the cube stays small.)"""
    from dataclasses import replace

    for depth, want in ((GRIP.jaw_depth_cm, None), (1.0, 2.0)):
        tools, task = await make()
        tools.profile = replace(tools.profile, gripper=replace(GRIP, jaw_depth_cm=depth))
        try:
            await near_the_spot(tools)
            n = len(tools.calls.entries)
            await tools.call("pick_at", x_cm=SPOT[0], y_cm=SPOT[1], height_cm=3.0)
        finally:
            task.cancel()
        down = [e for e in tools.calls.entries[n:] if e["tool"] == "move_to"][1]
        floor = tools.limits.min_z_cm
        assert down["args"]["z_cm"] == pytest.approx(want if want is not None else floor), depth


@pytest.mark.parametrize("roll", [0.0, 90.0, -45.0])
async def test_the_object_stands_between_the_jaws_not_under_the_fixed_one(roll):
    """Quick job 106: the gripper point is on the fixed jaw's inner face, so pick_at puts it
    PICK_JAW_SIDE_CM from the object, against the moving jaw's opening: the object is on the
    open side, whatever wrist_roll is."""
    arm = FakeArm()
    arm.connect()
    arm.move_joints({"wrist_roll": roll}, 1.0, deg_per_s=math.inf)
    tools, task = await make(arm)
    try:
        await near_the_spot(tools)
        r = await tools.call("pick_at", x_cm=SPOT[0], y_cm=SPOT[1])
    finally:
        task.cancel()
    grip = next(s for s in r["steps"] if s["step"].startswith("3/5"))
    gp = grip["gripper_point_cm"]
    rot = tools.kin.frames(tools.arm.read_joints())["wrist_roll"][1]
    opens = [sum(rot[i][k] * SO101_OPEN_DIR[k] for k in range(3)) for i in range(2)]
    to_object = (SPOT[0] - gp["x"], SPOT[1] - gp["y"])
    assert math.dist(to_object, (0, 0)) == pytest.approx(PICK_JAW_SIDE_CM, abs=0.5)
    assert to_object[0] * opens[0] + to_object[1] * opens[1] > 1.5  # along the opening
