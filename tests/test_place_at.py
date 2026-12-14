"""place_at, the partner of pick_at (issue #709), on the fake SO-101: the five steps in order and
announced before they move, the object keeps its direction on the table when asked (issue #733:
no turn otherwise, the shortest turn, the wrist back after the place), the checks before anything
moves, no open gripper far from the place or high above it, STOP mid-place, preview_move,
programs. No hardware."""

import asyncio
import json
import math

import pytest
from test_pick_at import FAST, SPOT, CubeInTheJaws, make, near_the_spot

from lab_os.robots.fake import FakeArm
from lab_os.tools.mcp_server import create_mcp_server
from lab_os.tools.robot import Refused

DUPLO_CM = 3.2  # a Duplo brick's top


def holding_arm() -> CubeInTheJaws:
    """The fake arm whose jaws stop 30 % open: it holds the cube after pick_at."""
    probe = FakeArm()
    lo, hi = probe.limits["gripper"].low + 3, probe.limits["gripper"].high - 3
    return CubeInTheJaws(stop_deg=lo + (hi - lo) * 0.3)


async def picked(**ai_tools):
    """The cube picked at SPOT: the tools, the loop's task and pick_at's answer."""
    tools, task = await make(holding_arm(), **ai_tools)
    await near_the_spot(tools)
    r = await tools.call("pick_at", x_cm=SPOT[0], y_cm=SPOT[1])
    assert r["result"] == "holding"
    return tools, task


def jaw_yaw(tools) -> float:
    return tools._yaw(tools._joints_now())


async def test_a_place_runs_the_steps_in_order_each_announced_first():
    tools, task = await picked()
    try:
        n = len(tools.calls.entries)
        r = await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1] + 6)
    finally:
        task.cancel()
    log = [(e["tool"], e["outcome"]) for e in tools.calls.entries[n:]]
    said = [i for i, e in enumerate(log) if e == ("place_at", "next")]
    moved = [log[i + 1][0] for i in said]  # each step's move right after its announcement
    assert moved[-4:] == ["move_to", "move_to", "gripper", "move_to"]
    assert set(moved[:-4]) <= {"move_joints"}  # step 1: the wrist's turn, when it needs one
    assert log[-1] == ("place_at", "ok")
    assert [s["step"][:3] for s in r["steps"]][-4:] == ["2/5", "3/5", "4/5", "5/5"]
    assert r["result"] == "placed" and r["message"].startswith("placed")
    assert math.dist((r["placed_cm"]["x"], r["placed_cm"]["y"]), (SPOT[0], SPOT[1] + 6)) < 0.6
    assert tools.held is None  # it let go


async def test_the_object_goes_down_on_the_thing_below_and_the_gripper_opens_a_little():
    tools, task = await picked()
    try:
        hold = tools.held["hold_cm"]
        n = len(tools.calls.entries)
        await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1] + 6, below_cm=DUPLO_CM)
    finally:
        task.cancel()
    moves = [e for e in tools.calls.entries[n:] if e["tool"] == "move_to"]
    down = moves[1]["args"]["z_cm"]
    assert down == pytest.approx(DUPLO_CM + hold)  # the object's bottom on the brick's top
    assert moves[0]["args"]["z_cm"] > down and moves[2]["args"]["z_cm"] > down  # above, up
    opened = next(e for e in tools.calls.entries[n:] if e["tool"] == "gripper")
    assert 30 < opened["args"]["open_pct"] < 60  # 30 % held + the profile's place_open_pct


def wrist_targets(tools, n: int) -> list[float]:
    """The wrist_roll targets of place_at's move_joints steps after log entry `n`."""
    return [
        e["args"]["joints"]["wrist_roll"]
        for e in tools.calls.entries[n:]
        if e["tool"] == "move_joints" and "wrist_roll" in e["args"].get("joints", {})
    ]


async def test_without_a_direction_the_wrist_does_not_turn():
    """Issue #733: the base turns toward the new place; the wrist stays as it is."""
    tools, task = await picked()
    try:
        await tools.call("move_to", x_cm=SPOT[0], y_cm=SPOT[1] + 7, z_cm=8.5, tool_angle_deg=180)
        roll = tools.arm.read_joints()["wrist_roll"]
        n = len(tools.calls.entries)
        r = await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1] + 8)
    finally:
        task.cancel()
    assert r["result"] == "placed"
    assert not wrist_targets(tools, n)  # no turn, and no turn back
    assert [s["step"][:3] for s in r["steps"]] == ["2/5", "3/5", "4/5", "5/5"]
    assert r["turned_deg"] is None
    assert tools.arm.read_joints()["wrist_roll"] == pytest.approx(roll, abs=1.0)


