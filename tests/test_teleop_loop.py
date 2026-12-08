import math
from pathlib import Path

from lab_os.robots.fake import FakeArm
from lab_os.teleop.loop import InputState, Motion, TeleopLoop
from lab_os.teleop.messages import parse_frame
from lab_os.teleop.recording import Recorder, read_recording

DT = 0.02
SAMPLE = Path(__file__).parent / "fixtures" / "sample_clutch.jsonl"


def msg(x=0.0, grip=0.0, a=False):
    return {
        "type": "xr_input",
        "t": 0,
        "hands": {
            "right": {
                "pos": [x, 1.0, 0.0],
                "quat": [0, 0, 0, 1],
                "grip": grip,
                "trigger": 0.0,
                "buttons": {"a": a},
            }
        },
    }


def make_loop():
    arm = FakeArm()
    arm.connect()
    return TeleopLoop(arm=arm, inputs=InputState(), speed_scale=1.0), arm


def feed(loop, raw, now):
    loop.inputs.update(parse_frame(raw), now=now)
    loop.step(now, DT)


def test_follows_while_clutched():
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    for i in range(1, 100):
        feed(loop, msg(x=0.1, grip=1.0), now=i * DT)
    assert arm.read_joints()["shoulder_pan"] > 15  # hand right → pan toward the arm's right


def test_stale_input_freezes_and_needs_new_press():
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    loop.step(1.0, DT)  # nothing new for 1 s → dead-man
    assert loop.frozen and arm.stopped
    feed(loop, msg(x=0.2, grip=1.0), now=1.1)  # data back, grip still held: stay frozen
    assert loop.frozen and arm.read_joints()["shoulder_pan"] == 0.0
    feed(loop, msg(x=0.2, grip=0.0), now=1.12)
    feed(loop, msg(x=0.2, grip=1.0), now=1.14)  # fresh press → resume from current pose
    assert not loop.frozen and not arm.stopped
    assert arm.read_joints()["shoulder_pan"] == 0.0


def test_disconnect_freezes():
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    loop.inputs.disconnect()
    loop.step(0.02, DT)
    assert loop.frozen and arm.stopped


def test_stop_button_freezes():
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    feed(loop, msg(x=0.1, grip=1.0, a=True), now=0.02)
    assert loop.frozen and arm.stopped


# ---------- a stop command that fails (issue #623) ----------


def break_stop(arm):
    """The arm's stop command fails until the returned function is called."""
    works = arm.stop

    def broken():
        raise OSError("the USB just went")

    arm.stop = broken

    def repair():
        arm.stop = works

    return repair


def test_a_failed_stop_is_not_confirmed_and_a_second_stop_tries_again(caplog):
    caplog.set_level("INFO")
    loop, arm = make_loop()
    sent = []
    loop.on_command = lambda m: sent.append(m["type"])
    feed(loop, msg(grip=1.0), now=0.0)
    feed(loop, msg(x=0.1, grip=1.0), now=0.02)
    repair = break_stop(arm)
    loop.stop()
    s = loop.status()
    assert s["frozen"] and s["stop_failed"]  # nothing drives it, but it may still move
    assert "arm_stop" not in sent and not arm.stopped
    assert "STOP not confirmed" in caplog.text
    loop.stop()  # fails again: still not confirmed
    assert loop.status()["stop_failed"]
    feed(loop, msg(x=0.2, grip=1.0), now=0.04)  # the grip is still held: nothing moves
    assert loop.frozen and loop.stop_failed
    repair()
    loop.stop()
    s = loop.status()
    assert s["frozen"] and not s["stop_failed"] and arm.stopped
    assert sent[-1] == "arm_stop" and "the stop command worked now" in caplog.text


