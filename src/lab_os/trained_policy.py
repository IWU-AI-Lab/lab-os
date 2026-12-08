"""The trained policy (SmolVLA) on the green follower, from the Training page (quick job 172).

The Training page's third choice, beside LeLab and LeRobot Control: LeRobot's `lerobot-rollout`
with its `base` strategy runs a trained checkpoint on the green follower and records nothing. Built
like LeRobot Control (`lab_os.lerobot_teleop`): the same green checks (the follower only), the
training calibration through a temporary copy, its calibration question never answered, and Stop
like Ctrl+C (the follower goes limp). It runs the training env's own `lerobot-rollout` (the
`lerobot` conda env, by its full path, never activated or changed; the builder, 2026-11-29): the
LeRobot that trained the checkpoint reads it.

Nothing goes into LeRobot's cache: the `base` strategy has no dataset, so nothing is written and
nothing is pushed to the Hub. The checkpoint is read where it is.

Which checkpoint: `trained_policy.path` in the place's `place.yaml` (`config/local/place.yaml` on
the lab desktop), else the newest `~/lerobot/outputs/train/*/checkpoints/last/pretrained_model`
(read only). The task sentence: `trained_policy.task`. How long it runs: `trained_policy.duration`
in seconds (0: until Stop), also on the Training page's card (issue #452).

The model loads before LeRobot connects the arm (about a minute for SmolVLA): the page shows
"Loading the model…" until LeRobot's control loop starts (its first action), then "Running".
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from lab_os import config
from lab_os import lerobot_teleop as lt

TITLE = "The trained policy"
DEFAULT_TASK = "Pick up the cube."
DEFAULT_DURATION_S = 60  # issue #452: it stops by itself (0: until Stop; lab-os sent 0 before)
FIRST_ACTION = "control loop started"  # lerobot 0.6.1 and 0.6.2, rollout/strategies/base.py
TRAIN_OUTPUTS = Path.home() / "lerobot" / "outputs" / "train"  # read only
TRAINING_ENV = Path.home() / "miniforge3" / "envs" / "lerobot"  # run only, never changed
TRAINING_ROLLOUT = TRAINING_ENV / "bin" / "lerobot-rollout"


def lerobot_version() -> str:
    """The training env's LeRobot version (its package folder's name), read only."""
    found = sorted(TRAINING_ENV.glob("lib/python*/site-packages/lerobot-*.dist-info"))
    return found[-1].name.removeprefix("lerobot-").removesuffix(".dist-info") if found else "?"


def settings(place: dict | None = None) -> tuple[Path | None, str]:
    """The checkpoint folder and the task sentence (`place.yaml` → `trained_policy`)."""
    place = config.load_yaml("place.yaml") if place is None else place
    raw = place.get("trained_policy") or {}
    task = str(raw.get("task") or DEFAULT_TASK)
    if raw.get("path"):
        return Path(os.path.expanduser(str(raw["path"]))), task
    return newest_checkpoint(TRAIN_OUTPUTS), task


def duration(place: dict | None = None) -> int:
    """How long the policy runs, in whole seconds (`place.yaml` → `trained_policy.duration`);
    0 runs it until Stop."""
    place = config.load_yaml("place.yaml") if place is None else place
    raw = (place.get("trained_policy") or {}).get("duration", DEFAULT_DURATION_S)
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return DEFAULT_DURATION_S


def newest_checkpoint(outputs: Path) -> Path | None:
    """The newest training run's last checkpoint (only reads the folder)."""
    found = [p for p in outputs.glob("*/checkpoints/last/pretrained_model") if p.is_dir()]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


IMAGES = "observation.images."
# The builder's recordings call the green stand camera "tower" (cube-to-box-v1, 2026-11-05).
RECORDED_AS = {"tower": "stand"}


def policy_cameras(checkpoint: Path) -> dict[str, str] | None:
    """lab-os's camera name → the policy's camera name, else None (no config.json).

    A training with `--rename_map` (SmolVLA: tower → camera1, wrist → camera2) keeps it in
    train_config.json: the rollout needs the same map. Without one, the policy's own names
    (config.json → input_features); `empty_camera_*` are the policy's padding, never plugged in."""
    try:
        raw = json.loads((checkpoint / "config.json").read_text())
    except (OSError, ValueError):
        return None
    try:
        renames = json.loads((checkpoint / "train_config.json").read_text()).get("rename_map")
    except (OSError, ValueError):
        renames = None
    if renames:
        pairs = [
            (a, b) for a, b in renames.items() if a.startswith(IMAGES) and b.startswith(IMAGES)
        ]
    else:
        pairs = [(k, k) for k in raw.get("input_features", {}) if k.startswith(IMAGES)]
    names = {a[len(IMAGES) :]: b[len(IMAGES) :] for a, b in pairs}
    return {RECORDED_AS.get(a, a): b for a, b in names.items() if not b.startswith("empty_camera")}


