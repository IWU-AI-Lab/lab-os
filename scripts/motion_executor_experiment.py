"""The experiment of the motion executor (issue #779), on the simulated arm only. No real arm can
move: this script makes its own `SimulatedArm` and opens no port.

    uv run python scripts/motion_executor_experiment.py           # measure (about 25 minutes)
    uv run python scripts/motion_executor_experiment.py --show    # see it in the browser

It goes through the AI's move tools (`RobotTools`), as an AI does: 1,000 new random targets at a
random time during a move, 200 brakes, 200 STOPs, 100 changes of the speed limit during a move,
and 60 new targets the old way (`Motion`), where each must wait for the end of the move before.
It prints the tables of docs/dev/motion-executor.md. `--pages N` adds the work of N open pages to
the brain's loop."""

import argparse
import asyncio
import json
import logging
import math
import platform
import random
import statistics
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

from lab_os import config
from lab_os.kinematics import IK_JOINTS
from lab_os.robots.simulated import SimulatedArm
from lab_os.stops import MARKS
from lab_os.teleop import executor as ex
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.tools import robot
from lab_os.tools.calllog import CallLog
from lab_os.tools.robot_rules import LIMIT_MARGIN_DEG, Refused
from lab_os.venues import load_venue

SPEED = 0.5  # the arms' Speed at the start: 30°/s for an AI move
SLACK = 1e-6  # rounding


def percentile(values: list[float], pct: float) -> float:
    values = sorted(values)
    return values[min(len(values) - 1, math.ceil(pct / 100 * len(values)) - 1)]


def spread(values: list[float], unit: str = "ms", scale: float = 1000.0) -> str:
    v = [x * scale for x in values]
    return (
        f"median {statistics.median(v):.1f}, 99 % {percentile(v, 99):.1f}, "
        f"longest {max(v):.1f} {unit}"
    )