def test_a_second_press_of_a_tries_the_stop_again():
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    repair = break_stop(arm)
    feed(loop, msg(grip=1.0, a=True), now=0.02)
    assert loop.stop_failed
    repair()
    feed(loop, msg(grip=1.0, a=True), now=0.04)  # A is still down: the same press
    assert loop.stop_failed
    feed(loop, msg(grip=1.0), now=0.06)
    feed(loop, msg(grip=1.0, a=True), now=0.08)
    assert loop.frozen and not loop.stop_failed and arm.stopped
    n = arm.log.count(("stop", {}, 0.0))
    feed(loop, msg(grip=1.0, a=True), now=0.10)
    assert arm.log.count(("stop", {}, 0.0)) == n  # one command for each press


def test_a_failed_dead_man_stop_is_not_confirmed_and_driving_again_clears_it():
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    feed(loop, msg(x=0.1, grip=1.0), now=0.02)
    break_stop(arm)
    loop.step(1.0, DT)  # the input stopped
    assert loop.stop_failed
    feed(loop, msg(), now=1.1)
    feed(loop, msg(grip=1.0), now=1.2)
    feed(loop, msg(x=0.1, grip=1.0), now=1.3)
    assert not loop.frozen and not loop.status()["stop_failed"]


def test_a_reconnect_clears_a_stop_that_failed():
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    break_stop(arm)
    loop.stop()
    arm.plugged = False
    loop.check_link(10.0, force=True)
    loop.stop()  # disconnected: nothing can be sent, so it is still not confirmed
    assert not loop.arm_connected and loop.stop_failed
    arm.plugged = True
    loop.check_link(20.0, force=True)
    assert loop.arm_connected and loop.frozen and not loop.stop_failed


def test_sample_recording_replays_through_the_loop():
    """The shipped sample: arm moves while clutched, ignores the hand while released."""
    loop, arm = make_loop()
    pan_at = {}
    for dt, raw in read_recording(SAMPLE):
        if raw["type"] != "xr_input":
            continue
        feed(loop, raw, now=dt)
        pan_at[round(dt, 2)] = arm.read_joints()["shoulder_pan"]
    assert pan_at[3.5] > 15  # moved right while clutched
    assert arm.read_joints()["gripper"] < 5  # trigger closed the gripper
    assert pan_at[5.0] == pan_at[3.9]  # hand moved back while released: arm held still
    assert pan_at[7.0] < pan_at[5.0] - 15  # second clutch: moved left


def test_recorder_round_trip(tmp_path):
    path = tmp_path / "rec" / "a.jsonl"
    rec = Recorder(path)
    rec.write(msg(grip=1.0))
    rec.write({"type": "session_end"})
    rec.close()
    entries = read_recording(path)
    assert [m["type"] for _, m in entries] == ["xr_input", "session_end"]
    assert entries[0][0] <= entries[1][0]


def test_command_messages_are_exactly_what_the_driver_got():
    received = []

    class SpyArm(FakeArm):
        def move_joints(self, targets, speed_scale):
            received.append((dict(targets), speed_scale))
            super().move_joints(targets, speed_scale)

    arm = SpyArm()
    arm.connect()
    sent = []
    loop = TeleopLoop(arm=arm, inputs=InputState(), speed_scale=0.4, on_command=sent.append)
    feed(loop, msg(grip=0.0), now=0.0)
    for i in range(1, 30):
        feed(loop, msg(x=0.05, grip=1.0), now=i * DT)
    loop.inputs.disconnect()
    loop.step(1.0, DT)  # → arm_stop
    feed(loop, msg(x=0.05, grip=0.0), now=1.02)
    feed(loop, msg(x=0.05, grip=1.0), now=1.04)  # fresh press → arm_resume + command
    commands = [m for m in sent if m["type"] == "arm_command"]
    assert [(m["joints"], m["speed_scale"]) for m in commands] == received
    assert [m["seq"] for m in sent] == list(range(1, len(sent) + 1))
    kinds = [m["type"] for m in sent]
    assert kinds[-3:] == ["arm_stop", "arm_resume", "arm_command"]
    assert loop.status()["last_command"] == commands[-1]
    assert loop.status()["arm"] == {
        "name": "fake-arm",
        "model": "so101",
        "connected": True,
        "problem": None,
    }


