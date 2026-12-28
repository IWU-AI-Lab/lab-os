"""The motion executor and the simulated arm (issue #779): an AI's move that changes its target
during the move, on the simulated arm only. No hardware. `Clock` drives the arm's servos; the
tests of a plan step it without the thread."""

import asyncio
import contextlib
import math
import random
import threading
import time

import pytest

from lab_os.asker import AI_TOOL, PROGRAM_RUN, Asker
from lab_os.kinematics import IK_JOINTS, _exact_task, _task, so101_kinematics, solve_ik
from lab_os.motion_rules import MotionRules
from lab_os.permissions import PERMISSIONS, READ_ONLY
from lab_os.plugins.so101.driver import SO101Arm
from lab_os.robots import simulated
from lab_os.robots.fake import SO101_JOINTS, SO101_READY, FakeArm, so101_limits
from lab_os.robots.simulated import SimulatedArm
from lab_os.stops import AI, MARKS
from lab_os.teleop import executor as ex
from lab_os.teleop.cli import software_arms
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.tools import robot
from lab_os.tools.calllog import CallLog
from lab_os.tools.robot import Refused, RobotTools

SPEED = 30.0  # °/s: the lab's AI moves

needs_ruckig = pytest.mark.skipif(ex.ruckig is None, reason="no Ruckig for this computer")


@pytest.fixture(autouse=True)
def _no_marks():
    MARKS.clear()
    yield
    MARKS.clear()


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


# ---------- the simulated arm ----------


def sim_arm() -> tuple[SimulatedArm, Clock]:
    clock = Clock()
    arm = SimulatedArm(clock=clock)
    arm.connect()
    return arm, clock


def test_the_simulated_servos_are_late_and_keep_their_limits():
    arm, clock = sim_arm()
    start = arm.read_measured()["shoulder_pan"]
    arm.move_joints({"shoulder_pan": start + 60}, 1.0)
    assert arm.read_joints()["shoulder_pan"] == start + 60  # where it was told to be
    clock.t += simulated.DELAY_S - 0.002
    assert arm.read_measured()["shoulder_pan"] == start  # nothing yet
    at, speed, top = start, 0.0, 0.0
    for _ in range(100):
        clock.t += 0.005
        now = arm.read_measured()["shoulder_pan"]
        v = (now - at) / 0.005
        assert abs(v - speed) / 0.005 <= simulated.MAX_ACCEL * 1.05
        at, speed, top = now, v, max(top, v)
    assert 200 < top <= simulated.MAX_SPEED * 1.001
    assert at == pytest.approx(start + 60, abs=0.01)


def test_the_loaded_joints_hang_2_to_3_degrees_low():
    arm, clock = sim_arm()
    arm.move_joints(arm.read_joints(), 1.0)
    clock.t += 3
    low = {j: arm.read_measured()[j] - arm.read_joints()[j] for j in SO101_JOINTS}
    assert 2 <= low["shoulder_lift"] <= 3 and 2 <= low["elbow_flex"] <= 3
    assert all(abs(v) < 0.01 for j, v in low.items() if j not in ("shoulder_lift", "elbow_flex"))


def test_a_stop_holds_where_the_motors_are_and_hold_goal_keeps_the_target():
    arm, clock = sim_arm()
    arm.move_joints({"shoulder_pan": 40}, 1.0)
    clock.t += 0.12
    here = arm.read_measured()["shoulder_pan"]
    arm.stop()
    assert 0 < here < 40 and arm.commanded_joints()["shoulder_pan"] == here
    arm.move_joints({"shoulder_pan": 40}, 1.0)  # stopped: not taken
    assert arm.commanded_joints()["shoulder_pan"] == here
    arm.resume()
    arm.move_joints({"shoulder_pan": 20}, 1.0)
    arm.hold_goal()
    clock.t += 2
    assert arm.stopped and arm.read_joints()["shoulder_pan"] == pytest.approx(20, abs=0.01)


def test_the_brain_s_software_arms_are_simulated_ones():
    for make in software_arms().values():
        assert isinstance(make("x"), SimulatedArm)


