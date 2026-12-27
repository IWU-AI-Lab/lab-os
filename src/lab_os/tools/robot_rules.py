"""The robot tools' rules (lab_os.tools.robot): the numbers every move keeps, the
refusal, the venue's per-call limits, and the named poses and gestures.
"""

import contextvars
import logging
import math
from dataclasses import dataclass, fields, replace
from pathlib import Path

import yaml

from lab_os import config
from lab_os.tools import pose_view as pv
from lab_os.venues import Venue

log = logging.getLogger(__name__)

LIMIT_MARGIN_DEG = 3.0  # moves stay this far inside each joint limit (same as teleop)
LINE_STEP_CM = 1.0  # move_to: one IK waypoint per cm, so the gripper moves in a straight line
REACH_TOLERANCE_CM = 0.5  # "reached" = the IK lands this close...
ANGLE_TOLERANCE_DEG = 5.0  # ...with the tool angle this close
SUBSTEP_DEG = 5.0  # near full stretch 1 cm can need ~20° of joint motion: split such steps so
# the gripper stays on the line between waypoints
# A simulated arm (issue #779): its executor makes one smooth curve of the points, so a point each
# 3 cm keeps the gripper on the line, and a new target during a move does not wait for the plan.
FAST_STEPS = 3.0  # times as far between two points as above
FAST_DAMPING = 0.005  # the solver's: a third of its rounds in the worst cases
MAX_WAYPOINT_JUMP_DEG = 30.0  # more than this for 1 cm of path = a flip of the arm: refuse
HOLD_S = 0.5  # after the last waypoint, keep sending it this long so trailing servos catch up
SETTLE_S = 0.2  # after the hold and the freeze, before reading where the arm really is
# The pick numbers (hover height, jaw depth, the jaws' side, tool angles, "holding"), the
# allowances ("stopped short") and the skills are each robot's: its profile in config/robots/.
DOWN_DEG = 180.0  # tool angle: pointing straight down
SHORT_PCT = 5.0  # the gripper's opening ended further than this from the one asked for
FLOOR_SAMPLES = 20  # points checked along a joint-space move
# The move tools: a picture before and after each call, and what preview_move checks.
MOVE_TOOLS = ("move_joints", "gripper", "go_to_pose", "move_to", "pick_at", "place_at")
# On a simulated arm, one of these during a move of the same AI replaces its target (issue #779)
REPLACING = ("move_joints", "gripper", "go_to_pose", "move_to")
PREVIEW_MAX = 20  # moves in one preview
BIG_SWING_DEG = 45.0  # preview: a joint that turns more than this in one move gets a warning
PICTURE_WAIT_S = 4.0  # a camera that gives no picture this long is left out
PICTURE_WIDTH_PX = 640
# A simulated arm's move is over: the motors are still, or this long passed
STILL_WAIT_S, STILL_LOOK_S, STILL_MOVED_DEG = 0.4, 0.03, 0.05
# In this task: a preview's planned joints (nothing moves), or a move tool already running (its
# own steps take no pictures). Per task, so a real move and a preview at once never mix.
PREVIEW: contextvars.ContextVar[dict | None] = contextvars.ContextVar("preview", default=None)
# The move tool's call that the AI made: (its number, the tool); its own steps are part of it
MOVE_CALL: contextvars.ContextVar[tuple[int, str] | None] = contextvars.ContextVar(
    "move_call", default=None
)
IN_MOVE: contextvars.ContextVar[bool] = contextvars.ContextVar("in_move", default=False)

# A move that ended so: nothing more of its request moves ("replaced", "braked": issue #779)
ENDED = ("stopped", "disconnected", "replaced", "braked")
REPLACED_NOTE = "A newer move of yours replaced this one: the arm goes to its target instead."


def ended_at(result: str, step: int, more: str = "") -> str:
    """Why a pick_at or place_at ended at this step (its result is one of ENDED)."""
    after = REPLACED_NOTE if result == "replaced" else "Don't move again until the user says so."
    return f"{result} at step {step}.{more} {after}"