def test_commands_stay_inside_soft_limits():
    loop, arm = make_loop()
    sent = []
    loop.on_command = sent.append
    loop.mapper.config.deg_per_m = 5000.0  # absurd gain: the hand asks for far beyond the limits
    feed(loop, msg(grip=1.0), now=0.0)
    for i in range(1, 200):
        feed(loop, msg(x=0.5, grip=1.0), now=i * DT)
    margin = loop.mapper.config.limit_margin_deg
    for m in sent:
        if m["type"] != "arm_command":
            continue
        for j, v in m["joints"].items():
            lim = arm.limits[j]
            assert lim.low + margin - 1e-9 <= v <= lim.high - margin + 1e-9 or j == "gripper"
        assert m["joints"] == m["driver_joints"]  # the driver never had to clamp
    assert loop.last_command["joints"]["shoulder_pan"] == arm.limits["shoulder_pan"].high - margin


async def test_loop_survives_a_failing_arm():
    import asyncio

    class FlakyArm(FakeArm):
        def read_joints(self):
            raise TimeoutError("arm not answering")

    arm = FlakyArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState(), rate_hz=200)
    loop.inputs.update(parse_frame(msg(grip=1.0)))
    task = asyncio.create_task(loop.run())
    await asyncio.sleep(0.05)
    assert not task.done()  # still running
    assert loop.frozen
    task.cancel()


def test_connected_but_no_frame_yet_just_freezes():
    loop, _ = make_loop()
    loop.inputs.connected = True  # e.g. a page said hello but sent no input yet
    loop.inputs.received_at = 0.0
    loop.step(0.0, 0.02)  # must not raise
    assert loop.frozen


# --- AI motions (lab_os.tools.robot drives the loop through these) ---


async def test_motion_follows_the_path_at_the_capped_speed():
    from lab_os.teleop.loop import Motion

    loop, _ = make_loop()
    loop.speed_scale = 0.5
    start = loop.arm.read_joints()["shoulder_pan"]
    m = Motion(path=[{"shoulder_pan": start + 10}, {"shoulder_pan": start + 20}], deg_per_s=60)
    loop.start_motion(m)
    assert loop.motion_active
    loop.step(0.0, 0.1)  # 60 °/s × 0.5 × 0.1 s = 3°
    assert abs(loop.arm.read_joints()["shoulder_pan"] - (start + 3)) < 1e-6
    for _ in range(10):
        loop.step(0.0, 0.1)
    assert m.result == "arrived" and m.done.is_set()
    assert abs(loop.arm.read_joints()["shoulder_pan"] - (start + 20)) < 1e-6
    assert not loop.motion_active
    loop.step(0.0, 0.1)  # no input afterwards: the arm is held still
    assert loop.frozen


async def test_a_motion_holds_its_last_waypoint_before_finishing():
    """The freeze after a move holds where the motors are; holding the target a little longer
    first lets trailing servos catch up (GOTCHAS 2026-11-10)."""
    from lab_os.teleop.loop import Motion

    loop, _ = make_loop()
    start = loop.arm.read_joints()["shoulder_pan"]
    m = Motion(path=[{"shoulder_pan": start + 1}], deg_per_s=60, hold_s=0.3)
    loop.start_motion(m)
    loop.step(0.0, 0.1)  # reaches the waypoint
    assert m.result is None and loop.motion_active
    for _ in range(3):
        loop.step(0.0, 0.1)  # still sending the target
        assert not loop.frozen
    loop.step(0.0, 0.1)
    assert m.result == "arrived" and not loop.motion_active


