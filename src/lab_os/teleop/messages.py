"""Parsing for the messages input pages send (format: docs/dev/protocol.md).

Two kinds of input: *pose* input (`xr_input`: where a hand/controller is; Quest, glove, ...) and
*joint* input (`joint_input`: how fast to turn each motor; keyboard/mouse jogging). Pose input
may go through IK; joint input never does.
"""

from dataclasses import dataclass

Vec3 = tuple[float, float, float]
Quat = tuple[float, float, float, float]  # x, y, z, w

BUTTON_NAMES = ("a", "b", "thumbstick")


@dataclass(frozen=True)
class ControllerState:
    """One controller in one frame. `pos`/`quat` are None when tracking is lost."""

    pos: Vec3 | None
    quat: Quat | None
    trigger: float
    grip: float
    buttons: dict[str, bool]
    thumbstick: tuple[float, float]
    # The headset's cameras don't see it: `pos` is a guess (WebXR's emulatedPosition, issue #648)
    estimated: bool = False

    @property
    def tracked(self) -> bool:
        return self.pos is not None and self.quat is not None


@dataclass(frozen=True)
class XRFrame:
    t: float  # sender's clock, milliseconds (only meaningful relative to other frames)
    hands: dict[str, ControllerState]  # "left" / "right"; a missing key = controller not present
    # True when `pos` is measured from the 3D arm's base (turned with it): the page knows where the
    # arm is, so the 1:1 mode can put the gripper where the hand is. Else only differences count.
    arm_frame: bool = False
    # True when a turn of the hand should turn the gripper about its wrist (the wrist stays where
    # the hand puts it), not about the gripper point: the webcam page (quick job 120). Else the
    # gripper point stays and the whole arm moves to tilt it, as with the Quest.
    pivot_wrist: bool = False


def _floats(value, n: int, what: str) -> tuple[float, ...]:
    if not isinstance(value, list | tuple) or len(value) != n:
        raise ValueError(f"{what}: expected {n} numbers, got {value!r}")
    return tuple(float(v) for v in value)


def _unit(value, what: str) -> float:
    v = float(value)
    if not 0.0 <= v <= 1.0:
        raise ValueError(f"{what}: expected 0..1, got {v}")
    return v


def parse_controller(raw: dict) -> ControllerState:
    pos = raw.get("pos")
    quat = raw.get("quat")
    buttons = raw.get("buttons") or {}
    return ControllerState(
        pos=None if pos is None else _floats(pos, 3, "pos"),
        quat=None if quat is None else _floats(quat, 4, "quat"),
        trigger=_unit(raw.get("trigger", 0.0), "trigger"),
        grip=_unit(raw.get("grip", 0.0), "grip"),
        buttons={name: bool(buttons.get(name, False)) for name in BUTTON_NAMES},
        thumbstick=_floats(raw.get("thumbstick", [0.0, 0.0]), 2, "thumbstick"),
        estimated=bool(raw.get("estimated", False)),
    )


def parse_frame(raw: dict) -> XRFrame:
    """Parse an `xr_input` message. Raises ValueError on anything malformed."""
    if raw.get("type") != "xr_input":
        raise ValueError(f"not an xr_input message: {raw.get('type')!r}")
    hands = raw.get("hands")
    if not isinstance(hands, dict):
        raise ValueError("hands: expected an object")
    return XRFrame(
        t=float(raw.get("t", 0.0)),
        hands={side: parse_controller(c) for side, c in hands.items() if side in ("left", "right")},
        arm_frame=raw.get("frame") == "arm",
        pivot_wrist=raw.get("pivot") == "wrist",
    )


@dataclass(frozen=True)
class JointFrame:
    """Joint jogging: per joint, a speed from -1 to 1 (fraction of the jog speed). Joints not
    listed (or not on this arm) hold still. `held`: a motor key or mouse button is down, also when
    every rate is 0 (issue #647)."""

    t: float
    rates: dict[str, float]
    held: bool = False


def parse_joint_frame(raw: dict) -> JointFrame:
    """Parse a `joint_input` message. Raises ValueError on anything malformed."""
    if raw.get("type") != "joint_input":
        raise ValueError(f"not a joint_input message: {raw.get('type')!r}")
    rates = raw.get("rates")
    if not isinstance(rates, dict):
        raise ValueError("rates: expected an object")
    out = {}
    for name, v in rates.items():
        v = float(v)
        if not -1.0 <= v <= 1.0:
            raise ValueError(f"rates.{name}: expected -1..1, got {v}")
        out[str(name)] = v
    return JointFrame(t=float(raw.get("t", 0.0)), rates=out, held=raw.get("held") is True)
