"""The simulated arm (issue #779): the fake arm with servos that move like a real SO-101's. The
brain drives it in the test mode (`lab-os serve --simulate`) and with no arm plugged in. The tests
that need an arm that arrives at once use `FakeArm`.

It behaves as the SO-101 driver does: while it is driven, `read_joints` says where it was told to
be, and `read_measured` where its motors are (late, and low at the loaded joints). `stop()` holds
where the motors are; `hold_goal()` keeps the last goal (issue #693)."""

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from lab_os.robots.fake import FakeArm

# The servo's numbers. Estimates, not measured (issue #779): the SO-101's STS3215 at 12 V. Measure
# them on so101-white before a real arm relies on them (docs/dev/motion-executor.md).
DELAY_S = 0.045  # a command → the first turn of the motor
MAX_ACCEL = 2210.0  # °/s²
MAX_SPEED = 270.0  # °/s
SAG_DEG = {"shoulder_lift": 2.0, "elbow_flex": 2.0}  # a loaded joint hangs 2 to 3° low (+ = down)

STEP_S = 0.001  # the model's own step
SETTLED_S = 1.0  # with no new command for this long, the motors are where they were sent
END_S = 0.005  # how gently the last part of a turn ends


@dataclass
class _Servos:
    at: dict[str, float]
    speed: dict[str, float]
    goal: dict[str, float]  # the command that the motors follow now
    t: float
    waiting: deque = field(default_factory=deque)  # (when it counts, command)

    def send(self, now: float, goal: dict[str, float]) -> None:
        self.run(now)
        self.waiting.append((now + DELAY_S, dict(goal)))

    def run(self, now: float) -> None:
        if now - self.t > SETTLED_S:  # a long rest: straight to its end
            while self.waiting and self.waiting[0][0] <= now - SETTLED_S:
                self.goal = self.waiting.popleft()[1]
            self.at = {j: v + SAG_DEG.get(j, 0.0) for j, v in self.goal.items()}
            self.speed = dict.fromkeys(self.at, 0.0)
            self.t = now - SETTLED_S if self.waiting else now
        while self.t + STEP_S <= now:
            self.t += STEP_S
            while self.waiting and self.waiting[0][0] <= self.t:
                self.goal = self.waiting.popleft()[1]
            for j, want in self.goal.items():
                left = want + SAG_DEG.get(j, 0.0) - self.at[j]
                v = self.speed[j]
                if abs(left) < 1e-4 and abs(v) < 1e-2:
                    self.speed[j] = 0.0
                    continue
                far = abs(left)
                top = min(MAX_SPEED, math.sqrt(2 * MAX_ACCEL * far), far / END_S)
                dv = math.copysign(top, left) - v
                v += max(-MAX_ACCEL * STEP_S, min(MAX_ACCEL * STEP_S, dv))
                self.speed[j] = v
                self.at[j] += v * STEP_S


@dataclass
class SimulatedArm(FakeArm):
    clock: Callable[[], float] = time.monotonic
    _servos: _Servos | None = field(default=None, repr=False)
    # the executor's thread sends commands while the brain's loop reads
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def connect(self) -> None:
        super().connect()
        with self._lock:
            now = dict(self.joints)
            self._servos = _Servos(dict(now), dict.fromkeys(now, 0.0), now, self.clock())

    def read_measured(self) -> dict[str, float]:
        """Where the motors are."""
        self._require_connected()
        with self._lock:
            self._servos.run(self.clock())
            return dict(self._servos.at)

    def read_joints(self) -> dict[str, float]:
        self._require_connected()
        with self._lock:
            return self.read_measured() if self.stopped else dict(self.joints)

    def commanded_joints(self) -> dict[str, float]:
        with self._lock:
            return dict(self.joints)

    def move_joints(
        self, targets: dict[str, float], speed_scale: float, deg_per_s: float | None = None
    ) -> None:
        with self._lock:
            super().move_joints(targets, speed_scale, deg_per_s)
            if not self.stopped:
                self._servos.send(self.clock(), self.joints)

    def stop(self) -> None:
        with self._lock:
            super().stop()
            if self.connected:
                self.joints = self.read_measured()
                self._servos.send(self.clock(), self.joints)

    def hold_goal(self) -> None:
        """Freeze at the last goal, as the SO-101 does after an AI move arrived."""
        self._require_connected()
        with self._lock:
            self.stopped = True