async def test_all_joints_of_a_motion_arrive_together():
    from lab_os.teleop.loop import Motion

    loop, _ = make_loop()
    j0 = loop.arm.read_joints()
    loop.start_motion(
        Motion(
            path=[{"shoulder_pan": j0["shoulder_pan"] + 20, "elbow_flex": j0["elbow_flex"] + 10}]
        )
    )
    loop.speed_scale = 1.0
    loop.step(0.0, 0.1)  # the furthest joint moves 6°, the other in proportion (3°)
    j = loop.arm.read_joints()
    assert abs(j["shoulder_pan"] - j0["shoulder_pan"] - 6) < 1e-6
    assert abs(j["elbow_flex"] - j0["elbow_flex"] - 3) < 1e-6


async def test_stop_ends_a_motion():
    from lab_os.teleop.loop import Motion

    loop, _ = make_loop()
    m = Motion(path=[{"shoulder_pan": 40.0}])
    loop.start_motion(m)
    loop.step(0.0, 0.1)
    loop.stop()
    assert m.result == "stopped" and not loop.motion_active
    before = loop.arm.read_joints()
    loop.step(0.0, 0.1)
    assert loop.arm.read_joints() == before


# ---------- the arm's USB unplugged and plugged back in (quick job 27) ----------


def test_unplugged_arm_freezes_and_shows_disconnected():
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    for i in range(1, 20):
        feed(loop, msg(x=0.05 * i / 20, grip=1.0), now=i * DT)
    assert not loop.frozen and loop.status()["clutch"]
    arm.plugged = False
    loop.check_link(1.0)
    assert not loop.arm_connected and loop.frozen
    s = loop.status()
    assert s["arm"]["connected"] is False and "unplugged" in s["arm"]["problem"]
    assert not s["clutch"]  # teleop no longer "following"
    assert s["joints"]  # the last reading, so the 3D view stays where it was
    feed(loop, msg(x=0.3, grip=1.0), now=1.02)  # input while it's gone: ignored, no error
    assert loop.frozen


def test_replugged_arm_reconnects_and_needs_a_fresh_grab():
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    arm.plugged = False
    loop.check_link(1.0)
    loop.check_link(1.5)  # still gone: nothing
    assert not loop.arm_connected
    arm.plugged = True
    loop.check_link(1.6)  # sooner than reconnect_s: not yet
    assert not loop.arm_connected
    loop.check_link(2.0)
    assert loop.arm_connected and arm.connected and loop.arm_problem is None
    assert loop.frozen  # held where it is
    pan = arm.read_joints()["shoulder_pan"]
    feed(loop, msg(x=0.2, grip=1.0), now=2.02)  # the grip still held from before: no move
    assert loop.frozen and arm.read_joints()["shoulder_pan"] == pan
    feed(loop, msg(x=0.2, grip=0.0), now=2.04)
    for i in range(1, 20):
        feed(loop, msg(x=0.2 + 0.1 * i / 20, grip=1.0), now=2.04 + i * DT)
    assert not loop.frozen and arm.read_joints()["shoulder_pan"] != pan


def test_a_port_taken_meanwhile_is_not_reopened():
    from lab_os.devices import InUse

    loop, arm = make_loop()
    arm.plugged = False
    loop.check_link(1.0)
    arm.plugged = True
    taken = [True]

    def connect():
        if taken[0]:
            raise InUse("so101-green is in use by lelab (pid 42): one program per port.")
        arm.connected = True

    arm.connect = connect
    loop.check_link(2.0)
    assert not loop.arm_connected and "lelab" in loop.arm_problem
    taken[0] = False  # LeLab let go: the next try reopens it
    loop.check_link(3.0)
    assert loop.arm_connected