# ---------- the plan (no thread) ----------


def run_plan(state, path, limit=SPEED, steps=100_000):
    """Every command of a plan, and its last state."""
    follow, out = ex._Follow(SO101_JOINTS, state, path), []
    for _ in range(steps):
        over = follow.step(limit() if callable(limit) else limit)
        out.append(follow.state)
        if over:
            break
    return out


def still(**joints) -> ex.State:
    return ex.State([joints.get(j, 0.0) for j in SO101_JOINTS], [0.0] * 6, [0.0] * 6)


def check_limits(rows: list[list[float]], limit: float) -> None:
    dt = ex.DT
    for a, b in zip(rows, rows[1:], strict=False):
        assert max(abs(y - x) for x, y in zip(a, b, strict=True)) / dt <= limit * (1 + 1e-6)
    for a, b, c, d in zip(rows, rows[1:], rows[2:], rows[3:], strict=False):
        jerk = max(abs(q - 3 * r + 3 * s - t) for q, r, s, t in zip(d, c, b, a, strict=True))
        assert jerk / dt**3 <= ex.MAX_JERK * (1 + 1e-6)


@needs_ruckig
def test_the_limits_hold_at_many_random_new_targets():
    rnd = random.Random(779)
    for _ in range(60):
        limit = rnd.choice([5.0, 30.0, 60.0])
        state = still()
        rows = [state.p] * 3
        for last in (False, False, True):
            names = rnd.sample(SO101_JOINTS, rnd.randint(1, 6))
            path = [{j: rnd.uniform(-40, 40) for j in names}]
            if rnd.random() < 0.5:  # a line with a bend
                now = dict(zip(SO101_JOINTS, state.p, strict=True))
                way = {j: (rnd.uniform(-6, 6), rnd.uniform(-0.4, 0.4)) for j in IK_JOINTS}
                path = [
                    {j: now[j] + a * k + b * k * k for j, (a, b) in way.items()}
                    for k in (1, 2, 3, 4)
                ]
            done = run_plan(state, path, limit, 100_000 if last else rnd.randint(1, 120))
            rows += [s.p for s in done]
            state = done[-1]
        check_limits(rows, limit)
        end = dict(zip(SO101_JOINTS, state.p, strict=True))
        assert all(end[j] == pytest.approx(v, abs=1e-6) for j, v in path[-1].items())
        assert state.speed < 1e-6


@needs_ruckig
def test_a_new_target_the_other_way_turns_with_no_stop_of_the_whole_arm():
    state = run_plan(still(), [{"shoulder_pan": 40.0}], steps=60)[-1]
    rows = run_plan(state, [{"elbow_flex": 30.0}])
    assert min(s.speed for s in rows[:40]) > 5  # one joint slows down, the other one starts


@needs_ruckig
def test_a_brake_from_30_degrees_a_second_takes_about_0_2_seconds():
    state = run_plan(still(), [{"shoulder_pan": 40.0}], steps=60)[-1]
    assert state.speed == pytest.approx(SPEED, rel=0.01)
    rows = run_plan(state, [])
    assert 0.15 <= len(rows) * ex.DT <= 0.25
    assert rows[-1].speed < 1e-6 and rows[-1].p[0] - state.p[0] < 4


@needs_ruckig
def test_a_lower_speed_limit_works_during_a_move():
    limits = iter([SPEED] * 60)
    rows = run_plan(still(), [{"shoulder_pan": 40.0}], lambda: next(limits, 12.0))
    speeds = [s.speed for s in rows]
    assert max(speeds[:60]) > 29 and max(speeds[60 + 30 :]) <= 12 * (1 + 1e-6)
    check_limits([s.p for s in rows], SPEED)
    assert rows[-1].p[0] == pytest.approx(40.0)
    assert all(b.p[0] >= a.p[0] - 1e-9 for a, b in zip(rows, rows[1:], strict=False))  # never back


