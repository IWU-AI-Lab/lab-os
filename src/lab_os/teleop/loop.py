"""The fixed-rate teleop loop: latest input → mapper → arm, plus the dead-man rule.

Pose input (XRFrame: Quest, glove, ...) goes through the ClutchMapper (IK when the arm has
kinematics); joint input (JointFrame: keyboard/mouse jogging) goes through the JogMapper. Switching
between the two resets both, so nothing carries over.

A third source: a `Motion` from the AI tools (lab_os.tools.robot): joint waypoints followed at a
capped speed. While one runs, the AI tools have control and teleop input is refused (the server
checks `motion_active`); STOP, like every freeze, ends it.

Stopped (issue #750): the loop asks `lab_os.stops` in each tick and at each start of a move. While a
STOP is on for its arm, nothing moves the arm; after Resume, the driver must let go and take the
grip or the keys again.

A simulated arm's AI moves (issue #779): `start_goal` gives a `Goal` to the motion executor
(lab_os.teleop.executor), which steps it in its own thread; the AI's next move can replace it. The
loop collects the goals that ended, sends the messages, and ends the goal on each freeze. The
executor refuses a real arm: its AI moves are always a `Motion`.

The arm's USB (quick job 27): for drivers that can tell (`port_present()`), the loop checks every
`link_check_s` that the port is still there. When it goes: freeze, end any move, let go of the
port without writing (`drop()`), and say so in `status`; teleop input is ignored. When it comes
back under the same /dev/serial/by-id/ name: `connect()` again, the same checks and the same
"goals = where the motors are, then torque" as at startup (a borrowed arm that LeLab took in the
meantime is refused, and tried again later). The clutch must be released and grabbed again.

Two arms at once (preview 3, 2026-11-19): `left` is a second loop for a second arm, driven by the
left controller (its mapper's `hand`), while this one follows the right. Both read the same
`InputState`, so the dead-man rule, one input page at a time and A/X freeze both. The Speed slider,
the venue's 1:1 switch and the mode (relative or 1:1) are passed on to it; each arm's Speed ends at
its own limit. `stop()` stops one arm. The
left arm is pose input only (the Quest page measures the left hand from the left 3D arm, so 1:1
works for it too); jogging and the AI tools drive only this loop's arm. Its `arm_*` messages carry
its own `device` (the pages' ArmFeed tells the two arms apart by it); its state is the `left_arm`
part of `status`.

The speed (issue #776): `speed_scale` is this arm's Speed, up to its limit (`lab_os.speeds`: the
lower of its Max Speed and the Master Max Speed). Keys, AI moves and relative mode follow Speed; 1:1
follows the limit. A lower limit takes Speed down at once, also during a move.

STOP not confirmed (issue #623): when the arm's stop command fails, nothing drives the arm (it is
`frozen`), but it may still move. `stop_failed` says so in `status`, and no `arm_stop` goes out.
STOP (a page's button, A/X) always sends the stop command, also to an arm that is frozen already.

The hold after an AI move (issue #693): when a move arrives, the arm holds the move's last
target (`hold_goal()`, for a driver that has it: the SO-101), not where the motors are. An SO-101's
`stop()` sets the goal to where the motors are: a loaded joint that hangs a little low then hangs
lower below that new goal, and the next move started from there, so the arm lost height with each
move. `held_goal` is that target: the AI tools start their next move from it. Every other freeze
(STOP, the USB, another controller, a lend) is a stop as before and forgets it.

Shutting down (quick job 44): `shut_down()` freezes both arms and, from then on, nothing moves
until the program ends: no AI move starts, teleop and jogging input is ignored, and the USB is not
checked again (a reconnect would switch the torque on). `lab-os serve`'s cleanup then lets go.
"""

import asyncio
import json
import logging
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from lab_os.asker import Asker
from lab_os.permissions import PERMISSIONS, READ_ONLY
from lab_os.robots.base import Arm
from lab_os.speeds import LIMITS, START_SPEED, finite
from lab_os.stops import MARKS
from lab_os.teleop.executor import Executor, Goal
from lab_os.teleop.jog import JogMapper
from lab_os.teleop.mapping import MODES, ClutchMapper
from lab_os.teleop.messages import JointFrame, XRFrame

log = logging.getLogger(__name__)
LATE_S = 0.1  # a tick this late goes in the log (issue #454: something held the event loop)
LATE_LOG_EVERY_S = 10.0  # at most one such line in this time

# A servo this warm (°C) slows teleop's 1:1 mode down to relative speed. The STS3215 protects
# itself at its Max_Temperature_Limit (70 °C by default); this keeps well below it. A guess, not
# measured: the logs (logs/servo-health/) will tell what 1:1 really does.
HOT_C = 60.0
# A smooth AI move (Motion) speeds up for this long at its start and slows down for this long at
# its end, at any speed. Between, it moves at the top speed. A minimum-jerk profile (the first
# version of quick job 118) took 1.9 times as long as a move at the top speed; this takes RAMP_S
# longer (the builder, 2026-11-25: the moves were already too slow).
RAMP_S = 0.5