class Rig:
    """The simulated arm, its loop, the AI's tools, and every command that the arm gets."""

    def __init__(self, pages: int = 0):
        self.arm = SimulatedArm()
        self.arm.connect()
        self.loop = TeleopLoop(arm=self.arm, inputs=InputState(), speed_scale=SPEED)
        if pages:
            self.loop.on_tick = lambda at: [json.dumps(at.status()) for _ in range(pages)]
        calls = CallLog(Path(tempfile.mkdtemp()) / "calls.jsonl")
        self.tools = robot.RobotTools(self.loop, load_venue("lab"), {"ws": None}, calls=calls)
        self.commands: list[tuple] = []  # (time, joints, goal number, limit, thread)
        move = self.arm.move_joints

        def record(targets, *args, **kw):
            move(targets, *args, **kw)
            goal = self.loop.executor.goal if self.loop.executor else None
            limit = self.tools.limits.deg_per_s * self.loop.speed_scale
            number, by = goal.number if goal else 0, threading.current_thread()
            self.commands.append((time.perf_counter(), dict(self.arm.joints), number, limit, by))

        self.arm.move_joints = record
        self.taken: asyncio.Queue = asyncio.Queue()  # each goal that the executor took
        start_goal = self.loop.start_goal

        def take(goal):
            start_goal(goal)
            self.taken.put_nowait(goal)

        self.loop.start_goal = take
        lim = self.arm.limits.items()
        self.soft = {j: (v.low + LIMIT_MARGIN_DEG, v.high - LIMIT_MARGIN_DEG) for j, v in lim}
        # made before the measurement: this work must not slow down the steps
        self.poses = [self.random_pose() for _ in range(3000)]

    def random_pose(self) -> dict[str, float]:
        """A reachable pose in front of the arm, above the floor."""
        while True:
            q = {j: random.uniform(lo, hi) for j, (lo, hi) in self.soft.items()}
            q["shoulder_pan"] = random.uniform(-70, 70)
            z = self.tools._lowest_z_cm(q)
            if self.tools.limits.min_z_cm + 0.5 < z and 3 < self.tools.kin.fk(q)[0][2] * 100 < 30:
                return q

    def random_call(self) -> tuple[str, dict]:
        """A joint target, or a gripper point on the way to a random pose."""
        q = random.choice(self.poses)
        if random.random() < 0.5:
            names = random.sample(list(IK_JOINTS), random.randint(1, 4))
            return "move_joints", {"joints": {j: q[j] for j in names}}
        (x, y, z), angle = self.tools.kin.fk(q)
        now = self.tools._joints_now()
        (x0, y0, z0), a0 = self.tools.kin.fk(now)
        k = min(1.0, 0.1 / math.dist((x, y, z), (x0, y0, z0)), 30 / max(abs(angle - a0), 1e-6))
        at = [(b + (e - b) * k) * 100 for b, e in ((x0, x), (y0, y), (z0, z))]
        args = dict(zip(("x_cm", "y_cm", "z_cm"), at, strict=True))
        return "move_to", args | {"tool_angle_deg": a0 + (angle - a0) * k}

    async def start(self) -> tuple[asyncio.Task, float]:
        """Start a random move that the arm can do. Returns it, and when it was asked."""
        while True:
            tool, args = self.random_call()
            while not self.taken.empty():
                self.taken.get_nowait()
            asked = time.perf_counter()
            task = asyncio.create_task(self.tools.call(tool, **args))
            got = asyncio.create_task(self.taken.get())
            await asyncio.wait((task, got), return_when=asyncio.FIRST_COMPLETED)
            if got.done():
                self.goal = got.result()
                return task, asked
            got.cancel()
            try:
                task.result()  # a move of zero length: it is over already
            except Refused:
                self.refused += 1

    refused = 0

    async def moving(self) -> asyncio.Task:
        """A move that still runs after a random time."""
        while True:
            task, _ = await self.start()
            await asyncio.sleep(random.uniform(0.05, 0.9))
            if self.loop.goal_active and not task.done():
                return task
            await task

    async def rest(self, *tasks: asyncio.Task) -> None:
        await asyncio.gather(*tasks)
        while self.loop.motion_active:
            await asyncio.sleep(0.01)

    # ---------- what the commands show ----------

    def runs(self, gap_s: float = 0.1) -> list[list[tuple]]:
        """The commands in runs without a rest (the executor has a new thread after a rest)."""
        out: list[list[tuple]] = []
        for c in self.commands:
            if out and c[4] is out[-1][-1][4] and c[0] - out[-1][-1][0] < gap_s:
                out[-1].append(c)
            else:
                out.append([c])
        return out

    def rules(self) -> dict[str, int]:
        """How many commands broke a rule."""
        bad = {"soft limit": 0, "floor": 0, "speed": 0}
        for run in self.runs():
            for i, (_, q, _, limit, _) in enumerate(run):
                bad["soft limit"] += any(
                    not lo - SLACK <= q[j] <= hi + SLACK for j, (lo, hi) in self.soft.items()
                )
                bad["floor"] += self.tools._lowest_z_cm(q) < self.tools.limits.min_z_cm - SLACK
                if i:
                    step = max(abs(v - run[i - 1][1][j]) for j, v in q.items())
                    bad["speed"] += step / ex.DT > limit * (1 + SLACK)
        return bad

    def jerk(self, dt: float) -> float:
        most = 0.0
        for run in self.runs():
            qs = [c[1] for c in run]
            for a, b, c, d in zip(qs, qs[1:], qs[2:], qs[3:], strict=False):
                most = max(most, max(abs(d[j] - 3 * c[j] + 3 * b[j] - a[j]) for j in d) / dt**3)
        return most

    def intervals(self) -> list[float]:
        return [b[0] - a[0] for run in self.runs() for a, b in zip(run, run[1:], strict=False)]


async def new_targets(rig: Rig, count: int) -> list[float]:
    """New targets during a move: from the tool's call to the first command of the new target."""
    waits, tasks = [], [await rig.moving()]
    while len(waits) < count:
        task, asked = await rig.start()
        number, replaced = rig.goal.number, tasks[-1]
        await asyncio.sleep(random.uniform(0.05, 0.9))
        first = next((c[0] for c in rig.commands[-300:] if c[2] == number), None)
        if replaced.done() and replaced.result()["result"] == "replaced" and first:
            waits.append(first - asked)
        tasks = [task] if rig.loop.goal_active and not task.done() else [await rig.moving()]
    await rig.rest(*tasks)
    return waits