def test_an_arm_lent_to_another_program_stays_closed_until_taken_back():
    """Issue #541: the trained policy gets the arm's port. The brain closes it without writing (the
    torque stays on), never reopens it while lent, and reopens it after take_back()."""
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    loop.lend("The trained policy has it now.")
    assert not loop.arm_connected and not arm.connected and loop.frozen
    s = loop.status()
    assert s["arm"]["connected"] is False and s["arm"]["problem"].startswith("The trained policy")
    for t in (5.0, 10.0, 15.0):  # plugged in, but lent: never reopened
        loop.check_link(t)
    assert not loop.arm_connected
    try:
        loop.start_motion(Motion(path=[{"shoulder_pan": 0.0}]))
    except RuntimeError:
        pass
    else:
        raise AssertionError("a move started on a lent arm")
    loop.take_back()
    loop.check_link(15.1)
    assert loop.arm_connected and arm.connected and loop.arm_problem is None
    assert loop.frozen  # held where it is until a fresh grab


def test_an_ai_move_ends_disconnected():
    from lab_os.teleop.loop import Motion

    loop, arm = make_loop()
    motion = Motion(path=[{"shoulder_pan": 40.0}], deg_per_s=10.0)
    loop.start_motion(motion)
    loop.step(0.0, DT)
    arm.plugged = False
    loop.check_link(1.0)
    assert motion.result == "disconnected" and not loop.motion_active
    try:
        loop.start_motion(Motion(path=[{"shoulder_pan": 0.0}]))
    except RuntimeError as e:
        assert "disconnected" in str(e)
    else:
        raise AssertionError("a move started on a disconnected arm")


def test_arms_that_cant_tell_are_left_alone():
    loop, arm = make_loop()
    del_attr = type("NoUsb", (), {})  # an arm without port_present (the xArm today)
    loop.arm = del_attr()
    loop.check_link(1.0, force=True)
    assert loop.arm_connected


def test_lost_tracking_freezes_until_a_new_grab():
    """Issue #628: the messages keep coming, without a position. The status says what to do."""
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    feed(loop, msg(x=0.1, grip=1.0), now=0.02)
    lost = msg(grip=1.0)
    lost["hands"]["right"] |= {"pos": None, "quat": None}
    feed(loop, lost, now=0.04)
    assert loop.frozen and arm.stopped
    held = arm.read_joints()
    for i in range(10):  # tracking is back, the grip still held
        feed(loop, msg(x=0.3, grip=1.0), now=0.06 + i * DT)
    s = loop.status()
    assert s["frozen"] and s["needs_release"] and arm.read_joints() == held
    feed(loop, msg(x=0.3, grip=0.0), now=0.3)
    assert not loop.status()["needs_release"]
    feed(loop, msg(x=0.3, grip=1.0), now=0.32)
    feed(loop, msg(x=0.4, grip=1.0), now=0.34)
    assert not loop.frozen and arm.read_joints()["shoulder_pan"] > held["shoulder_pan"]


def test_a_controller_put_down_with_the_grip_open_freezes_nothing():
    loop, _ = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    feed(loop, msg(grip=0.0), now=0.02)
    feed(loop, {"type": "xr_input", "t": 0, "hands": {}}, now=0.04)
    assert not loop.frozen and not loop.status()["needs_release"]


def test_needs_release_clears_once_the_grip_is_let_go():
    """Quick job 66 (GOTCHAS 2026-11-19): after a freeze, the status said "needs release" until
    the next grab, even with the grip let go: the keys' flag (it clears only with keys) counted
    for a Quest too. Only the input that drives now counts."""
    loop, _ = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    loop.step(1.0, DT)  # dead-man: frozen, both flags set
    feed(loop, msg(grip=1.0), now=1.1)
    assert loop.frozen and loop.status()["needs_release"]  # still held: let go first
    feed(loop, msg(grip=0.0), now=1.12)
    assert loop.frozen and not loop.status()["needs_release"]  # let go: grab again