@dataclass
class InputState:
    """Written by the WebSocket handler (or a replay), read by the loop."""

    latest: XRFrame | JointFrame | None = None
    received_at: float = 0.0  # monotonic seconds
    connected: bool = False

    def update(self, frame: XRFrame | JointFrame, now: float | None = None) -> None:
        self.latest = frame
        self.received_at = time.monotonic() if now is None else now
        self.connected = True

    def disconnect(self) -> None:
        self.connected = False


@dataclass
class Motion:
    """A move asked for by the AI tools: joint waypoints, followed one after another so that all
    joints arrive together, the furthest one moving at `deg_per_s` × the loop's speed scale."""

    path: list[dict[str, float]]
    deg_per_s: float = 60.0
    hold_s: float = 0.0  # after the last waypoint, keep sending it this long (servos catch up)
    # smooth: speed up for RAMP_S, then the top speed, then slow down for RAMP_S at the end of the
    # whole path (quick job 118). The top speed stays at most deg_per_s × the speed scale. Off:
    # the whole path at that speed, starting and stopping at once.
    smooth: bool = False
    # pendulum: each step between two waypoints starts and ends gently, like a pendulum's swing
    # (a cosine; the wave, issue #455). Its top speed, in the middle of the step, stays
    # deg_per_s × the speed scale, so a step takes π/2 times as long. Off: as `smooth` says.
    pendulum: bool = False
    asker: Asker | None = None  # the screen that asked: the move ends if it loses May drive
    result: str | None = None  # "arrived" / "stopped" once finished
    done: asyncio.Event = field(default_factory=asyncio.Event)
    _index: int = 0
    _held_s: float = 0.0
    _commanded: dict[str, float] = field(default_factory=dict)
    _travel: float = 0.0  # smooth: the path's length (the furthest joint's degrees, summed)
    _speed: float = 0.0  # smooth: the speed now (°/s)
    _done_deg: float = 0.0  # smooth: how far along the path the commands are
    _phase: float = 0.0  # pendulum: how far through the step now (0 to 1, in time)
    _from: dict[str, float] = field(default_factory=dict)  # pendulum: where the step started

    def finish(self, result: str) -> None:
        if self.result is None:
            self.result = result
            self.done.set()

    def start_from(self, joints: dict[str, float]) -> None:
        """The arm's position when the move starts: the path's length is measured from it."""
        self._commanded = dict(joints)
        self._from = dict(joints)
        prev, self._travel = dict(joints), 0.0
        for wp in self.path:
            self._travel += max((abs(v - prev.get(j, v)) for j, v in wp.items()), default=0.0)
            prev |= wp

    @property
    def travel_deg(self) -> float:
        """The path's length from the start: the furthest joint's degrees, summed."""
        return self._travel

    def budget(self, top_deg_per_s: float, dt: float) -> float:
        """How many degrees (of the furthest joint) the commands may advance in this tick."""
        if not self.smooth:
            return top_deg_per_s * dt
        if self._travel <= 1e-9 or top_deg_per_s <= 0:
            return math.inf if self._travel <= 1e-9 else 0.0
        # speed up and slow down at the same rate (top speed / RAMP_S); the rate follows the speed
        # scale if it changes during the move
        accel = top_deg_per_s / RAMP_S
        left = max(self._travel - self._done_deg, 0.0)
        self._speed = min(self._speed + accel * dt, top_deg_per_s, math.sqrt(2 * accel * left))
        step = self._speed * dt
        return math.inf if step >= left else step  # the end: whatever is left (rounding)


