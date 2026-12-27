"""Robot profiles (embodiments): what each kind of robot is and what it can do (issue #565).

One YAML file per kind of robot in config/robots/ (a place may add or replace files in its own
robots/ folder). A profile names the drivers' `model`s it is for, its joints, its kinematics and
3D model, its reach, its cameras, its allowances ("stopped short"), its gripper with the numbers
pick_at uses, and its skills. The AI tools read the profile, so the shared code names no robot:
a new robot is a driver plus a profile (docs/dev/robot-profiles.md).
"""

import functools
import importlib
import logging
import math
from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml

from lab_os import REPO_ROOT, config

log = logging.getLogger(__name__)

FOLDER = "robots"  # in config/ and in a place's folder

# What each known skill needs from the profile. A profile may name other skills too (a new
# robot's own tools); those are not checked here.
NEEDS = {
    "move_joints": (),
    "go_to_pose": (),
    "gripper": ("gripper",),
    "move_to": ("kinematics",),
    "pick_at": ("kinematics", "gripper"),
    "place_at": ("kinematics", "gripper"),
    "pose_view": ("kinematics", "urdf"),
    "drive": (),
    "turn": (),
    "look": (),
    "approach": (),
    "camera": (),
}
# The AI tools that move an arm or draw it, by the skill each needs. The read tools (arm_status,
# list_poses), the cameras and stop work for every robot.
ARM_SKILLS = (
    "move_joints",
    "gripper",
    "go_to_pose",
    "move_to",
    "pick_at",
    "place_at",
    "pose_view",
)


class ProfileError(ValueError):
    """A profile file that can't be used. The message names the file and the problem."""


@dataclass(frozen=True)
class Gripper:
    """A gripper, and the numbers pick_at and place_at use for it (config/robots/so101.yaml
    explains each)."""

    open_dir: tuple[float, float, float] | None = None  # moving jaw, in the wrist_roll frame
    jaw_side_cm: float = 0.0
    jaw_depth_cm: float = 2.0
    empty_close_pct: float = 5.0
    pick_above_cm: float = 6.0
    pick_height_cm: tuple[float, float] = (0.5, 8.0)
    pick_off_cm: float = 1.5
    pick_angles_deg: tuple[float, ...] = (180.0, 170.0, 160.0, 150.0, 140.0, 130.0, 120.0)
    place_open_pct: float = 15.0
    place_high_cm: float = 0.5


@dataclass(frozen=True)
class Trim:
    """The one small correction after a move that hangs low (issue #693; config/robots/so101.yaml
    explains each number)."""

    over_cm: float = 0.3
    gain: float = 0.6
    max_deg: float = 4.0
    max_off_cm: float = 3.0
    max_load_pct: float = 80.0


@dataclass(frozen=True)
class Profile:
    name: str  # the file's name: so101, xarm, raspbot, fake, ...
    title: str
    kind: str = "arm"  # arm, car, ...
    models: tuple[str, ...] = ()
    joints: tuple[str, ...] = ()
    kinematics: dict = field(default_factory=dict)  # {urdf, tip, roll_sign, pivot} or {class}
    urdf: Path | None = None  # the 3D model
    reach_cm: tuple[float, float] | None = None
    cameras: tuple[str, ...] = ()  # roles: the devices called <robot>-cam-<role>
    short_cm: float = 0.5
    short_deg: float = 4.0
    gripper: Gripper | None = None
    trim: Trim | None = None  # None: no correction after a move
    # Arm Control's follow speed at 100 %: the fastest a joint turns in 1:1 mode, and in relative
    # mode where 1:1 is available (°/s; issue #776). 0: the robot has no 1:1 mode
    follow_deg_per_s: float = 0.0
    skills: tuple[str, ...] = ()

    def has(self, skill: str) -> bool:
        return skill in self.skills

    def make_kinematics(self):
        """The profile's kinematics (lab_os.kinematics), or None for a robot without any."""
        return _kinematics(self.name, tuple(sorted(self.kinematics.items())))

    def summary(self) -> dict:
        """What the AI is told (arm_status, raspbot_status)."""
        out = {"robot": self.name, "robot_title": self.title, "skills": list(self.skills)}
        if self.reach_cm:
            out["reach_cm"] = list(self.reach_cm)
        return out


@functools.cache
def _kinematics(name: str, spec: tuple):
    from lab_os.kinematics import UrdfKinematics, load_chain

    spec = dict(spec)
    if not spec:
        return None
    if "class" in spec:
        module, _, attr = spec["class"].partition(":")
        return getattr(importlib.import_module(module), attr)()
    chain = load_chain(REPO_ROOT / spec["urdf"], spec["tip"])
    return UrdfKinematics(
        chain, roll_sign=float(spec.get("roll_sign", 1.0)), pivot=spec.get("pivot", "wrist_flex")
    )