class Refused(Exception):
    """A request the brain won't carry out. The message tells the AI why and what to do."""


@dataclass(frozen=True)
class AiLimits:
    """Per-call limits, from the venue's `ai_tools` section (config/venues/)."""

    max_joint_change_deg: float = 30.0
    max_move_cm: float = 10.0
    min_z_cm: float = 1.0
    deg_per_s: float = 60.0  # the fastest joint's speed at speed scale 1 (venue scale on top)

    @classmethod
    def from_venue(cls, venue: Venue) -> "AiLimits":
        known = {f.name for f in fields(cls)}
        for key in set(venue.ai_tools) - known:
            log.warning("venue %s: unknown ai_tools setting %r (ignored)", venue.name, key)
        limits = cls(**{k: float(v) for k, v in venue.ai_tools.items() if k in known})
        if not venue.per_move_limit:  # switched off in the venue (Settings → Robots)
            limits = replace(limits, max_joint_change_deg=math.inf, max_move_cm=math.inf)
        if not venue.floor:
            limits = replace(limits, min_z_cm=-math.inf)
        return limits

    def per_call(self) -> dict:
        """For arm_status: the numbers, or "off" for a limit that's switched off."""
        values = {
            "max_joint_change_deg": self.max_joint_change_deg,
            "max_move_cm": self.max_move_cm,
            "min_z_cm": self.min_z_cm,
        }
        return {k: v if math.isfinite(v) else "off" for k, v in values.items()}


def load_poses(path: Path | None = None) -> dict[str, dict[str, dict[str, float]]]:
    """Named poses per arm model (poses.yaml: the place's own, else config/poses.yaml)."""
    raw = yaml.safe_load((path or config.shared_path("poses.yaml")).read_text()) or {}
    return {
        model: {name: {j: float(v) for j, v in joints.items()} for name, joints in poses.items()}
        for model, poses in raw.items()
    }


def load_gestures(path: Path | None = None) -> dict[str, dict[str, dict]]:
    """Fixed moves per arm model (gestures.yaml: the place's own, else config/gestures.yaml):
    {model: {name: {"from": pose, "steps": [{joint: degrees relative to the pose}]}}}."""
    path = path or config.shared_path("gestures.yaml")
    raw = (yaml.safe_load(path.read_text()) if path.is_file() else None) or {}
    return {
        model: {
            name: {
                "from": str(g["from"]),
                "steps": [{j: float(v) for j, v in step.items()} for step in g.get("steps") or []],
            }
            for name, g in gestures.items()
        }
        for model, gestures in raw.items()
    }


def angle_diff(a: float, b: float) -> float:
    return (a - b + 180.0) % 360.0 - 180.0


def check_marks(marks: list) -> list[dict]:
    """pose_view's marks: points (cm) to draw, e.g. where the AI thinks the cube is."""
    if not isinstance(marks, list) or len(marks) > pv.MAX_MARKS:
        raise Refused(f"marks must be a list of at most {pv.MAX_MARKS} points")
    out = []
    for m in marks:
        if not isinstance(m, dict) or not {"x_cm", "y_cm", "z_cm"} <= set(m):
            raise Refused(
                'each mark needs x_cm, y_cm and z_cm, e.g. {"x_cm": 15, "y_cm": 5, '
                '"z_cm": 1.5, "label": "cube", "size_cm": 3}'
            )
        check_finite(**{k: m[k] for k in ("x_cm", "y_cm", "z_cm")})
        size = m.get("size_cm") or 0
        check_finite(size_cm=size)
        if not 0 <= size <= 30 or any(abs(m[k]) > 200 for k in ("x_cm", "y_cm", "z_cm")):
            raise Refused("marks must be within 200 cm of the base, size_cm 0–30")
        out.append(
            {k: m[k] for k in ("x_cm", "y_cm", "z_cm")}
            | {"label": str(m.get("label") or "")[:30], "size_cm": float(size)}
        )
    return out


def check_finite(**values: float) -> None:
    for name, v in values.items():
        if not isinstance(v, int | float) or not math.isfinite(v):
            raise Refused(f"{name} must be a number, got {v!r}")