def test_the_exact_slopes_of_the_solver_are_the_measured_ones():
    kin, rnd = so101_kinematics(), random.Random(1)
    for _ in range(50):
        q = {j: rnd.uniform(v.low + 5, v.high - 5) for j, v in so101_limits().items()}
        now, cols = _exact_task(kin, q)
        assert now == pytest.approx(_task(kin, q))
        for j, col in zip(IK_JOINTS, cols, strict=True):
            up, down = _task(kin, q | {j: q[j] + 1e-3}), _task(kin, q | {j: q[j] - 1e-3})
            if abs(up[3] - down[3]) < 0.1:  # not at the angle's jump by 360°
                slope = [(a - b) / math.radians(2e-3) for a, b in zip(up, down, strict=True)]
                assert col == pytest.approx(slope, abs=1e-5)


def test_the_exact_solver_gives_the_same_joints():
    kin, q = so101_kinematics(), dict(SO101_READY)
    (x, y, z), angle = kin.fk(q)
    to = (x - 0.02, y + 0.02, z + 0.02)
    a, b = (solve_ik(kin, q, to, angle, so101_limits(), 80, exact=e) for e in (False, True))
    assert all(a[j] == pytest.approx(b[j], abs=0.05) for j in IK_JOINTS)


# ---------- a real arm never gets there ----------


def test_a_real_arm_never_uses_the_executor(monkeypatch):
    real = SO101Arm(name="so101-white", allow_motion=True)
    assert not ex.can_use(real) and not ex.can_use(FakeArm())
    for arm in (real, FakeArm(name="so101-white")):
        with pytest.raises(ex.NotSimulated):
            ex.Executor(arm, lambda: 1.0)
        # also when somebody asks the loop directly, or changes the check
        loop = TeleopLoop(arm=arm, inputs=InputState())
        monkeypatch.setattr(robot, "can_use", lambda _arm: True)
        with pytest.raises(ex.NotSimulated):
            loop.start_goal(ex.Goal(path=[{"shoulder_pan": 10.0}]))
        assert loop.executor is None and not loop.motion_active


@needs_ruckig
async def test_a_new_arm_never_gets_the_simulated_arm_s_goal(rig):
    move = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 30}))
    await until(lambda: rig.loop.goal_active)
    new = FakeArm(name="so101-white")
    new.connect()
    rig.loop.adopt(TeleopLoop(arm=new, inputs=InputState()))
    rig.use_arm()
    assert (await move)["result"] == "stopped"
    assert rig.loop.executor is None and not [x for x in new.log if x[0] == "move"]
    r = await rig.call("move_joints", joints={"shoulder_pan": 2})  # the old way
    assert r["result"] == "arrived" and rig.loop.executor is None


def test_no_ruckig_for_this_computer_means_the_old_way(monkeypatch):
    monkeypatch.setattr(ex, "ruckig", None)
    assert not ex.can_use(SimulatedArm())


# ---------- the AI's move tools ----------


async def until(true, timeout_s: float = 5.0) -> None:
    async with asyncio.timeout(timeout_s):
        while not true():
            await asyncio.sleep(0.002)


@pytest.fixture
async def rig(tmp_path):
    """The simulated arm with its loop and the AI's tools. `rig.sent`: (joints, thread)."""
    arm = SimulatedArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState(), speed_scale=0.5)
    task = asyncio.create_task(loop.run())
    rules = MotionRules(("fake-arm",), True)
    tools = RobotTools(loop, rules, {"ws": None}, calls=CallLog(tmp_path / "calls.jsonl"))
    tools.sent = []
    move = arm.move_joints

    def record(targets, *args, **kw):
        tools.sent.append((dict(targets), threading.current_thread().name))
        move(targets, *args, **kw)

    arm.move_joints = record
    await until(lambda: loop.frozen)
    yield tools
    loop.stop()
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