async def brakes(rig: Rig, count: int) -> tuple[list[float], list[float]]:
    times, turns = [], []
    while len(times) < count:
        task = await rig.moving()
        began, at = time.perf_counter(), rig.loop.executor.commanded()
        state = rig.loop.executor._state
        if at is None or state.speed < 0.95 * 30 or not rig.loop.brake():
            await rig.rest(task)
            continue
        r = await task
        if r["result"] == "braked":
            last = rig.commands[-1]
            times.append(last[0] - began)
            turns.append(max(abs(v - at[j]) for j, v in last[1].items()))
        await rig.rest()
    return times, turns


async def stops(rig: Rig, count: int) -> tuple[list[float], int, int]:
    """STOP during a move: the loop's stop (the button), and the mark alone (the web loop is
    busy). Returns the times to the freeze, and the most commands after each of the two."""
    times, after, after_mark = [], 0, 0
    for i in range(count):
        task = await rig.moving()
        n, began = len(rig.commands), time.perf_counter()
        if i % 2:
            rig.loop.stop()
            times.append(time.perf_counter() - began)
        else:
            MARKS.press(rig.arm.name)
            while not rig.arm.stopped:  # no turn for the brain's loop: only the thread sees it
                time.sleep(0.0005)
            times.append(time.perf_counter() - began)
        await asyncio.sleep(0.05)
        if i % 2:
            after = max(after, len(rig.commands) - n)
        else:
            after_mark = max(after_mark, len(rig.commands) - n)
        MARKS.clear()
        await rig.rest(task)
    return times, after, after_mark


async def slower(rig: Rig, count: int) -> list[float]:
    """The speed limit goes from 30 to 12°/s during a move: how long a command is above it."""
    out = []
    while len(out) < count:
        task = await rig.moving()
        if rig.loop.executor._state is None or rig.loop.executor._state.speed < 0.95 * 30:
            await rig.rest(task)
            continue
        n, began = len(rig.commands), time.perf_counter()
        rig.loop.set_speed(12 / rig.tools.limits.deg_per_s)
        await asyncio.sleep(0.5)
        rows = rig.commands[max(n - 1, 0) :]
        above = began
        for a, b in zip(rows, rows[1:], strict=False):
            if max(abs(v - a[1][j]) for j, v in b[1].items()) / ex.DT > 12 * (1 + SLACK):
                above = b[0]
        out.append(above - began)
        rig.loop.set_speed(SPEED)
        rig.loop.brake()
        await rig.rest(task)
    return out


async def old_way(pages: int, count: int) -> None:
    """The same new targets with `Motion`: each waits for the end of the move before."""
    rig = Rig(pages)
    task = asyncio.create_task(rig.loop.run())
    waits = []
    with mock.patch.object(robot, "can_use", lambda _arm: False):
        while len(waits) < count:
            tool, args = rig.random_call()
            move = asyncio.create_task(rig.tools.call(tool, **args))
            await asyncio.sleep(random.uniform(0.05, 0.9))
            if move.done():
                move.exception()  # refused, or a very short one
                continue
            asked = time.perf_counter()
            await move
            n = len(rig.commands)
            tool, args = rig.random_call()
            try:
                await rig.tools.call(tool, **args)
            except Refused:
                continue
            if len(rig.commands) > n:
                waits.append(rig.commands[n][0] - asked)
    task.cancel()
    ticks = rig.intervals()
    print("\nThe old way (Motion):")
    print(f"  new target → its first command: {spread(waits, 's', 1.0)}")
    print(f"  between two commands: {spread(ticks)}")
    print(f"  jerk of the commands: about {rig.jerk(statistics.median(ticks)):,.0f} °/s³ at most")


