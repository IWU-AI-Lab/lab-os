"""The motion executor (issue #779): an AI's move whose target can change while the arm moves.
**The simulated arm only.** A real arm's AI moves are the loop's `Motion`, as before: `Executor`
refuses every arm that is not a `SimulatedArm`, in code, with no setting for it.

It has one `Goal` at a time: joint waypoints (one for a joint target; one for each cm of the line
to a gripper point). A new goal replaces the old one at the next step, and the arm turns toward it
from its present position, speed and acceleration, with no stop. `brake()` ends a goal with a
smooth stop, and the arm holds.

Ruckig (MIT) plans each step, so the speed, the acceleration and the jerk (how suddenly the
acceleration changes) stay under their limits, also at a new target. NEVER give Ruckig
`intermediate_positions`: the free version sends them to a cloud service, and lab-os works
offline. A line's points become one smooth curve here instead (`_Curve`), and Ruckig plans the way
along it.

It steps 100 times a second in its own thread, which lives only while there is a goal. Each step
looks first at the STOPs and at the screen that asked (`_why_end`). Then: the speed limit as it is
now, the next command, the soft limits (a clamp), the floor (a net: the whole path was checked
before the goal was taken). STOP never goes through the smooth plan: `end()` drops the goal, and
the arm's own `stop()` freezes it. The thread never touches the pages: the teleop loop collects
the ended goals (`collect`) and sends the messages.

Measured in docs/dev/motion-executor.md (scripts/motion_executor_experiment.py).
"""

import asyncio
import itertools
import logging
import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from lab_os.asker import Asker
from lab_os.permissions import PERMISSIONS, READ_ONLY
from lab_os.robots.simulated import SimulatedArm
from lab_os.stops import MARKS

try:
    import ruckig
except ImportError:  # no package for this computer (pyproject.toml): moves go the old way
    ruckig = None

log = logging.getLogger(__name__)

DT = 0.01  # s between two steps
# A brake from 30°/s takes 0.2 s with these (2 × √(speed / jerk)).
MAX_ACCEL = 300.0  # °/s²
MAX_JERK = 3000.0  # °/s³
BETWEEN = 1.005  # a curve's largest slope can be between two of the points that _Curve looks at
TOP = 0.998  # of the speed limit: the planned top speed, for the rounding between two steps
BEND_TERMS = 4  # how many terms the polynomial of a line has (_Curve)
MIN_SPEED = 1e-3  # °/s: Ruckig needs more than 0
CHECK_STEPS = 40  # about how many points of a planned path the floor check computes
MAX_PLAN_S = 120.0  # a plan longer than this is an error
SPIN_S = 0.002  # sleep to this long before a step, then in short sleeps: a long sleep ends late

_numbers = itertools.count(1)


class NotSimulated(RuntimeError):
    """The executor was asked for an arm that is not a simulated one."""


class BelowFloor(ValueError):
    """The planned path goes below the floor: the goal is not taken. `z_cm`: how low."""

    def __init__(self, z_cm: float):
        super().__init__(f"the path goes down to {z_cm:.1f} cm")
        self.z_cm = z_cm


def can_use(arm: object) -> bool:
    """The executor may drive this arm: a simulated one, on a computer that has Ruckig."""
    return ruckig is not None and isinstance(arm, SimulatedArm)


@dataclass
class Goal:
    """Where the arm must go, and the rules for it. `result` when it is over: "arrived",
    "replaced", "braked", "stopped" or "disconnected"."""

    path: list[dict[str, float]]  # waypoints (degrees), one after another
    deg_per_s: float = 60.0  # the fastest joint's speed at speed scale 1
    bounds: dict[str, tuple[float, float]] = field(default_factory=dict)  # the soft limits
    lowest_cm: Callable[[dict[str, float]], float] | None = None  # the arm's lowest point
    floor_cm: float = -math.inf
    mover: tuple = ()  # the AI that asked: only the same one may replace it
    call: int = 0  # its tool call's number: a newer call replaces an older one, never back
    asker: Asker | None = None  # the screen that asked: the move ends if it loses May drive
    planned_s: float = 0.0  # how long the plan takes at the speed limit of its start
    result: str | None = None
    done: asyncio.Event = field(default_factory=asyncio.Event)
    number: int = field(default_factory=lambda: next(_numbers))

    def finish(self, result: str) -> None:
        """Only on the brain's event loop."""
        if self.result is None:
            self.result = result
        self.done.set()