@needs_ruckig
async def test_a_move_runs_in_the_executor_s_thread_and_arrives(rig):
    r = await rig.call("move_joints", joints={"shoulder_pan": 10})
    assert r["result"] == "arrived"
    assert {name for _, name in rig.sent} == {"executor"}
    assert rig.sent[-1][0]["shoulder_pan"] == pytest.approx(10)
    await until(lambda: rig.loop.frozen)
    assert rig.loop.held_goal["shoulder_pan"] == pytest.approx(10)  # held, not where it hangs
    assert not any(t.name == "executor" for t in threading.enumerate())


@needs_ruckig
async def test_a_new_move_of_the_same_ai_replaces_the_target(rig):
    first = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 30}))
    await until(lambda: len(rig.sent) > 40)
    second = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": -10}))
    r = await asyncio.wait_for(first, 0.2)
    assert r["result"] == "replaced" and rig.loop.goal_active  # at once: the arm still moves
    assert (await second)["result"] == "arrived"
    pans = [q["shoulder_pan"] for q, _ in rig.sent]
    assert max(pans) < 30 and pans[-1] == pytest.approx(-10)
    check_limits([[q[j] for j in SO101_JOINTS] for q, _ in rig.sent], SPEED)


@needs_ruckig
async def test_each_of_the_four_tools_replaces_and_move_to_stays_on_its_line(rig):
    await rig.call("move_to", x_cm=22, y_cm=0, z_cm=8, tool_angle_deg=150)
    rig.sent.clear()
    tasks = []
    for tool, args in (
        ("move_joints", {"joints": {"shoulder_pan": 20}}),
        ("move_to", {"x_cm": 20, "y_cm": 3, "z_cm": 10}),
        ("gripper", {"open_pct": 80}),
        ("go_to_pose", {"name": "ready"}),
    ):
        tasks.append(asyncio.create_task(rig.call(tool, **args)))
        n = len(rig.sent)
        await until(lambda n=n: len(rig.sent) > n + 15)
    results = [(await t)["result"] for t in tasks]
    assert results[:3] == ["replaced"] * 3 and results[3] in ("arrived", "stopped_short")

    a = [v * 100 for v in rig.kin.fk(rig._joints_now())[0]]
    rig.sent.clear()
    move = asyncio.create_task(rig.call("move_to", x_cm=a[0] - 6, y_cm=a[1] + 4, z_cm=a[2] + 3))
    await until(lambda: rig.loop.executor.goal is not None)
    goal = rig.loop.executor.goal
    await goal.done.wait()
    n = len(rig.sent)
    await move
    b = [v * 100 for v in rig.kin.fk(rig.sent[n - 1][0])[0]]
    for q, _ in rig.sent[:n]:
        p = [v * 100 for v in rig.kin.fk(q)[0]]
        f = sum((x - y) * (z - y) for x, y, z in zip(p, a, b, strict=True)) / math.dist(a, b) ** 2
        assert math.dist(p, [y + (z - y) * f for y, z in zip(a, b, strict=True)]) < 0.2


@needs_ruckig
@pytest.mark.parametrize("who", [AI_TOOL, PROGRAM_RUN])
async def test_a_move_of_another_ai_is_refused(rig, who):
    first = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 25}))
    await until(lambda: rig.loop.goal_active)
    token = who.set("other" if who is AI_TOOL else 7)
    try:
        with pytest.raises(Refused, match="another move is still running"):
            await rig.call("move_joints", joints={"shoulder_pan": 0})
    finally:
        who.reset(token)
    assert (await first)["result"] == "arrived"


@needs_ruckig
async def test_a_replaced_pick_at_ends_and_does_not_take_the_arm_back(rig):
    await rig.call("move_to", x_cm=20, y_cm=0, z_cm=9, tool_angle_deg=180)
    pick = asyncio.create_task(rig.call("pick_at", x_cm=20, y_cm=0))
    await until(lambda: rig.loop.goal_active)
    pose = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 15}))
    r = await pick
    assert r["result"] == "replaced" and len(r["steps"]) == 1
    assert "until the user says so" not in r["message"]
    assert (await pose)["result"] == "arrived"
    assert rig.arm.commanded_joints()["shoulder_pan"] == pytest.approx(15)