@dataclass
class TeleopLoop:
    arm: Arm
    inputs: InputState
    mapper: ClutchMapper = field(default_factory=ClutchMapper)
    jog: JogMapper = field(default_factory=JogMapper)
    speed_scale: float = START_SPEED  # this arm's Speed, never above its limit
    rate_hz: float = 50.0
    stale_after: float = 0.25  # seconds without input → freeze (dead-man)
    frozen: bool = False
    on_tick: Callable[["TeleopLoop"], None] | None = None
    # Called with every arm_command / arm_stop / arm_resume message: exactly what the driver got.
    on_command: Callable[[dict], None] | None = None
    command_seq: int = 0
    last_command: dict | None = None
    input_kind: str | None = None  # "pose" / "joints": which mapper the latest input used
    motion: Motion | None = None  # the AI tools' move in progress, if any
    executor: Executor | None = None  # a simulated arm's AI moves (start_goal)
    # 1:1 mode, and relative mode where 1:1 is available: the arm's top joint speed at 100 % (°/s,
    # its robot profile's `follow_deg_per_s`; 0 = no 1:1 mode)
    follow_deg_per_s: float = 0.0
    one_to_one: bool = True  # the venue has 1:1 on
    # Servo health (drivers with read_health: temperature, load, voltage), read every few seconds
    # and logged, to see what 1:1 does to the motors. Hot servos slow 1:1 down to relative speed.
    health: dict | None = None
    health_ok: bool | None = None  # the last health read: answered (True), failed (False), not yet
    health_every_s: float = 5.0
    health_log: Path | None = None
    _health_t: float = 0.0
    # The arm's USB link (quick job 27): checked every link_check_s, reconnect tried every
    # reconnect_s while it's gone.
    arm_connected: bool = True
    arm_problem: str | None = None  # why it's disconnected, or why reconnecting was refused
    link_check_s: float = 0.5
    reconnect_s: float = 1.0
    _link_t: float = 0.0
    # Another program of the brain's has the arm's port (the trained policy, issue #541): why, or
    # None. The port is closed and check_link doesn't reopen it until take_back().
    lent_to: str | None = None
    _last_joints: dict[str, float] = field(default_factory=dict)
    # Two arms at once (see the module docstring): the left controller's arm, and on that loop,
    # True (pose input only).
    left: "TeleopLoop | None" = None
    is_left: bool = False
    last_command_t: float = -1e9  # monotonic time of the last arm_command (quick job 73)
    # lab-os is shutting down or restarting (why), or None: nothing moves any more (quick job 44)
    shutting_down: str | None = None
    _stop_failed: bool = False  # the last stop command raised (read `stop_failed`)
    _stop_held: bool = False  # A or X was down in the last tick: a new press is a new STOP
    _late_logged: float = -1e9  # when "the arm loop was late" was last logged
    # The page that drives is on a screen that may drive only the other one of two arms (issue
    # #777): this arm holds still and ignores the page's input
    barred: bool = False
    # The last AI move's target while the arm still holds it (issue #693, see above), or None
    held_goal: dict[str, float] | None = None
    _arrived: dict[str, float] | None = None  # an AI move just arrived here: the next freeze holds

    LOWEST_SPEED = 0.05  # the slider's lowest value (no annotation: not a field)

    def __post_init__(self) -> None:
        LIMITS.watch(self._limit_changed)
        self._limit_changed()

    @property
    def limit(self) -> float:
        """The highest that this arm's Speed can be now."""
        return LIMITS.limit(self.arm.name)

    def _limit_changed(self) -> None:
        """Speed goes down to a lower limit at once. A higher one leaves it."""
        self.speed_scale = min(self.speed_scale, self.limit)

    @property
    def slider(self) -> float:
        """The Speed slider's value: with two arms, the faster arm's Speed."""
        return max(self.speed_scale, self.left.speed_scale) if self.left else self.speed_scale

    def _emit(self, msg: dict) -> None:
        self.command_seq += 1
        msg = {"seq": self.command_seq, "device": self.arm.name} | msg
        if msg["type"] == "arm_command":
            self.last_command = msg
            self.last_command_t = time.monotonic()
        if self.on_command:
            self.on_command(msg)

    @property
    def stops(self) -> int:
        """How many times this arm was stopped so far."""
        return MARKS.count(self.arm.name)

    @property
    def motion_active(self) -> bool:
        return self.motion is not None or self.goal_active

    @property
    def goal_active(self) -> bool:
        """The executor moves the arm (only a simulated one)."""
        return self.executor is not None and self.executor.active

    def start_motion(self, motion: Motion) -> None:
        """Run an AI move (the caller checked that nobody else has control)."""
        self._check_start()
        if self.motion_active:
            raise RuntimeError("another move is running")
        motion.start_from(self.arm.read_joints() | (self.held_goal or {}))
        self.motion = motion

    def _check_start(self) -> None:
        if self.shutting_down:
            raise RuntimeError(self.shutting_down)
        if not self.arm_connected:
            raise RuntimeError(f"{self.arm.name} is disconnected")
        if why := PERMISSIONS.why_not(self.arm.name, ai=True):
            raise RuntimeError(why)

    def start_goal(self, goal: Goal) -> None:
        """Run an AI move through the executor, in place of the goal that runs now (the caller
        checked that it may). Only a simulated arm: the executor refuses another. Raises
        `BelowFloor` when the planned path goes below the floor: then nothing changed."""
        self._check_start()
        self._collect_goals()
        if self.motion is not None:
            raise RuntimeError("another move is running")
        if self.executor is None or self.executor.arm is not self.arm:
            self.executor = Executor(self.arm, lambda: self.speed_scale)
        self.executor.check(goal, self.arm.read_joints() | (self.held_goal or {}))
        self._collect_goals()  # the goal before it may have ended meanwhile: go on from its end
        start = self.arm.read_joints() | (self.held_goal or {})
        self._resume()  # before the thread's first command
        self.executor.take(goal, start, self._collect_goals)
        self.held_goal = self._arrived = None

    def brake(self) -> bool:
        """End the executor's goal with a smooth stop; the arm then holds (not a STOP: the next
        move needs no Resume). False: no goal runs."""
        return self.executor is not None and self.executor.brake()

    def _collect_goals(self) -> None:
        """The executor's goals that ended by themselves: what the arm holds now."""
        if self.executor is None:
            return
        for goal, result, at in self.executor.collect():
            if self.executor.goal is None:
                if result == "stopped":  # a STOP, May drive taken away, or a failed step
                    self._freeze()
                else:  # as at the end of a Motion: the next freeze holds the target (#693)
                    self._emit_command(at)
                    self.held_goal, self._arrived = dict(at), dict(at)
            goal.finish(result)

    @property
    def stop_failed(self) -> bool:
        """Frozen, but the arm didn't take the stop command: it may still move. A driver that
        sends the stop later, in its own thread (the xArm), says it with its own `stop_failed`."""
        return self.frozen and (self._stop_failed or getattr(self.arm, "stop_failed", False))

    def _send_stop(self) -> bool:
        """The arm's stop command. False: it failed (the freeze itself must not fail)."""
        again = self._stop_failed
        try:
            self.arm.stop()
        except Exception as e:  # e.g. the USB just went
            self._stop_failed = True
            log.warning(
                "%s: STOP not confirmed: the stop command failed (%s). Press STOP again.",
                self.arm.name,
                e,
            )
            return False
        self._stop_failed = False
        if again:
            log.info("%s: the stop command worked now", self.arm.name)
        return True

    def _hold_goal(self, goal: dict[str, float]) -> bool:
        """Hold the last AI move's target (a driver with `hold_goal`). False: do a stop instead."""
        hold = getattr(self.arm, "hold_goal", None)
        if hold is None:
            return False
        try:
            hold()
        except Exception as e:  # the stop command says what is wrong
            log.warning("%s: holding the move's target failed (%s); stopping", self.arm.name, e)
            return False
        self.held_goal = dict(goal)
        return True

    def _resume(self) -> None:
        """Input or an AI move drives the arm again."""
        if self.frozen:
            self.arm.resume()
            self.frozen = self._stop_failed = False
            self._emit({"type": "arm_resume"})

    def _freeze(self, why: str = "stopped", again: bool = False) -> None:
        """`again`: send the stop command also when the arm is frozen already (STOP, A/X). Right
        after an AI move arrived, the arm holds the move's target instead (see the docstring)."""
        goal = self._arrived if not again and self.motion is None and why == "stopped" else None
        self._arrived = None
        if again or why != "stopped":  # STOP, the USB, a lend, the shutdown: forget the target
            self.held_goal = None
        if self.executor is not None:  # first: no step may come after the stop command
            self.executor.end(why)
        if self.motion is not None:
            self.motion.finish(why)
            self.motion = None
        if again or not self.frozen:
            first, self.frozen = not self.frozen, True
            # disconnected: nothing can be sent (the pages say "disconnected")
            if goal is not None and self.arm_connected and self._hold_goal(goal):
                stopped = True
            else:
                self.held_goal = None
                stopped = self._send_stop() if self.arm_connected else first
            if stopped:
                self._emit({"type": "arm_stop"})
        self.mapper.reset(require_release=True)
        self.jog.reset(require_release=True)

    def set_speed(self, scale: float, may: Callable[[str], bool] = lambda arm: True) -> float:
        """The Speed slider: 5 % up to the arm's limit. With two arms, both get it, and each one
        stops at its own limit. `may(arm)`: who asks may change this arm. Returns the slider's new
        value."""
        scale = finite(scale)
        if may(self.arm.name):
            self.speed_scale = round(min(max(scale, self.LOWEST_SPEED), self.limit), 3)
        if self.left:
            self.left.set_speed(scale, may)
        return self.slider

    def use_one_to_one(self, on: bool) -> None:
        """Another venue's 1:1 switch while running (the hub's visitor mode, quick job 35; off:
        back to relative). Its Max Speeds come through `LIMITS`. The clutch drops, so the next grab
        starts under the new limits."""
        self.one_to_one = on
        if self.mapper.config.mode not in self.modes():
            self.mapper.config.mode = "relative"
        self.mapper.reset(require_release=True)
        self.jog.reset(require_release=True)
        if self.left:
            self.left.use_one_to_one(on)

    def set_mode(self, mode: str, may: Callable[[str], bool] = lambda arm: True) -> str:
        """The teleop page's mode: "relative" or "one_to_one" (1:1). A change drops the clutch:
        grip again (released first) to move in the new mode. `may`: as for `set_speed`. Returns the
        mode now."""
        if mode not in MODES:
            raise ValueError(f"mode: expected one of {MODES}, got {mode!r}")
        if mode == "one_to_one" and mode not in self.modes():
            raise ValueError("1:1 isn't available here (the venue has it off, or no kinematics)")
        if mode != self.mapper.config.mode and may(self.arm.name):
            self.mapper.config.mode = mode
            self.mapper.reset(require_release=True)
        if self.left and mode in self.left.modes():  # two arms: the same mode for both
            self.left.set_mode(mode, may)
        return self.mapper.config.mode

    def _follows_fast(self) -> bool:
        """The arm's follow speed applies: kinematics, a 1:1 mode, and 1:1 on in the venue."""
        return self.mapper.kinematics is not None and self.one_to_one and self.follow_deg_per_s > 0

    def modes(self) -> list[str]:
        """1:1 where the venue and kinematics allow it."""
        return list(MODES) if self._follows_fast() else ["relative"]

    @property
    def servos_hot(self) -> bool:
        return bool(self.health) and max(h["temp_c"] for h in self.health.values()) >= HOT_C

    def _follow_top(self) -> float:
        """The follow speed at 100 % now: the arm's, or the slower `max_deg_per_s` when hot."""
        if self.servos_hot:
            return min(self.follow_deg_per_s, self.mapper.config.max_deg_per_s)
        return self.follow_deg_per_s

    def one_to_one_cap(self) -> float:
        """The top joint speed for a 1:1 grab now. It follows the arm's limit, not its Speed: 1:1
        is about keeping up with the hand."""
        return self._follow_top() * self.limit

    def relative_cap(self) -> float | None:
        """The top joint speed for a relative grab: the follow speed × Speed (50 % = 90°/s; before
        issue #776, the share of the venue's cap). None where 1:1 isn't available (the venue has
        it off, no kinematics): then `max_deg_per_s` × Speed."""
        return self._follow_top() * self.speed_scale if self._follows_fast() else None

    def check_health(self, now: float) -> None:
        """Every health_every_s: read the servos (if the driver can) and log it."""
        read = getattr(self.arm, "read_health", None)
        if read is None or not self.arm_connected or now - self._health_t < self.health_every_s:
            return
        self._health_t = now
        try:
            self.health = read()
        except Exception as e:  # a dropped packet: keep the last reading
            log.warning("servo health read failed: %s", e)
            self.health_ok = False  # the live device list: the motors don't answer
            return
        self.health_ok = True
        if self.health_log:
            entry = {
                "time": datetime.now().isoformat(timespec="seconds"),
                "mode": self.mapper.config.mode,
                "following_1to1": self.mapper.absolute and self.mapper.engaged,
                "speed_scale": self.speed_scale,
                "servos": self.health,
            }
            self.health_log.parent.mkdir(parents=True, exist_ok=True)
            with self.health_log.open("a") as f:
                f.write(json.dumps(entry) + "\n")

    def stop(self, why: str = "stopped") -> None:
        """Freeze this arm now (its STOP button, or an AI's own stop); the driver must release and
        re-grab the clutch. Always sends the stop command, so a second STOP tries again after one
        that failed. `why`: what an AI move that was running is told."""
        MARKS.hit(self.arm.name)
        self._stop_held = True  # the next tick sees the same A or X: not a second stop command
        self._freeze(why, again=True)

    def release(self) -> None:
        """The driving page let go of control: freeze now, not in the next tick. Another page that
        holds its grip or a key can take control before that tick, and the arm would follow it
        with no new grab (issue #647). The left arm freezes too."""
        self.inputs.disconnect()
        if not self.motion_active:
            self._freeze()
        if self.left:
            self.left.release()

    def shut_down(self, why: str) -> None:
        """lab-os is shutting down (or restarting): freeze both arms now, and refuse every move
        from here on, whoever asks (see the module docstring). `why`: what a running AI move and
        any later one are told."""
        self.shutting_down = why
        self._freeze(why)
        if self.left:
            self.left.shut_down(why)

    def check_link(self, now: float, force: bool = False) -> None:
        """Is the arm's USB still there; is it back? (drivers with `port_present`, see above)
        `force`: check now (a step just failed), not only every link_check_s. Not while shutting
        down: a reconnect switches the torque on."""
        present = getattr(self.arm, "port_present", None)
        if present is None or self.shutting_down or self.lent_to:
            return
        wait = self.link_check_s if self.arm_connected else self.reconnect_s
        if not force and now - self._link_t < wait:
            return
        self._link_t = now
        if self.arm_connected:
            if not present():
                self._lose_arm("its USB was unplugged")
        elif present():
            self._reconnect_arm()

    def _lose_arm(self, why: str) -> None:
        self.arm_connected = False  # first: nothing is written to a port that's gone
        self.arm_problem = why
        self._freeze("disconnected")
        try:
            getattr(self.arm, "drop", self.arm.close)()  # the port without writing: it's gone
        except Exception as e:
            log.warning("%s: letting go of the port: %s", self.arm.name, e)
        log.warning("%s disconnected (%s); reconnecting when it's back", self.arm.name, why)

    def lend(self, why: str) -> None:
        """Let go of the arm for another program (the trained policy, issue #541): freeze, then
        close the port without writing, so the torque stays on and the arm holds where it is until
        the other program takes it. Not reopened until take_back(). `why`: what the pages show."""
        if not self.arm_connected:
            return
        self.lent_to = why  # first: check_link must not reopen it
        self.arm_connected = False
        self.arm_problem = why
        self._freeze("disconnected")
        try:
            getattr(self.arm, "drop", self.arm.close)()
        except Exception as e:
            log.warning("%s: letting go of the port: %s", self.arm.name, e)
        log.info("%s: port closed for another program (%s)", self.arm.name, why)

    def take_back(self) -> None:
        """The other program has ended: check_link reopens the port (as after a replug) within
        `reconnect_s`, with the startup's checks (nobody else has it)."""
        if self.lent_to is None:
            return
        self.lent_to = None
        self.arm_problem = "Opening it again."
        self._link_t = 0.0

    def _reconnect_arm(self) -> None:
        try:
            self.arm.connect()  # the startup's checks: by-id name, board, nobody else has it
        except Exception as e:
            problem = f"plugged back in, but not reopened: {e}"
            if problem != self.arm_problem:  # once per reason, not every second
                log.warning("%s: %s", self.arm.name, problem)
            self.arm_problem = problem
            return
        self.arm_connected = True
        self.arm_problem = None
        self.held_goal = None  # connect() holds where the motors are
        self.frozen = True  # held where it is; input starts it again (after a release)
        self._stop_failed = False  # connect() holds the arm where it is
        self.mapper.reset(require_release=True)
        self.jog.reset(require_release=True)
        self.health, self.health_ok = None, None
        log.info("%s reconnected", self.arm.name)

    def adopt(self, other: "TeleopLoop") -> Arm:
        """Drive `other`'s arm from now on, with its mapper (its floor, its kinematics) and its
        health log: an arm plugged in after the brain started on the fake arm (quick job 73).
        Held where it is until input starts it (after a release), as after a reconnect. Returns
        the arm it drove before (the caller closes it)."""
        old = self.arm
        self._freeze("stopped")
        self.arm, self.mapper, self.health_log = other.arm, other.mapper, other.health_log
        self.executor = None  # it was the old arm's
        self.follow_deg_per_s = other.follow_deg_per_s
        self._limit_changed()  # the new arm has its own Max Speed
        self.arm_connected, self.arm_problem, self.health = True, None, None
        self.health_ok, self.held_goal = None, None
        self.frozen, self._stop_failed = True, False
        self.input_kind = None
        self._last_joints = {}
        self.mapper.reset(require_release=True)
        self.jog.reset(require_release=True)
        log.info(
            "now driving %s (plugged in after the start), instead of %s", self.arm.name, old.name
        )
        return old

    def _step_motion(self, dt: float) -> None:
        m = self.motion
        top = m.deg_per_s * min(max(self.speed_scale, 0.0), 1.0)
        if m.pendulum:
            self._swing(m, top, dt)
        budget = 0.0 if m.pendulum else m.budget(top, dt)
        while budget > 0 and m._index < len(m.path):
            target = m.path[m._index]
            remaining = {j: v - m._commanded[j] for j, v in target.items()}
            far = max((abs(d) for d in remaining.values()), default=0.0)
            if far <= budget:
                m._commanded.update(target)
                m._index += 1
                budget -= far
                m._done_deg += far
            else:
                k = budget / far
                for j, d in remaining.items():
                    m._commanded[j] += d * k
                m._done_deg += budget
                budget = 0.0
        self._resume()
        moving = {j for wp in m.path for j in wp}
        targets = {j: m._commanded[j] for j in moving}
        self.arm.move_joints(targets, self.speed_scale)
        self._emit_command(targets)
        if m._index >= len(m.path):
            # Hold the last waypoint a little longer before the freeze: a freeze holds where the
            # motors ARE, so a joint still trailing (load) would be locked short (GOTCHAS).
            if m._held_s < m.hold_s:
                m._held_s += dt
                return
            m.finish("arrived")
            self.motion = None  # the next tick has no input: freeze = hold the target (#693)
            self._arrived = dict(m._commanded)
            # the next move starts from the target also before that tick: a late tick (a busy
            # computer) must not let it start from the joints that hang low. A freeze that stops
            # instead forgets it.
            self.held_goal = dict(m._commanded)

    def _emit_command(self, targets: dict[str, float]) -> None:
        self._emit(
            {
                "type": "arm_command",
                "joints": dict(targets),
                "speed_scale": self.speed_scale,
                "driver_joints": getattr(self.arm, "commanded_joints", self.arm.read_joints)(),
            }
        )

    @staticmethod
    def _swing(m: Motion, top: float, dt: float) -> None:
        """A pendulum Motion's commands for this tick: along each step between two waypoints,
        the position follows half a cosine in time, so the speed rises from zero to `top` in the
        middle and falls to zero at the waypoint (issue #455). Time left over at a waypoint goes
        on into the next step, so the arm doesn't wait there for a tick."""
        if top <= 0:
            return
        left = dt
        while left > 0 and m._index < len(m.path):
            target = m.path[m._index]
            far = max((abs(v - m._from.get(j, v)) for j, v in target.items()), default=0.0)
            if far <= 1e-9:
                m._commanded.update(target)
                m._index, m._phase = m._index + 1, 0.0
                continue
            step_s = math.pi * far / (2 * top)  # the peak speed π·far/(2·step_s) = top
            if m._phase + left / step_s < 1.0:
                m._phase += left / step_s
                f = (1 - math.cos(math.pi * m._phase)) / 2
                for j, v in target.items():
                    m._commanded[j] = m._from[j] + (v - m._from[j]) * f
                return
            left -= (1.0 - m._phase) * step_s
            m._commanded.update(target)
            m._from.update(target)
            m._index, m._phase = m._index + 1, 0.0

    def step(self, now: float, dt: float) -> None:
        if self.shutting_down:
            return  # frozen by shut_down(); nothing may move again (quick job 44)
        if not self.arm_connected:
            return  # nothing to drive; check_link reconnects
        self._collect_goals()
        if self.goal_active:  # the executor's thread moves the arm: the pages see each tick
            if MARKS.why_not(self.arm.name, ai=True):
                self.stop()
            elif at := self.executor.commanded():
                self._emit_command(at)
            return
        if self.motion is not None:
            asker = self.motion.asker
            if asker is not None and asker.lost(self.arm.name):  # issue #653
                self._freeze()  # not a STOP: the other screens' requests go on
            elif PERMISSIONS.mode(self.arm.name) == READ_ONLY:  # a person changed it (issue #777)
                self._freeze()
            elif MARKS.why_not(self.arm.name, ai=True):
                self.stop()
            else:
                self._step_motion(dt)
            return
        live = self.inputs.connected and now - self.inputs.received_at <= self.stale_after
        frame = self.inputs.latest
        kind = "joints" if isinstance(frame, JointFrame) else "pose"
        stop_pressed = isinstance(frame, XRFrame) and any(
            c.buttons.get("a") for c in frame.hands.values()
        )
        new_stop = live and stop_pressed and not self._stop_held
        self._stop_held = live and stop_pressed
        no_input = not live or frame is None or stop_pressed or self.barred
        # the left arm: jogging is for the right arm only
        if no_input or MARKS.stopped(self.arm.name) or (self.is_left and kind == "joints"):
            self._freeze(again=new_stop)
            return
        if kind != self.input_kind:
            if self.input_kind is not None:
                self._freeze()  # another kind of input took over: start clean
            self.input_kind = kind

        if kind == "joints":
            targets = self.jog.step(
                frame.rates,
                self.arm.read_joints(),
                dt,
                self.speed_scale,
                self.arm.limits,
                held=frame.held,
            )
        else:
            controller = frame.hands.get(self.mapper.config.hand)
            was_following = self.mapper.engaged
            targets = self.mapper.step(
                controller,
                self.arm.read_joints(),
                dt,
                self.speed_scale,
                self.arm.limits,
                arm_frame=frame.arm_frame,
                pivot_wrist=frame.pivot_wrist,
                one_to_one_deg_per_s=self.one_to_one_cap()
                if "one_to_one" in self.modes()
                else None,
                relative_deg_per_s=self.relative_cap(),
            )
        if targets is None:
            if kind == "pose" and self.mapper.lost_grab:
                self._freeze()  # tracking lost while driving: as after STOP (issue #628)
            elif kind == "pose" and was_following and self.mapper.paused:
                # the position is an estimate (issue #648). Not a stop: an SO-101's stop holds
                # where the motors are, so its gripper would let go of what it squeezes
                getattr(self.arm, "hold", lambda: None)()
            return
        self.held_goal = self._arrived = None  # teleop drives: the AI move's target is gone
        self._resume()
        relative = self.relative_cap()
        if self.mapper.absolute and self.mapper.engaged and kind == "pose":
            self.arm.move_joints(targets, self.speed_scale, deg_per_s=self.one_to_one_cap())
        elif self.mapper.engaged and kind == "pose" and relative is not None:
            self.arm.move_joints(targets, self.speed_scale, deg_per_s=relative)
        else:
            self.arm.move_joints(targets, self.speed_scale)
        self._emit(
            {
                "type": "arm_command",
                "joints": dict(targets),
                "speed_scale": self.speed_scale,
                # What the driver accepted (or reports) right after, so viewers can spot clamping.
                # Drivers that lag (xArm) say what they accepted; others report their state.
                "driver_joints": getattr(self.arm, "commanded_joints", self.arm.read_joints)(),
            }
        )

    def _needs_release(self) -> bool:
        """Does the arm wait for the input that drives it to be let go (grip, pinch or keys)?
        Only that input's flag counts: the keys' flag clears only with keys, so with a Quest or
        the webcam it stayed on after the grip was let go (quick job 66, GOTCHAS 2026-11-19)."""
        if self.input_kind == "joints":
            return self.jog.needs_release
        return self.mapper.needs_release

    def status(self) -> dict:
        """What the overlay / monitor shows (sent as a `status` message)."""
        if self.arm_connected:
            self._last_joints = self.arm.read_joints()
        joints = self._last_joints  # disconnected: the last reading (the 3D view stays put)
        return {
            "type": "status",
            "connected": self.inputs.connected,
            "frozen": self.frozen,
            "stop_failed": self.stop_failed,
            # the STOP that is on for this arm, and the Resume to press; "" for none (issue #750)
            "stopped": MARKS.why_not(self.arm.name, ai=False),
            "clutch": self.mapper.engaged or self.jog.active,
            "needs_release": self._needs_release(),
            "input_kind": self.input_kind,
            "ai_motion": self.motion_active,
            "shutting_down": self.shutting_down is not None,
            # the Speed slider: its value, and where it ends (with two arms, the higher limit)
            "speed_scale": self.slider,
            "max_speed_scale": max(self.limit, self.left.limit) if self.left else self.limit,
            # hand → arm: "relative" or "one_to_one"; 1:1 only with kinematics (and a Quest page
            # that says where the arm is); while 1:1 waits for a grab: how far the hand is
            "mode": self.mapper.config.mode,
            "modes": self.modes(),
            "one_to_one_deg_per_s": self._one_to_one_top(),
            "servos": None
            if not self.health
            else {
                "max_temp_c": max(h["temp_c"] for h in self.health.values()),
                "hot": self.servos_hot,
                "joints": self.health,
            },
            "one_to_one": self.mapper.absolute and self.mapper.engaged,
            "hand_gap_cm": None
            if self.mapper.hand_gap_m is None
            else round(self.mapper.hand_gap_m * 100, 1),
            "capture_cm": round(self.mapper.config.capture_m * 100, 1),
            "arm": {
                "name": self.arm.name,
                "model": getattr(self.arm, "model", "unknown"),
                "connected": self.arm_connected,
                "problem": self.arm_problem,
            },
            "joints": joints,
            "last_command": self.last_command,
            "limits": {j: [lim.low, lim.high] for j, lim in self.arm.limits.items()},
            # two arms at once: the left controller's arm, or None
            "left_arm": self.left.left_status() if self.left else None,
        }

    def _one_to_one_top(self) -> float:
        """1:1's top joint speed for the pages (°/s; 0 = no 1:1 here). `servos` says it when hot."""
        return round(self.follow_deg_per_s * self.limit, 1) if self._follows_fast() else 0

    def left_status(self) -> dict:
        """The left arm's part of the right arm's `status` (two arms at once)."""
        if self.arm_connected:
            self._last_joints = self.arm.read_joints()
        return {
            "name": self.arm.name,
            "model": getattr(self.arm, "model", "unknown"),
            "connected": self.arm_connected,
            "problem": self.arm_problem,
            "frozen": self.frozen,
            "stop_failed": self.stop_failed,
            # the STOP that is on for this arm, and the Resume to press; "" for none (issue #750)
            "stopped": MARKS.why_not(self.arm.name, ai=False),
            "clutch": self.mapper.engaged,
            "needs_release": self.mapper.needs_release,
            "mode": self.mapper.config.mode,
            "one_to_one_deg_per_s": self._one_to_one_top(),
            "one_to_one": self.mapper.absolute and self.mapper.engaged,
            "hand_gap_cm": None
            if self.mapper.hand_gap_m is None
            else round(self.mapper.hand_gap_m * 100, 1),
            "capture_cm": round(self.mapper.config.capture_m * 100, 1),
            "joints": self._last_joints,
            "limits": {j: [lim.low, lim.high] for j, lim in self.arm.limits.items()},
        }

    async def run(self) -> None:
        period = 1.0 / self.rate_hz
        last = time.monotonic()
        while True:
            await asyncio.sleep(period)
            now = time.monotonic()
            late = now - last - period
            if late > LATE_S and now - self._late_logged > LATE_LOG_EVERY_S:
                # something held the event loop (issue #454): say so, for `lab-os logs`
                self._late_logged = now
                log.warning("%s: the arm loop was late by %.0f ms", self.arm.name, late * 1000)
            try:
                self.check_link(now)
            except Exception:  # never let the USB check stop the arm loop
                log.exception("arm link check failed")
            try:
                self.step(now, now - last)
            except Exception:
                # E.g. the arm stopped answering. Freeze and keep running: a dead loop task would
                # leave every page "connected" but unable to move anything, with no message.
                self.check_link(now, force=True)  # unplugged? then say that, once
                if self.arm_connected:
                    log.exception("teleop step failed; arm frozen")
                self._freeze()
            last = now
            try:
                self.check_health(now)
            except Exception:  # never let a health reading stop the arm loop
                log.exception("servo health check failed")
            if self.on_tick:
                try:
                    self.on_tick(self)
                except Exception:  # a display bug must never stop the arm loop
                    log.exception("on_tick failed")