async def test_keep_direction_keeps_it_and_turns_the_wrist_back():
    """The base turns toward the new place; the wrist turns back by as much, and after the
    place it turns back to where it was (issue #733)."""
    tools, task = await picked()
    try:
        before = jaw_yaw(tools)
        await tools.call("move_to", x_cm=SPOT[0], y_cm=SPOT[1] + 7, z_cm=8.5, tool_angle_deg=180)
        assert abs(jaw_yaw(tools) - before) > 10  # the base's turn turned it
        roll = tools.arm.read_joints()["wrist_roll"]
        n = len(tools.calls.entries)
        r = await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1] + 8, keep_direction=True)
    finally:
        task.cancel()
    assert r["result"] == "placed"
    assert abs(r["turned_deg"]) < 2
    assert "turned" not in r["message"]
    targets = wrist_targets(tools, n)
    assert abs(targets[0] - roll) > 5  # step 1 turned it
    assert targets[-1] == pytest.approx(roll, abs=0.5)  # step 6 turned it back
    assert r["steps"][-1]["step"].startswith("6/6 turn the wrist back")
    assert tools.arm.read_joints()["wrist_roll"] == pytest.approx(roll, abs=1.0)


async def test_the_turn_is_the_shortest_one():
    """The jaws look the same after 180°: a direction 170° away is a turn of about 10°."""
    tools, task = await picked()
    try:
        roll = tools.arm.read_joints()["wrist_roll"]
        tools.held["yaw_deg"] = jaw_yaw(tools) + 170.0
        n = len(tools.calls.entries)
        r = await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1], keep_direction=True)
    finally:
        task.cancel()
    assert r["result"] == "placed"
    targets = wrist_targets(tools, n)
    assert 5 < abs(targets[0] - roll) < 20
    assert abs(r["turned_deg"]) < 2  # the same jaw direction


async def test_turn_deg_turns_it_more():
    tools, task = await picked()
    try:
        roll = tools.arm.read_joints()["wrist_roll"]
        n = len(tools.calls.entries)
        r = await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1], turn_deg=30)
        down = next(s for s in r["steps"] if s["step"].startswith("3/6"))
        assert down["result"] in ("arrived", "stopped_short")
    finally:
        task.cancel()
    assert abs(r["turned_deg"]) < 2  # turned as asked: 30° from its direction at the pick
    assert 25 < abs(wrist_targets(tools, n)[0] - roll) < 35
    assert tools.arm.read_joints()["wrist_roll"] == pytest.approx(roll, abs=1.0)  # back


async def test_a_wrist_at_its_limit_says_how_much_the_object_is_turned():
    tools, task = await picked()
    try:
        lim = tools.arm.limits["wrist_roll"]
        narrow = {"wrist_roll": type(lim)(-5.0, 5.0)}  # this wrist can't turn 60°
        tools.arm.limits = dict(tools.arm.limits) | narrow
        r = await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1], turn_deg=60)
    finally:
        task.cancel()
    assert r["result"] == "placed"
    assert abs(r["turned_deg"]) > 40
    assert f"turned {r['turned_deg']:+.0f}°" in r["message"]


async def test_nothing_in_the_gripper_is_refused_before_anything_moves():
    tools, task = await make()  # the fake jaws shut all the way: nothing held
    try:
        await near_the_spot(tools)
        await tools.call("gripper", open_pct=0)
        before = tools.arm.read_joints()
        with pytest.raises(Refused, match="nothing in the gripper"):
            await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1])
        assert tools.arm.read_joints() == before
    finally:
        task.cancel()


async def test_without_a_pick_it_needs_the_height():
    tools, task = await make(holding_arm())
    try:
        await near_the_spot(tools)
        await tools.call("gripper", open_pct=0)  # closed by hand on something
        before = tools.arm.read_joints()
        with pytest.raises(Refused, match="Give height_cm"):
            await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1])
        assert tools.arm.read_joints() == before
        r = await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1], height_cm=2.5)
    finally:
        task.cancel()
    assert r["result"] == "placed"


async def test_too_far_and_out_of_reach_are_refused_before_anything_moves():
    tools, task = await picked()
    try:
        before = tools.arm.read_joints()
        with pytest.raises(Refused, match="move_to near it first"):
            await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1] - 15)
        tools.limits = type(tools.limits)(max_move_cm=1000, **FAST)
        with pytest.raises(Refused, match="can't put it down"):
            await tools.call("place_at", x_cm=60, y_cm=0)
        with pytest.raises(Refused, match="0–15 cm tall"):
            await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1], below_cm=-1)
        with pytest.raises(Refused):
            await tools.call("place_at", x_cm=float("nan"), y_cm=0)
        assert tools.arm.read_joints() == before
        assert tools.held is not None  # still holding it
    finally:
        task.cancel()