@needs_ruckig
async def test_pick_at_during_a_move_is_refused_as_before(rig):
    first = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 20}))
    await until(lambda: rig.loop.goal_active)
    with pytest.raises(Refused, match="another move is still running"):
        await rig.call("pick_at", x_cm=20, y_cm=0)
    assert (await first)["result"] == "arrived"


@needs_ruckig
async def test_a_target_below_the_floor_is_refused_and_the_old_one_stays(rig):
    first = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 20}))
    await until(lambda: rig.loop.goal_active)
    with pytest.raises(Refused, match="floor.*goes on to your last target"):
        await rig.call("move_joints", joints={"shoulder_lift": 25}, relative=True)
    assert (await first)["result"] == "arrived"
    assert rig.arm.commanded_joints()["shoulder_pan"] == pytest.approx(20)


@needs_ruckig
async def test_the_planned_path_is_checked_not_only_its_end(rig):
    goal = ex.Goal(path=[{"shoulder_pan": 20.0}], floor_cm=1.0)
    goal.lowest_cm = lambda q: 5.0 - (4.5 if 8 < q["shoulder_pan"] < 12 else 0.0)  # a dip half way
    with pytest.raises(ex.BelowFloor) as e:
        rig.loop.start_goal(goal)
    assert e.value.z_cm == pytest.approx(0.5) and not rig.loop.goal_active and not rig.sent


@needs_ruckig
async def test_the_floor_s_net_stops_a_step_that_the_check_did_not_see(rig):
    goal = ex.Goal(path=[{"shoulder_pan": 20.0}], floor_cm=1.0, lowest_cm=lambda _q: 5.0)
    rig.loop.start_goal(goal)
    goal.lowest_cm = lambda q: 5.0 - q["shoulder_pan"]
    await goal.done.wait()
    assert goal.result == "stopped" and rig.arm.stopped
    assert max(q["shoulder_pan"] for q, _ in rig.sent) <= 4.0


@needs_ruckig
async def test_the_soft_limits_clip_the_goal_and_each_command(rig):
    high = rig.arm.limits["wrist_roll"].high - 3
    rig.limits = rig.limits.__class__(max_joint_change_deg=math.inf, deg_per_s=120)
    r = await rig.call("move_joints", joints={"wrist_roll": 400})
    assert r["clipped"] and rig.sent[-1][0]["wrist_roll"] == pytest.approx(high)
    goal = ex.Goal(path=[{"shoulder_pan": 30.0}], bounds={"shoulder_pan": (-10.0, 6.0)})
    rig.loop.start_goal(goal)
    await goal.done.wait()
    assert max(q["shoulder_pan"] for q, _ in rig.sent) == 6.0
    assert rig.loop.executor.clamped > 0


@needs_ruckig
async def test_the_limit_for_each_move_counts_from_where_the_arm_is_then(rig):
    first = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 30}))
    await until(lambda: rig._joints_now()["shoulder_pan"] > 12)
    at = rig._joints_now()["shoulder_pan"]
    r = await rig.call("move_joints", joints={"shoulder_pan": 90})
    assert (await first)["result"] == "replaced"
    assert at + 29 < rig.sent[-1][0]["shoulder_pan"] < at + 35  # 30° from there, not from 0
    assert any("at most 30°" in c for c in r["clipped"])


# ---------- STOP and the other ends ----------


@needs_ruckig
async def test_stop_ends_the_goal_at_once_and_no_command_comes_after(rig):
    move = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 30}))
    await until(lambda: len(rig.sent) > 30)
    rig.loop.stop()
    n = len(rig.sent)
    assert rig.arm.stopped and not rig.loop.goal_active
    assert (await move)["result"] == "stopped"
    await asyncio.sleep(0.05)
    assert len(rig.sent) == n and rig.loop.held_goal is None


