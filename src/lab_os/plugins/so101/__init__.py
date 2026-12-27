"""The SO-101 arm (LeRobot's), followers and leaders: driven through the shared teleop loop.

Its parts: the driver (driver.py: LeRobot's Feetech bus, the `so101` extra), the motor setup for
our own arms (setup.py: never for a borrowed one, AGENTS.md), the Training page for the green set
(training.py, lelab.py, web/training.html), its setup checks (checks.py), its 3D model
(web/model.js, from models/so101/) and the hooks below (brain.py). The shared fake arm
(`lab_os.robots.simulated.SimulatedArm`, `--arm fake`) is a software SO-101.
"""

from pathlib import Path

from lab_os.plugins.base import MonitorKind, Page, Requirements, RobotPlugin, arm_top_speeds


def _hook(name: str):
    def call(*args, **kwargs):
        from lab_os.plugins.so101 import brain

        return getattr(brain, name)(*args, **kwargs)

    call.__name__ = name
    return call


PLUGIN = RobotPlugin(
    name="so101",
    title="SO-101",
    kinds=("so101", "so101-leader"),
    stop=_hook("stop"),
    robots=_hook("robots"),
    programs=_hook("programs"),
    end_programs=_hook("end_programs"),
    live_kind="arm",
    top_speeds=lambda _name: arm_top_speeds("so101"),
    monitor=MonitorKind(
        "so101",
        "SO-101 Monitor",
        "SO-101 arm",
        ("so101",),
        line="The SO-101 arms' joints and 3D view, with STOP; drives nothing.",
    ),
    pages=(
        Page(
            "training",
            "/training",
            "Training",
            "Start the green arms' LeLab, LeRobot Control or the trained policy.",
            icon="i-leader",
            file="training.html",
            keep_open=True,
        ),
    ),
    models={
        "so101": "/plugins/so101/model.js",
        "so101-leader": "/plugins/so101/model.js",
    },
    model_choices=(
        ("so101", "mesh", "SO-101 (URDF meshes)"),
        ("so101", "stick", "SO-101 (light)"),
    ),
    requirements=Requirements(
        extra="so101",
        modules=("lerobot",),
        files=("models/so101/so101_new_calib.urdf",),
    ),
    instructions=(
        "The Training page's tools: training_lelab and training_lerobot_teleop (the green arms)."
    ),
    web=Path(__file__).parent / "web",
    start=_hook("start"),
    setup=_hook("setup"),
    arm_kinds={"so101": "SO-101 arm"},
    leader_kinds=("so101-leader",),
    make_arm=_hook("make_arm"),
    simulated_arm=_hook("simulated_arm"),
    fake_arm="fake",
)