async def measure(args) -> None:
    random.seed(args.seed)
    print(f"computer: {platform.node()}, {platform.platform()}, Python {platform.python_version()}")
    print(f"pages: {args.pages}, seed: {args.seed}, Ruckig {ex.ruckig.__version__}")
    rig = Rig(args.pages)
    loop = asyncio.create_task(rig.loop.run())
    await asyncio.sleep(0.3)
    n = args.count
    waits = await new_targets(rig, n)
    refused = rig.refused
    times, turns = await brakes(rig, n // 5)
    bad, jerk, steps = rig.rules(), rig.jerk(ex.DT), rig.intervals()
    total, floor_stops, clamped = len(rig.commands), rig.loop.executor.floor_stops, 0
    clamped = rig.loop.executor.clamped
    print(f"\nThe executor: {len(waits)} new targets, {len(times)} brakes, {total} commands")
    print(f"  commands that broke a rule: {bad}")
    print(f"  the floor's net stopped the arm {floor_stops} times; clamped steps: {clamped}")
    print(f"  targets refused before a move (reach, floor): {refused}")
    print(f"  new target → its first command: {spread(waits)}")
    print(f"  between two steps: {spread(steps)}")
    print(f"  most jerk: {jerk:,.3f} °/s³ (the limit: {ex.MAX_JERK:,.0f})")
    print(f"  brake: {spread(times, 's', 1.0)}")
    print(f"  the furthest joint turned while it braked: {spread(turns, '°', 1.0)}")
    frozen, after, after_mark = await stops(rig, n // 5)
    print(f"  STOP → the freeze: {spread(frozen)}")
    print(f"  commands after STOP: {after}; after only the mark: {after_mark}")
    slow = await slower(rig, n // 10)
    print(f"  limit 30 → 12°/s in a move, above the new limit for: {spread(slow)}")
    loop.cancel()
    await old_way(args.pages, max(n * 6 // 100, 1))


async def show(port: int) -> None:
    """A brain in the test mode with one simulated arm, whose target changes during its moves."""
    from lab_os.hub.server import TOOLS, create_brain_app
    from lab_os.teleop.server import serve

    config.start_simulation()
    arm = SimulatedArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState(), speed_scale=SPEED)
    app = create_brain_app(loop, load_venue("lab"))

    async def moves() -> None:
        await asyncio.sleep(2)
        tools, side = app[TOOLS], 1
        print(f"\nOpen http://localhost:{port}/monitor/so101 and look at the arm. Ctrl+C ends it.")
        while True:
            goals = [
                ("move_joints", {"joints": {"shoulder_pan": 25 * side}}),
                ("move_to", {"x_cm": 22, "y_cm": 6 * side, "z_cm": 14, "tool_angle_deg": 130}),
                ("move_to", {"x_cm": 24, "y_cm": -4 * side, "z_cm": 8, "tool_angle_deg": 140}),
            ]
            for tool, args in goals:  # each one 0.6 s after the one before, during its move
                print(f"new target: {tool} {args}")
                asyncio.create_task(say(tools.call(tool, **args))).add_done_callback(kept.discard)
                await asyncio.sleep(0.6)
            await asyncio.sleep(2.5)
            side = -side

    kept: set = set()

    async def say(call) -> None:
        try:
            print(f"  result: {(await call)['result']}")
        except Refused as e:
            print(f"  refused: {e}")

    task = asyncio.create_task(moves())
    try:
        await serve(app, port)
    finally:
        task.cancel()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--count", type=int, default=1000, help="new targets (brakes: a fifth of it)")
    p.add_argument("--pages", type=int, default=0, help="add the work of this many open pages")
    p.add_argument("--seed", type=int, default=779)
    p.add_argument("--show", action="store_true", help="show it in the browser; measure nothing")
    p.add_argument("--port", type=int, default=8090, help="--show: the page's port")
    args = p.parse_args()
    logging.basicConfig(level=logging.WARNING)
    if args.show:
        try:
            asyncio.run(show(args.port))
        except KeyboardInterrupt:
            print()
    else:
        asyncio.run(measure(args))


if __name__ == "__main__":
    main()