@dataclass
class Plan(lt.Plan):
    """LeRobot Control's plan (the follower only) and the policy."""

    checkpoint: Path = Path()
    task: str = DEFAULT_TASK
    rename: dict[str, str] = field(default_factory=dict)  # lab-os's camera → the policy's
    duration_s: int = DEFAULT_DURATION_S  # 0: until Stop


def check(place: dict | None = None, busy: str = "", **kw) -> tuple[lt.Check, Plan]:
    """Is it safe to run the trained policy on the green follower now? Opens nothing. `kw`: as for
    `lerobot_teleop.check`; `busy`: LeRobot Control, when it runs."""
    c, base = lt.check(leader=False, busy=busy, **kw)
    plan = Plan(**vars(base))
    if not TRAINING_ROLLOUT.exists():
        c.add(False, f"No lerobot-rollout in the lerobot conda env ({TRAINING_ROLLOUT})")
    checkpoint, plan.task = settings(place)
    plan.duration_s = duration(place)
    if checkpoint is None:
        c.add(False, "No trained policy found: set trained_policy.path in config/local/place.yaml")
        return c, plan
    cameras = policy_cameras(checkpoint)
    if cameras is None:
        c.add(False, f"No trained policy (no config.json) in {checkpoint}")
        return c, plan
    plan.checkpoint = checkpoint
    c.add(True, f"Trained policy: {checkpoint.parent.parent.parent.name} (in {checkpoint})")
    ours, theirs = sorted(plan.cameras), sorted(cameras)
    if theirs != ours:
        c.add(
            False,
            f"The policy was trained with the cameras {', '.join(theirs) or 'none'}, but "
            f"{', '.join(ours) or 'none'} are plugged in",
        )
    plan.rename = {a: b for a, b in cameras.items() if a != b}
    return c, plan


def command(plan: Plan, calibration_dir: Path) -> list[str]:
    """The training env's rollout of the trained policy on the green follower: no dataset, no Hub,
    no Rerun, no spoken events (the hub speaks), and limp at the end (as LeRobot Control's Stop)."""
    cameras = {
        name: {
            "type": "opencv",
            "index_or_path": path,
            "width": 640,
            "height": 480,
            "fps": 30,
            "fourcc": "MJPG",
        }  # fmt: skip
        for name, path in plan.cameras.items()
    }
    rename = {IMAGES + a: IMAGES + b for a, b in plan.rename.items()}
    return [
        str(TRAINING_ROLLOUT),
        "--strategy.type=base",
        f"--policy.path={plan.checkpoint}",
        "--robot.type=so101_follower",
        f"--robot.port={plan.follower_port}",
        f"--robot.id={lt.FOLLOWER_ID}",
        f"--robot.calibration_dir={calibration_dir / 'robot'}",
        f"--robot.cameras={json.dumps(cameras)}",
        *([f"--rename_map={json.dumps(rename)}"] if rename else []),
        f"--task={plan.task}",
        f"--duration={plan.duration_s}",
        "--return_to_initial_position=false",
        "--play_sounds=false",
    ]  # fmt: skip


class Runner(lt.Runner):
    """The one trained policy the brain runs. `phase`: "loading" until the first action, then
    "running"."""

    title = TITLE
    starting = "Loading the model…"

    def _reset(self) -> None:
        self.phase = "loading"

    def argv(self, plan: Plan, calibration_dir: Path) -> list[str]:
        return command(plan, calibration_dir)

    def env(self) -> dict[str, str]:
        return lt.child_env()  # the training env's program: not lab-os's own PATH

    def _on_line(self, line: str) -> None:
        if FIRST_ACTION in line:
            self.phase = "running"

    def _ended(self, code: int) -> str:
        said = super()._ended(code)
        if code and getattr(self, "phase", "") == "loading":
            said += (
                f" It stopped before its first action. The lerobot env's LeRobot is "
                f"{lerobot_version()}: the checkpoint may need another version. "
                "Do not change the lerobot env."
            )
        return said

    def state(self) -> dict:
        running = self.running()
        phase = getattr(self, "phase", "") if running else ""
        return super().state() | {"phase": phase}


RUNNER = Runner()
