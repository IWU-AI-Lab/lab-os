"""A software-only arm: same interface as a real one; records every command, moves nothing. It
arrives at once: for the tests. The brain drives `lab_os.robots.simulated.SimulatedArm`, whose
servos move like real ones (issue #779)."""

import math
from dataclasses import dataclass, field

from lab_os.robots.base import JointLimit

SO101_JOINTS = (
    "shoulder_pan",
    "shoulder_lift",
    "elbow_flex",
    "wrist_flex",
    "wrist_roll",
    "gripper",
)

# Joint limits (radians) from models/so101/so101_new_calib.urdf, so the fake arm behaves like one.
SO101_LIMITS_RAD = {
    "shoulder_pan": (-1.91986, 1.91986),
    "shoulder_lift": (-1.74533, 1.74533),
    "elbow_flex": (-1.69, 1.69),
    "wrist_flex": (-1.65806, 1.65806),
    "wrist_roll": (-2.74385, 2.84121),
    "gripper": (-0.174533, 1.74533),
}


# Where the fake arm (and so teleop) starts: the `ready` pose in config/poses.yaml, a working pose
# with room to move every way (the IK teleop drives the gripper from here). URDF zero is an "L":
# upper arm up, forearm and gripper forward; this leans the upper arm back a little, the forearm
# down and the gripper tilted toward the table, fingertips ~26 cm out and 5 cm up.
SO101_READY = {  # was SO101_HOME until quick job 20 (home is the folded pose now)
    "shoulder_pan": 0.0,
    "shoulder_lift": -20.0,
    "elbow_flex": 40.0,
    "wrist_flex": 40.0,
    "wrist_roll": 0.0,
    "gripper": 30.0,
}


def so101_limits() -> dict[str, JointLimit]:
    return {
        j: JointLimit(math.degrees(lo), math.degrees(hi))
        for j, (lo, hi) in SO101_LIMITS_RAD.items()
    }


@dataclass
class FakeArm:
    name: str = "fake-arm"
    model: str = "so101"  # which 3D model the viewer draws
    joint_names: tuple[str, ...] = SO101_JOINTS
    limits: dict[str, JointLimit] = field(default_factory=so101_limits)
    connected: bool = False
    plugged: bool = True  # tests: False = its USB is unplugged (port_present, connect)
    stopped: bool = False
    joints: dict[str, float] = field(default_factory=lambda: dict(SO101_READY))
    log: list[tuple[str, dict[str, float], float]] = field(default_factory=list)

    def connect(self) -> None:
        if not self.plugged:
            raise LookupError(f"{self.name} isn't plugged in")
        self.connected = True

    def port_present(self) -> bool:
        """Like a real arm's USB check (the teleop loop asks every half second)."""
        return self.plugged

    def drop(self) -> None:
        """Let go after the USB went (nothing is written)."""
        self.connected = False

    def read_joints(self) -> dict[str, float]:
        self._require_connected()
        return dict(self.joints)

    def move_joints(
        self, targets: dict[str, float], speed_scale: float, deg_per_s: float | None = None
    ) -> None:
        self._require_connected()
        if self.stopped:
            return
        unknown = set(targets) - set(self.joint_names)
        if unknown:
            raise KeyError(f"unknown joints: {sorted(unknown)}")
        speed_scale = min(max(speed_scale, 0.0), 1.0)
        # Like a real driver: clamp to the limits, but a joint already outside them (moved by
        # hand, older limits) may stay where it is or move back, never jump into range.
        clamped = {
            j: min(
                max(v, min(self.limits[j].low, self.joints[j])),
                max(self.limits[j].high, self.joints[j]),
            )
            for j, v in targets.items()
        }
        self.joints.update(clamped)  # the fake arm arrives instantly
        self.log.append(("move", clamped, speed_scale))

    def stop(self) -> None:
        self.stopped = True
        self.log.append(("stop", {}, 0.0))

    def resume(self) -> None:
        self.stopped = False

    def close(self) -> None:
        self.connected = False

    def _require_connected(self) -> None:
        if not self.connected:
            raise RuntimeError(f"{self.name} is not connected")