def _pair(v) -> tuple[float, float] | None:
    return None if v is None else (float(v[0]), float(v[1]))


def _speed(v, where: str) -> float:
    try:
        speed = float(v or 0)
    except (TypeError, ValueError):
        speed = math.nan
    if not math.isfinite(speed) or speed < 0:
        raise ProfileError(f"{where}: follow_deg_per_s must be a number of 0 or more, not {v!r}")
    return speed


def parse(name: str, raw: dict, source: str = "") -> Profile:
    """A profile from one YAML file's contents. Raises ProfileError with the file and problem."""
    where = source or name
    known = {f.name for f in fields(Profile)} | {"allowances"}
    unknown = set(raw) - known
    if unknown:
        raise ProfileError(f"{where}: unknown fields {sorted(unknown)}")
    grip = raw.get("gripper")
    gripper = None
    if grip is not None:
        gknown = {f.name for f in fields(Gripper)}
        if set(grip) - gknown:
            raise ProfileError(f"{where}: unknown gripper fields {sorted(set(grip) - gknown)}")
        g = dict(grip)
        if g.get("open_dir") is not None:
            g["open_dir"] = tuple(float(v) for v in g["open_dir"])
        if "pick_height_cm" in g:
            g["pick_height_cm"] = _pair(g["pick_height_cm"])
        if "pick_angles_deg" in g:
            g["pick_angles_deg"] = tuple(float(v) for v in g["pick_angles_deg"])
        for k in (
            "jaw_side_cm",
            "jaw_depth_cm",
            "empty_close_pct",
            "pick_above_cm",
            "pick_off_cm",
            "place_open_pct",
            "place_high_cm",
        ):
            if k in g:
                g[k] = float(g[k])
        gripper = Gripper(**g)
    trim = None
    if raw.get("trim") is not None:
        tknown = {f.name for f in fields(Trim)}
        if set(raw["trim"]) - tknown:
            raise ProfileError(f"{where}: unknown trim fields {sorted(set(raw['trim']) - tknown)}")
        trim = Trim(**{k: float(v) for k, v in raw["trim"].items()})
    allow = raw.get("allowances") or {}
    profile = Profile(
        name=name,
        title=str(raw.get("title") or name),
        kind=str(raw.get("kind") or "arm"),
        models=tuple(raw.get("models") or ()),
        joints=tuple(raw.get("joints") or ()),
        kinematics=dict(raw.get("kinematics") or {}),
        urdf=Path(raw["urdf"]) if raw.get("urdf") else None,
        reach_cm=_pair(raw.get("reach_cm")),
        cameras=tuple(raw.get("cameras") or ()),
        short_cm=float(allow.get("short_cm", 0.5)),
        short_deg=float(allow.get("short_deg", 4.0)),
        gripper=gripper,
        trim=trim,
        follow_deg_per_s=_speed(raw.get("follow_deg_per_s"), where),
        skills=tuple(raw.get("skills") or ()),
    )
    for skill in profile.skills:
        for need in NEEDS.get(skill, ()):
            if not getattr(profile, need):
                raise ProfileError(f"{where}: the skill {skill} needs a {need} section")
    for skill in ("pick_at", "place_at"):
        if profile.has(skill) and not (profile.has("move_to") and profile.has("gripper")):
            raise ProfileError(f"{where}: the skill {skill} needs the skills move_to and gripper")
    return profile


@functools.cache
def _load(folders: tuple[Path, ...]) -> dict[str, Profile]:
    out: dict[str, Profile] = {}
    for folder in folders:  # later folders (the place's own) replace earlier files of that name
        for path in sorted(folder.glob("*.yaml")):
            raw = yaml.safe_load(path.read_text()) or {}
            out[path.stem] = parse(path.stem, raw, str(path))
    return out


def load_profiles() -> dict[str, Profile]:
    """Every profile: config/robots/, then the active place's own robots/ folder."""
    folders = [config.DEFAULT_DIR / FOLDER]
    own = config.active_dir() / FOLDER
    if own != folders[0] and own.is_dir():
        folders.append(own)
    return _load(tuple(folders))


def profile_for(model: str) -> Profile:
    """The profile for a driver's `model` ("so101", "xarm1s", "raspbot", ...). A model with no
    profile gets a bare one (joints and named poses only), so a new driver still runs."""
    for p in load_profiles().values():
        if model in p.models:
            return p
    log.warning("no robot profile for the model %r (config/robots/): joints and poses only", model)
    return Profile(name=model, title=model, models=(model,), skills=("move_joints", "go_to_pose"))