@dataclass
class State:
    """The newest command of each joint: position, speed, acceleration."""

    p: list[float]
    v: list[float]
    a: list[float]

    @property
    def speed(self) -> float:
        return max(map(abs, self.v))

    def copy(self) -> "State":
        """Without the rounding rests of a stop."""
        v = [x if abs(x) > 1e-6 else 0.0 for x in self.v]
        return State(list(self.p), v, [x if abs(x) > 1e-4 else 0.0 for x in self.a])


def _far(a: list[float], b: list[float]) -> float:
    return max(abs(y - x) for x, y in zip(a, b, strict=True))


class _Brake:
    """Every joint slows down to rest, or goes to the speeds `to`, with `share` of the limits."""

    def __init__(self, state: State, share: float, dt: float, to: list[float] | None = None):
        n = len(state.p)
        self.r, self.out = ruckig.Ruckig(n, dt), ruckig.OutputParameter(n)
        i = self.inp = ruckig.InputParameter(n)
        i.control_interface = ruckig.ControlInterface.Velocity
        i.synchronization = ruckig.Synchronization.No
        i.current_position, i.current_velocity, i.current_acceleration = state.p, state.v, state.a
        i.target_velocity = to or [0.0] * n
        i.max_acceleration = [MAX_ACCEL * share] * n
        i.max_jerk = [MAX_JERK * share] * n
        self.plan = ruckig.Trajectory(n)
        self.r.calculate(i, self.plan)
        self.rest = list(self.plan.at_time(self.plan.duration)[0])

    def step(self) -> tuple[State, bool]:
        over = self.r.update(self.inp, self.out) == ruckig.Result.Finished
        self.out.pass_to_input(self.inp)
        o = self.out
        return State(list(o.new_position), list(o.new_velocity), list(o.new_acceleration)), over


