"""The trained policy (SmolVLA) on the green follower, from the Training page (quick job 172).

The Training page's third choice, beside LeLab and LeRobot Control: LeRobot's `lerobot-rollout`
with its `base` strategy runs a trained checkpoint on the green follower and records nothing. Built
like LeRobot Control (`lab_os.lerobot_teleop`): lab-os's own `so101` extra (never the `lerobot`
conda env), the same green checks (the follower only), the training calibration through a temporary
copy, its calibration question never answered, and Stop like Ctrl+C (the follower goes limp).

Nothing goes into LeRobot's cache: the `base` strategy has no dataset, so nothing is written and
nothing is pushed to the Hub. The checkpoint is read where it is.

Which checkpoint: `trained_policy.path` in the place's `place.yaml` (`config/local/place.yaml` on
the lab desktop), else the newest `~/lerobot/outputs/train/*/checkpoints/last/pretrained_model`
(read only). The task sentence: `trained_policy.task`.

The model loads before LeRobot connects the arm (about a minute for SmolVLA): the page shows
"Loading the model…" until LeRobot's control loop starts (its first action), then "Running".
"""

import importlib.metadata
import json
import os
from dataclasses import dataclass
from pathlib import Path

from lab_os import config
from lab_os import lerobot_teleop as lt

TITLE = "The trained policy"
DEFAULT_TASK = "Pick up the cube."
FIRST_ACTION = "control loop started"  # lerobot 0.6.1, rollout/strategies/base.py
TRAIN_OUTPUTS = Path.home() / "lerobot" / "outputs" / "train"  # read only


def lerobot_version() -> str:
    try:
        return importlib.metadata.version("lerobot")
    except importlib.metadata.PackageNotFoundError:
        return "not installed"


def settings(place: dict | None = None) -> tuple[Path | None, str]:
    """The checkpoint folder and the task sentence (`place.yaml` → `trained_policy`)."""
    place = config.load_yaml("place.yaml") if place is None else place
    raw = place.get("trained_policy") or {}
    task = str(raw.get("task") or DEFAULT_TASK)
    if raw.get("path"):
        return Path(os.path.expanduser(str(raw["path"]))), task
    return newest_checkpoint(TRAIN_OUTPUTS), task


def newest_checkpoint(outputs: Path) -> Path | None:
    """The newest training run's last checkpoint (only reads the folder)."""
    found = [p for p in outputs.glob("*/checkpoints/last/pretrained_model") if p.is_dir()]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def policy_cameras(checkpoint: Path) -> list[str] | None:
    """The camera names the policy was trained with (config.json → input_features), else None."""
    try:
        raw = json.loads((checkpoint / "config.json").read_text())
    except (OSError, ValueError):
        return None
    prefix = "observation.images."
    return sorted(k[len(prefix) :] for k in raw.get("input_features", {}) if k.startswith(prefix))


@dataclass
class Plan(lt.Plan):
    """LeRobot Control's plan (the follower only) and the policy."""

    checkpoint: Path = Path()
    task: str = DEFAULT_TASK


def check(place: dict | None = None, busy: str = "", **kw) -> tuple[lt.Check, Plan]:
    """Is it safe to run the trained policy on the green follower now? Opens nothing. `kw`: as for
    `lerobot_teleop.check`; `busy`: LeRobot Control, when it runs."""
    c, base = lt.check(leader=False, busy=busy, **kw)
    plan = Plan(**vars(base))
    checkpoint, plan.task = settings(place)
    if checkpoint is None:
        c.add(False, "No trained policy found: set trained_policy.path in config/local/place.yaml")
        return c, plan
    cameras = policy_cameras(checkpoint)
    if cameras is None:
        c.add(False, f"No trained policy (no config.json) in {checkpoint}")
        return c, plan
    plan.checkpoint = checkpoint
    c.add(True, f"Trained policy: {checkpoint.parent.parent.parent.name} (in {checkpoint})")
    ours = sorted(plan.cameras)
    if cameras != ours:
        c.add(
            False,
            f"The policy was trained with the cameras {', '.join(cameras) or 'none'}, but "
            f"{', '.join(ours) or 'none'} are plugged in",
        )
    return c, plan


def command(plan: Plan, calibration_dir: Path) -> list[str]:
    """LeRobot's rollout of the trained policy on the green follower: no dataset, no Hub, no Rerun,
    no spoken events (the hub speaks), and limp at the end (as LeRobot Control's Stop)."""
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
    return [
        "uv", "run", "--extra", "so101", "lerobot-rollout",
        "--strategy.type=base",
        f"--policy.path={plan.checkpoint}",
        "--robot.type=so101_follower",
        f"--robot.port={plan.follower_port}",
        f"--robot.id={lt.FOLLOWER_ID}",
        f"--robot.calibration_dir={calibration_dir / 'robot'}",
        f"--robot.cameras={json.dumps(cameras)}",
        f"--task={plan.task}",
        "--duration=0",
        "--return_to_initial_position=false",
        "--play_sounds=false",
    ]  # fmt: skip


class Runner(lt.Runner):
    """The one trained policy the brain runs. `phase`: "loading" until the first action, then
    "running"."""

    title = TITLE
    starting = "Loading the model…"
    stopped = "The trained policy stopped. The green follower is limp."

    def _reset(self) -> None:
        self.phase = "loading"

    def argv(self, plan: Plan, calibration_dir: Path) -> list[str]:
        return command(plan, calibration_dir)

    def _on_line(self, line: str) -> None:
        if FIRST_ACTION in line:
            self.phase = "running"

    def _ended(self, code: int) -> str:
        said = super()._ended(code)
        if code and getattr(self, "phase", "") == "loading":
            said += (
                f" It stopped before its first action. lab-os's LeRobot is {lerobot_version()}: "
                "the checkpoint may need another version. Do not change the lerobot env."
            )
        return said

    def state(self) -> dict:
        running = self.running()
        phase = getattr(self, "phase", "") if running else ""
        return super().state() | {"phase": phase}


RUNNER = Runner()