async def test_a_smooth_motion_starts_slowly_and_slows_down_at_the_end():
    """Moves to a named pose (quick job 118): slow, faster, slow; never above the top speed."""
    from lab_os.teleop.loop import Motion

    loop, _ = make_loop()
    loop.speed_scale = 0.5  # top speed 30 °/s
    start = loop.arm.read_joints()["shoulder_pan"]
    m = Motion(path=[{"shoulder_pan": start + 60}], deg_per_s=60, smooth=True)
    loop.start_motion(m)
    assert m.travel_deg == 60
    speeds, prev = [], start
    for _ in range(400):
        loop.step(0.0, 0.02)
        now = loop.arm.read_joints()["shoulder_pan"]
        speeds.append((now - prev) / 0.02)
        prev = now
        if m.result:
            break
    assert m.result == "arrived"
    assert abs(loop.arm.read_joints()["shoulder_pan"] - (start + 60)) < 1e-6
    moving = [s for s in speeds if s > 0]
    assert max(moving) <= 30 + 1e-6
    assert sum(1 for s in moving if s > 29.9) * 0.02 > 1.0  # the top speed in the middle
    assert moving[0] < 2 and moving[-1] < 5  # slow at the start and at the end
    # 60° / 30 °/s = 2 s, plus 0.5 s for the ramps
    assert 2.4 <= len(moving) * 0.02 <= 2.6


async def test_a_pendulum_motion_swings_gently_at_each_end():
    """The wave (issue #455): each step starts and ends slowly, never above the top speed, and
    turns back without a jump in speed; a step takes π/2 times as long as at the top speed."""
    from lab_os.teleop.loop import Motion

    loop, _ = make_loop()
    loop.speed_scale = 0.5  # top speed 30 °/s
    start = loop.arm.read_joints()["shoulder_pan"]
    path = [{"shoulder_pan": start + 30}, {"shoulder_pan": start}, {"shoulder_pan": start + 30}]
    m = Motion(path=path, deg_per_s=60, pendulum=True)
    loop.start_motion(m)
    speeds, prev = [], start
    for _ in range(1000):
        loop.step(0.0, 0.02)
        now = loop.arm.read_joints()["shoulder_pan"]
        speeds.append((now - prev) / 0.02)
        prev = now
        if m.result:
            break
    assert m.result == "arrived"
    assert abs(loop.arm.read_joints()["shoulder_pan"] - (start + 30)) < 1e-6
    assert max(abs(s) for s in speeds) <= 30 + 1e-6
    assert max(abs(s) for s in speeds) > 29  # the top speed in the middle of a swing
    assert abs(speeds[0]) < 1  # a gentle start
    # no tick changes the speed by more than the cosine allows (π/2 · 30 °/s over 1 s per swing)
    jumps = [abs(b - a) for a, b in zip(speeds, speeds[1:], strict=False) if a or b]
    assert max(jumps) < 2
    moving = len([s for s in speeds if s]) * 0.02
    assert 3 * math.pi / 2 - 0.1 <= moving <= 3 * math.pi / 2 + 0.1  # 90° / 30 °/s × π/2


async def test_stop_ends_a_pendulum_motion():
    from lab_os.teleop.loop import Motion

    loop, _ = make_loop()
    start = loop.arm.read_joints()["shoulder_pan"]
    m = Motion(path=[{"shoulder_pan": start + 30}], deg_per_s=60, pendulum=True)
    loop.start_motion(m)
    for _ in range(10):
        loop.step(0.0, 0.02)
    loop.stop()
    held = loop.arm.read_joints()["shoulder_pan"]
    loop.step(0.0, 0.02)
    assert m.result == "stopped" and loop.arm.read_joints()["shoulder_pan"] == held


async def test_a_smooth_motion_of_nothing_arrives():
    from lab_os.teleop.loop import Motion

    loop, _ = make_loop()
    here = loop.arm.read_joints()["shoulder_pan"]
    m = Motion(path=[{"shoulder_pan": here}], smooth=True)
    loop.start_motion(m)
    loop.step(0.0, 0.02)
    assert m.result == "arrived"