@needs_ruckig
@pytest.mark.parametrize("target", ["fake-arm", AI, "all"])
async def test_the_thread_sees_a_stop_while_the_brain_s_loop_is_busy(rig, target):
    move = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 30}))
    await until(lambda: len(rig.sent) > 30)
    MARKS.press(target)
    n, until_s = len(rig.sent), time.monotonic() + 1
    while not rig.arm.stopped and time.monotonic() < until_s:
        time.sleep(0.001)  # noqa: ASYNC251 — the loop gets no turn
    assert rig.arm.stopped and len(rig.sent) <= n + 1
    assert (await move)["result"] == "stopped"
    with pytest.raises(Refused, match="Resume"):
        await rig.call("move_joints", joints={"shoulder_pan": 0})


@needs_ruckig
async def test_may_drive_taken_away_ends_the_goal(rig):
    taken = {}
    goal = ex.Goal(path=[{"shoulder_pan": 30.0}], asker=Asker("a", lambda: taken))
    rig.loop.start_goal(goal)
    await until(lambda: len(rig.sent) > 20)
    taken[rig.arm.name] = 1
    await asyncio.wait_for(goal.done.wait(), 1)
    assert goal.result == "stopped" and rig.arm.stopped
    await until(lambda: rig.loop.frozen)


@needs_ruckig
async def test_read_only_ends_the_goal(rig):
    """Issue #777: a person makes the arm Read-only for an AI during its move."""
    move = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 30}))
    await until(lambda: len(rig.sent) > 20)
    PERMISSIONS.set_mode(rig.arm.name, READ_ONLY)
    out = await asyncio.wait_for(move, 1)
    assert out["result"] == "stopped" and "Read-only" in str(out["clipped"])
    assert rig.arm.stopped and not MARKS.something


@needs_ruckig
async def test_a_lost_connection_and_the_shutdown_end_the_goal(rig):
    move = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 30}))
    await until(lambda: rig.loop.goal_active)
    rig.arm.plugged = False
    assert (await move)["result"] == "disconnected"
    n = len(rig.sent)
    rig.arm.plugged = True
    await until(lambda: rig.loop.arm_connected)
    assert len(rig.sent) == n and not rig.loop.goal_active  # it does not go on
    move = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 20}))
    await until(lambda: rig.loop.goal_active)
    rig.loop.shut_down("lab-os is shutting down")
    n = len(rig.sent)
    assert (await move)["result"] == "stopped"
    await asyncio.sleep(0.03)
    assert len(rig.sent) == n


@needs_ruckig
async def test_a_brake_ends_the_goal_smoothly_and_the_arm_holds(rig):
    assert not rig.loop.brake()  # nothing moves
    move = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 30}))
    await until(lambda: rig._joints_now()["shoulder_pan"] > 8)
    assert rig.loop.brake()
    assert (await move)["result"] == "braked"
    check_limits([[q[j] for j in SO101_JOINTS] for q, _ in rig.sent], SPEED)
    last = rig.sent[-1][0]["shoulder_pan"]
    await until(lambda: rig.loop.frozen)
    assert last < 15 and rig.loop.held_goal["shoulder_pan"] == last
    assert (await rig.call("move_joints", joints={"shoulder_pan": last - 5}))["result"] == "arrived"


@needs_ruckig
async def test_teleop_cannot_take_the_arm_during_a_goal(rig):
    move = asyncio.create_task(rig.call("move_joints", joints={"shoulder_pan": 15}))
    await until(lambda: rig.loop.goal_active)
    assert rig.who_has_control() == "ai" and rig.loop.motion_active
    rig.loop.release()  # a page that lets go: not this move's end
    assert rig.loop.goal_active
    assert (await move)["result"] == "arrived"
    assert rig.who_has_control() == "free"


@needs_ruckig
async def test_a_failed_step_stops_the_arm(rig, monkeypatch):
    goal = ex.Goal(path=[{"shoulder_pan": 30.0}])
    rig.loop.start_goal(goal)
    await until(lambda: len(rig.sent) > 10)
    monkeypatch.setattr(ex._Follow, "step", lambda *_: 1 / 0)
    await asyncio.wait_for(goal.done.wait(), 1)
    assert goal.result == "stopped" and rig.arm.stopped