class _Curve:
    """A smooth curve from `start` through the waypoints to the last one, by the share of the way
    `u` (0 to 1): the straight way there, and a small polynomial for a line's bend."""

    def __init__(self, start: list[float], line: list[list[float]]):
        first, last = np.array(start), np.array(line[-1])
        n = len(start)
        self.coef = np.zeros((2, n))
        self.coef[0], self.coef[1] = first, last - first
        if len(line) > 2:
            points = np.array(line)
            u = np.cumsum([0.0, *np.linalg.norm(np.diff(points, axis=0), axis=1)])
            if u[-1] > 1e-6:
                u = (u / u[-1])[1:-1]
                # how far each point is from the straight way between the line's own ends
                bend = points[1:-1] - (points[0] + np.outer(u, points[-1] - points[0]))
                self._bend(u, bend)
        self.slopes = [self.coef]
        for _ in range(3):
            c = self.slopes[-1]
            more = c[1:] * np.arange(1, len(c))[:, None] if len(c) > 1 else np.zeros((1, n))
            self.slopes.append(more)
        self.rows = [[c[::-1].tolist() for c in part.T] for part in self.slopes[:3]]

    def _bend(self, u: np.ndarray, bend: np.ndarray) -> None:
        """Add the polynomial u(1 - u)·Σ c·uⁱ near these points. Fewer terms when it swings out
        between them."""
        grid = np.linspace(0, 1, 25)
        for k in range(min(BEND_TERMS, (len(u) + 1) // 2), 0, -1):
            basis, whole = (
                np.stack([x * (1 - x) * x**i for i in range(k)], axis=1) for x in (u, grid)
            )
            c = np.linalg.lstsq(basis, bend, rcond=None)[0]
            if np.abs(whole @ c).max() <= 1.5 * np.abs(bend).max() + 0.1:
                more = np.zeros((k + 2, bend.shape[1]))
                more[1 : k + 1] += c  # u(1 - u)·uⁱ = uⁱ⁺¹ - uⁱ⁺²
                more[2 : k + 2] -= c
                more[:2] += self.coef
                self.coef = more
                return

    def most(self, order: int) -> float:
        """The largest slope of this order, of any joint, on the whole curve."""
        return float(np.abs(self.many(np.linspace(0, 1, 50), order)).max()) * BETWEEN

    def many(self, u: np.ndarray, order: int) -> np.ndarray:
        c = self.slopes[order]
        return u[:, None] ** np.arange(len(c)) @ c

    def at(self, u: float, order: int) -> list[float]:
        out = []
        for row in self.rows[order]:
            v = 0.0
            for c in row:
                v = v * u + c
            out.append(v)
        return out


class _Follow:
    """The commands along a goal's waypoints from `state`, one for each step.

    From rest: along the curve. During a move, two things at once, added: every joint brakes, and
    the arm starts along the curve from the point where that brake would end. Each has half of the
    limits, so their sum keeps them. The curve starts as early as the speed limit lets it (at the
    latest when the brake is over), so the arm turns with no stop. A joint that still speeds up,
    and would pass the speed limit with half of the brake, first stops speeding up (0.1 s at
    most, `level`). A joint that the goal does not name only brakes. No path: a brake."""

    def __init__(
        self,
        names: tuple[str, ...],
        state: State,
        path: list[dict[str, float]],
        dt: float = DT,
    ):
        self.names, self.state, self.path, self.dt = names, state.copy(), path, dt
        self.limit = 0.0  # planned at the first step, with the speed limit then
        self.level: _Brake | None = None

    def _plan(self, limit: float) -> None:
        self.limit = limit
        s = self.state = self.state.copy()
        moving = any(s.v) or any(s.a)
        self.curve = None
        rows = list(zip(s.v, s.a, strict=True))
        if self.path and any(abs(v + a * abs(a) / MAX_JERK) > max(limit, abs(v)) for v, a in rows):
            to = [v + a * abs(a) / (2 * MAX_JERK) for v, a in rows]
            self.level = _Brake(s, 1.0, self.dt, to)
            return
        share = 0.5 if moving and self.path else 1.0
        self.brake = _Brake(s, share, self.dt) if moving else None
        self.rest = self.brake.rest if self.brake else list(s.p)
        self.braked = State(list(s.p), s.v, s.a)
        if not self.path:
            return
        # the waypoints, with the present position first; an unnamed joint is where it will rest
        named = {j for wp in self.path for j in wp}
        full = dict(zip(self.names, self.rest, strict=True))
        full |= {j: p for j, p in zip(self.names, s.p, strict=True) if j in named}
        line = [[full[j] for j in self.names]]
        for wp in self.path:
            full |= wp
            line.append([full[j] for j in self.names])
        self.line = line
        curve = self.curve = _Curve(self.rest, line)
        accel, jerk = MAX_ACCEL * share, MAX_JERK * share
        # the largest speed, acceleration and jerk of `u` that keep each joint under its limits,
        # also where the curve bends
        c1, c2, c3 = (max(curve.most(k), low) for k, low in ((1, 0.01), (2, 1e-9), (3, 1e-9)))
        top = limit * TOP
        speed = min(top / c1, math.sqrt(0.4 * accel / c2), (0.2 * jerk / c3) ** (1 / 3))
        a = min((accel - c2 * speed**2) / c1, 0.1 * jerk / (c2 * speed))
        j = (jerk - c3 * speed**3 - 3 * c2 * speed * a) / c1
        i = self.inp = ruckig.InputParameter(1)
        self.r, self.out = ruckig.Ruckig(1, self.dt), ruckig.OutputParameter(1)
        i.current_position, i.target_position = [0.0], [1.0]
        i.max_velocity, i.max_acceleration, i.max_jerk = [speed], [a], [j]
        self.wait = self._wait(top) if self.brake else 0

    def _wait(self, limit: float) -> int:
        """How many steps the curve waits, so that the two together keep the speed limit and the
        acceleration's."""
        steps = math.ceil(self.brake.plan.duration / self.dt) + 1
        times = [k * self.dt for k in range(1, steps + 1)]
        slow = [self.brake.plan.at_time(t) for t in times]
        slow_v, slow_a = np.array([x[1] for x in slow]), np.array([x[2] for x in slow])
        plan = ruckig.Trajectory(1)
        self.r.calculate(self.inp, plan)
        u, du, ddu = (np.array([plan.at_time(t)[k][0] for t in times]) for k in range(3))
        d1, d2 = self.curve.many(u, 1), self.curve.many(u, 2)
        v = d1 * du[:, None]
        a = d2 * (du**2)[:, None] + d1 * ddu[:, None]
        for wait in range(steps):
            k = steps - wait
            if (
                np.abs(slow_v[wait:] + v[:k]).max() <= limit
                and np.abs(slow_a[wait:] + a[:k]).max() <= MAX_ACCEL
            ):
                return wait
        return steps

    def _new_limit(self, limit: float) -> None:
        """Another speed limit during the move: a new plan for the rest of the way. Not when the
        arm slows down for its target already: the brake would take it past the target."""
        if self.curve is None or self.wait > 0:
            self._plan(limit)
            return
        rest = _Brake(self.state.copy(), 0.5, self.dt).rest
        last = self.line[-1]
        stop, left = _far(self.state.p, rest), _far(self.state.p, last)
        if stop >= left:
            return
        # the waypoints after the point where that brake ends
        k = next((k for k, p in enumerate(self.line[1:]) if self._past(p, stop)), None)
        self.path = self.path[k:] if k is not None else self.path[-1:]
        self._plan(limit)

    def _past(self, point: list[float], stop: float) -> bool:
        """This waypoint is further along the way than where the brake ends."""
        last = self.line[-1]
        return _far(point, last) < _far(self.state.p, last) - stop

    def step(self, limit: float) -> bool:
        """The next command in `state`, at most `limit` °/s. True: it was the last one."""
        limit = max(limit, MIN_SPEED)
        if not self.limit:
            self._plan(limit)
        elif limit != self.limit and self.path and self.level is None:
            self._new_limit(limit)
        if self.level is not None:
            self.state, over = self.level.step()
            if over:
                self.level = None
                self.state.a = [0.0] * len(self.state.a)
                self._plan(self.limit)
            return False
        still = True
        if self.brake is not None:
            self.braked, still = self.brake.step()
            if still:
                self.brake = None
                self.braked = State(self.rest, *([0.0] * len(self.rest) for _ in "va"))
        if self.curve is None:
            self.state = self.braked
            return still
        if self.wait > 0:
            self.wait -= 1
            self.state = self.braked
            return False
        over = self.r.update(self.inp, self.out) == ruckig.Result.Finished
        self.out.pass_to_input(self.inp)
        o = self.out
        u, du, ddu = o.new_position[0], o.new_velocity[0], o.new_acceleration[0]
        d0, d1, d2 = (self.curve.at(u, k) for k in range(3))
        b, r = self.braked, self.rest
        self.state = State(
            [q + p - e for q, p, e in zip(d0, b.p, r, strict=True)],
            [x * du + v for x, v in zip(d1, b.v, strict=True)],
            [y * du * du + x * ddu + w for x, y, w in zip(d1, d2, b.a, strict=True)],
        )
        return over and still


class Executor:
    """The goals of one simulated arm. `speed_scale`: the arm's Speed, read at each step."""

    def __init__(self, arm: SimulatedArm, speed_scale: Callable[[], float]):
        if not isinstance(arm, SimulatedArm):
            raise NotSimulated(f"{getattr(arm, 'name', arm)}: only a simulated arm may use it")
        if ruckig is None:
            raise RuntimeError("Ruckig has no package for this computer")
        self.arm, self.speed_scale = arm, speed_scale
        self.names = tuple(arm.joint_names)
        self.goal: Goal | None = None
        self.clamped = self.floor_stops = 0  # how often the clamp and the floor's net acted
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._state: State | None = None
        self._follow: _Follow | None = None  # None: planned at the next step
        self._braking = False
        self._ended: list[tuple[Goal, str]] = []  # for the teleop loop (collect)
        self._aio: asyncio.AbstractEventLoop | None = None
        self._tell: Callable[[], None] | None = None

    # ---------- from the brain's event loop ----------

    @property
    def active(self) -> bool:
        """A goal runs, or one ended and the teleop loop did not hear it yet."""
        return self.goal is not None or bool(self._ended)

    def commanded(self) -> dict[str, float] | None:
        """The newest command while a goal runs."""
        with self._lock:
            if self.goal is None or self._state is None:
                return None
            return dict(zip(self.names, self._state.p, strict=True))

    def check(self, goal: Goal, start: dict[str, float]) -> None:
        """Plan the whole path from the arm's state now, and look at it before the goal is taken.
        Raises `BelowFloor`: the goal that runs goes on. `start`: where a still arm is."""
        with self._lock:
            state = self._state.copy() if self.goal is not None else self._still(start)
        goal.planned_s = self._along(goal, state)

    def _still(self, start: dict[str, float]) -> State:
        return State([start[j] for j in self.names], *([0.0] * len(self.names) for _ in "va"))

    def take(self, goal: Goal, start: dict[str, float], tell: Callable[[], None]) -> None:
        """Go to `goal` (after `check`) from the next step on, in place of the goal that runs.
        `tell`: called on the event loop when a goal ended by itself."""
        with self._lock:
            old, self.goal = self.goal, goal
            if old is None:
                self._state = self._still(start)
            self._follow, self._braking = None, False
            self._aio, self._tell = asyncio.get_running_loop(), tell
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="executor", daemon=True)
                self._thread.start()
        if old is not None:
            old.finish("replaced")

    def brake(self) -> bool:
        """End the goal with a smooth stop: "braked". False: no goal runs."""
        with self._lock:
            if self.goal is None:
                return False
            if not self._braking:
                self._braking, self._follow = True, None
            return True

    def end(self, why: str) -> None:
        """Drop the goal now (the caller freezes the arm): no step comes after this."""
        with self._lock:
            goal, self.goal, self._follow = self.goal, None, None
            ended, self._ended = self._ended, []
        for g, result in ended:
            g.finish(result)
        if goal is not None:
            goal.finish(why)

    def collect(self) -> list[tuple[Goal, str, dict[str, float]]]:
        """The goals that ended by themselves since the last look, with the last command."""
        with self._lock:
            ended, self._ended = self._ended, []
            at = dict(zip(self.names, self._state.p, strict=True)) if self._state else {}
        return [(g, result, at) for g, result in ended]

    # ---------- the plan ----------

    def _limit(self, goal: Goal) -> float:
        return goal.deg_per_s * min(max(self.speed_scale(), 0.0), 1.0)

    def _along(self, goal: Goal, state: State) -> float:
        """Go along the whole planned path and check its floor. Returns how long it takes."""
        limit = max(self._limit(goal), MIN_SPEED)
        travel, prev = 0.0, dict(zip(self.names, state.p, strict=True))
        for wp in goal.path:
            travel += max((abs(v - prev[j]) for j, v in wp.items()), default=0.0)
            prev |= wp
        # as the steps are; a long path with fewer, longer ones
        dt = DT * max(1, round((travel / limit + 0.3) / DT / CHECK_STEPS))
        follow, t, k, over = _Follow(self.names, state, goal.path, dt), 0.0, 0, False
        while not over:
            over, t, k = follow.step(limit), t + dt, k + 1
            if t > MAX_PLAN_S + 2 * travel / limit:
                raise RuntimeError("the plan does not end")
            if goal.lowest_cm is None or not (over or k % 2 == 0):
                continue
            z = goal.lowest_cm(self._clamp(follow.state, goal)[0])
            if z < goal.floor_cm:
                raise BelowFloor(z)
        return t

    def _clamp(self, state: State, goal: Goal) -> tuple[dict[str, float], bool]:
        out, clamped = {}, False
        for j, v in zip(self.names, state.p, strict=True):
            lo, hi = goal.bounds.get(j, (-math.inf, math.inf))
            out[j] = min(max(v, lo), hi)
            clamped = clamped or abs(out[j] - v) > 1e-6
        return out, clamped

    # ---------- the thread ----------

    def _not_permitted(self, goal: Goal) -> bool:
        """The screen that asked lost this arm, or a person made the arm Read-only (issue #777)."""
        name = self.arm.name
        lost = goal.asker is not None and goal.asker.lost(name)
        return lost or PERMISSIONS.mode(name) == READ_ONLY

    def _why_end(self, goal: Goal) -> bool:
        """A STOP is on for this arm or for the AI, or `_not_permitted`."""
        return bool(MARKS.why_not(self.arm.name, ai=True)) or self._not_permitted(goal)

    def step(self) -> bool:
        """One step. False: no goal runs any more."""
        with self._lock:
            goal = self.goal
            if goal is None:
                return False
            if self._why_end(goal):
                return self._halt(goal)
            if self._follow is None:
                path = [] if self._braking else goal.path
                self._follow = _Follow(self.names, self._state, path)
            limit = self._limit(goal)
            over = self._follow.step(limit)
            joints, clamped = self._clamp(self._follow.state, goal)
            self.clamped += clamped
            if goal.lowest_cm is not None and goal.lowest_cm(joints) < goal.floor_cm - 1e-6:
                before = dict(zip(self.names, self._state.p, strict=True))
                if goal.lowest_cm(joints) < goal.lowest_cm(before):  # up again is always good
                    self.floor_stops += 1
                    log.warning("%s: the next step was below the floor: stopped", self.arm.name)
                    return self._halt(goal)
            self.arm.move_joints(joints, self.speed_scale())
            self._state = self._follow.state
            self._state.p = [joints[j] for j in self.names]
            if over:
                self._over(goal, "braked" if self._braking else "arrived")
            return not over

    def _halt(self, goal: Goal) -> bool:
        """Freeze the arm now, not smoothly."""
        self.arm.stop()
        self._over(goal, "stopped")
        return False

    def _over(self, goal: Goal, result: str) -> None:
        self.goal = self._follow = None
        self._ended.append((goal, result))
        try:
            self._aio.call_soon_threadsafe(self._tell)
        except RuntimeError:  # the brain ended meanwhile
            log.info("%s: a goal ended after the brain's loop", self.arm.name)

    def _run(self) -> None:
        while True:
            began = time.perf_counter()
            with self._lock:
                try:
                    going = self.step()
                except Exception:  # never go on without a plan
                    log.exception("%s: a step failed: stopped", self.arm.name)
                    going = False
                    if self.goal is not None:
                        try:
                            self._halt(self.goal)
                        except Exception:
                            self._over(self.goal, "stopped")
                if not going and self.goal is None:
                    self._thread = None  # the next goal starts a new one
                    return
            # from the last step's start: a late step never makes the next one come early, so the
            # arm is never faster than its commands say
            until = began + DT
            while (left := until - time.perf_counter()) > 0:
                time.sleep(left - SPIN_S if left > 2 * SPIN_S else min(left, 2e-4))