async def test_a_late_arm_loop_goes_in_the_log(caplog):
    """Issue #454: when something holds the event loop, the log says how late the arm loop was
    (`lab-os logs --at` after a lag in the lab)."""
    import asyncio
    import time

    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState())
    loop.on_tick = lambda _l: time.sleep(0.15)  # a handler that blocks the event loop
    task = asyncio.create_task(loop.run())
    await asyncio.sleep(0.4)
    task.cancel()
    assert sum("the arm loop was late by" in r.message for r in caplog.records) == 1


def estimate(**kw):
    """A controller that the headset's cameras do not see: its position is an estimate."""
    raw = msg(**kw)
    raw["hands"]["right"]["estimated"] = True
    return raw


def follow_then_estimate(gap_s, x_estimate=0.4):
    """Hold the grip, move, then `gap_s` of estimated positions far away. Returns the loop, the
    arm, its joints at the start of the gap and the time after it."""
    loop, arm = make_loop()
    feed(loop, msg(grip=1.0), now=0.0)
    for i in range(1, 50):
        feed(loop, msg(x=0.1, grip=1.0), now=i * DT)
    held, now = arm.read_joints(), 50 * DT
    assert held["shoulder_pan"] > 5
    for _ in range(round(gap_s / DT)):
        feed(loop, estimate(x=x_estimate, grip=1.0), now)
        assert arm.read_joints() == held  # from the first estimate on
        now += DT
    return loop, arm, held, now


def test_a_short_estimate_holds_then_follows_from_the_new_hand_position():
    """Issue #648. The hand moved 50 cm in the gap: the arm does not go there."""
    loop, arm, held, now = follow_then_estimate(0.4)
    s = loop.status()
    assert not s["clutch"] and not s["needs_release"]
    for i in range(10):  # the real position, the grip still held (lighter, but not let go)
        feed(loop, msg(x=0.6, grip=0.5), now + i * DT)
    assert loop.status()["clutch"] and arm.read_joints()["shoulder_pan"] == held["shoulder_pan"]
    for i in range(10, 60):
        feed(loop, msg(x=0.65, grip=0.5), now + i * DT)
    assert math.isclose(arm.read_joints()["shoulder_pan"], held["shoulder_pan"] + 10, abs_tol=0.1)


def test_a_long_estimate_needs_a_new_grab():
    loop, arm, held, now = follow_then_estimate(0.6)
    s = loop.status()
    assert s["frozen"] and s["needs_release"] and arm.stopped  # the box: "Let go of the grip"
    for i in range(20):  # the real position, the grip still held
        feed(loop, msg(x=0.6, grip=1.0), now + i * DT)
    assert loop.status()["needs_release"] and arm.read_joints() == held
    feed(loop, msg(x=0.6), now + 0.5)
    assert not loop.status()["needs_release"]
    feed(loop, msg(x=0.6, grip=1.0), now + 0.52)
    feed(loop, msg(x=0.7, grip=1.0), now + 0.54)
    assert not loop.frozen and arm.read_joints()["shoulder_pan"] > held["shoulder_pan"]


def test_a_stops_the_arm_while_the_position_is_an_estimate():
    loop, arm, held, now = follow_then_estimate(0.1)
    feed(loop, estimate(grip=1.0, a=True), now)
    assert loop.frozen and arm.stopped
    for i in range(1, 10):  # A let go, the real position back in time: still a new grip
        feed(loop, msg(x=0.6, grip=1.0), now + i * DT)
    assert loop.status()["needs_release"] and arm.read_joints() == held


def test_an_estimate_asks_a_driver_that_goes_on_by_itself_to_hold_once():
    loop, arm = make_loop()
    holds = []
    arm.hold = lambda: holds.append(1)
    feed(loop, msg(grip=1.0), now=0.0)
    for i in range(1, 6):
        feed(loop, estimate(grip=1.0), now=i * DT)
    assert holds == [1] and not loop.frozen