class StopsShortGoingDown(CubeInTheJaws):
    """The arm hangs far above the place once it is low (something under it)."""

    blocked = False

    def read_measured(self) -> dict[str, float]:
        joints = self.read_joints()
        if self.blocked:
            return joints | {"shoulder_lift": joints["shoulder_lift"] - 12.0}
        return joints


async def test_far_from_the_place_it_does_not_open_the_gripper():
    probe = FakeArm()
    lo, hi = probe.limits["gripper"].low + 3, probe.limits["gripper"].high - 3
    arm = StopsShortGoingDown(stop_deg=lo + (hi - lo) * 0.3)
    tools, task = await make(arm)
    try:
        await near_the_spot(tools)
        await tools.call("pick_at", x_cm=SPOT[0], y_cm=SPOT[1])
        arm.blocked = True
        n = len(tools.calls.entries)
        r = await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1])
    finally:
        task.cancel()
    assert r["result"] == "not_placed" and "did not open the gripper" in r["message"]
    assert not [e for e in tools.calls.entries[n:] if e["tool"] == "gripper"]
    assert tools.held is not None


async def test_a_way_down_that_stops_1_cm_high_does_not_open_the_gripper():
    """Issue #733: the wrist camera's holder sits on the cup's edge, 1 cm above the place. The
    total miss (1 cm) is under pick_off_cm, but the height alone keeps the gripper closed."""
    tools, task = await picked()
    try:
        move_to = tools.move_to

        async def held_up(**args) -> dict:
            r = await move_to(**args)
            if args["z_cm"] < 4:  # step 3, the way down (above is 6 cm higher)
                p = r["gripper_point_cm"]
                r |= {"gripper_point_cm": p | {"z": p["z"] + 1.0}, "off_by_cm": 1.0}
            return r

        tools.move_to = held_up
        n = len(tools.calls.entries)
        r = await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1])
    finally:
        task.cancel()
    assert r["result"] == "not_placed"
    assert "above the place" in r["message"] and "still in it" in r["message"]
    assert "wrist camera's holder" in r["message"]
    assert not [e for e in tools.calls.entries[n:] if e["tool"] == "gripper"]
    assert tools.held is not None
    assert tools._gripper_pct(tools.arm.read_joints()["gripper"]) < 40  # still closed on it


async def test_stop_mid_place_ends_it_there():
    tools, task = await picked()
    try:
        tools.limits = type(tools.limits)(deg_per_s=20)  # slow, so STOP lands mid-place
        place = asyncio.create_task(tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1] + 6))
        await asyncio.sleep(0.5)
        tools.loop.stop()  # STOP on any page
        r = await place
    finally:
        task.cancel()
    assert r["result"] == "stopped" and "Don't move again" in r["message"]
    assert len(r["steps"]) < 5


async def test_one_controller_at_a_time():
    tools, task = await picked()
    try:
        tools.control["ws"] = object()  # an Arm Control page drives the arm
        with pytest.raises(Refused, match="a person has control"):
            await tools.call("place_at", x_cm=SPOT[0], y_cm=SPOT[1])
    finally:
        task.cancel()


async def test_preview_move_checks_a_pick_and_a_place_and_moves_nothing():
    tools, task = await make(holding_arm())
    try:
        await near_the_spot(tools)
        before = tools.arm.read_joints()
        r = await tools.call(
            "preview_move",
            moves=[
                {"tool": "pick_at", "x_cm": SPOT[0], "y_cm": SPOT[1]},
                {"tool": "place_at", "x_cm": SPOT[0], "y_cm": SPOT[1] + 6, "below_cm": DUPLO_CM},
            ],
        )
        assert tools.arm.read_joints() == before
        assert tools.held is None  # a preview holds nothing
    finally:
        task.cancel()
    assert [m["result"] for m in r["moves"]] == ["would_pick", "would_place"]


async def test_a_program_picks_and_places():
    tools, task = await make(holding_arm())
    try:
        await near_the_spot(tools)
        code = (
            f"held = pick_at({SPOT[0]}, {SPOT[1]})['result']\n"
            f"result = [held, place_at({SPOT[0]}, {SPOT[1] + 6}, below_cm=0)['result']]"
        )
        r = await create_mcp_server(tools).call_tool("run_program", {"code": code})
        out = json.loads(r.content[0].text)
    finally:
        task.cancel()
    assert out["result"] == "done", out
    assert out["value"] == ["holding", "placed"]
