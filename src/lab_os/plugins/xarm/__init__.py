"""The xArm 1S (Hiwonder/LewanSoul), over USB HID: driven through the shared teleop loop.

Its parts: the driver (driver.py), its motion test (motion_test.py), its setup checks (checks.py:
hidapi and the USB rule), its 3D model (web/model.js, from models/xarm/), its software arm
`fake-xarm1` and the hooks below.
"""

from pathlib import Path

from lab_os.plugins.base import MonitorKind, Requirements, RobotPlugin, arm_top_speeds, stop_arms


async def _stop(app, _robot: str) -> None:
    """Its arms stop through the shared teleop loop (STOP, the freeze)."""
    stop_arms(app, ("xarm1s",), "STOP")


def _fake(name: str = "fake-xarm1"):
    """A software xArm: the same model, limits and IK as the real one."""
    from lab_os.plugins.xarm.driver import XArm
    from lab_os.robots.simulated import SimulatedArm

    x = XArm()
    home = dict.fromkeys(x.joint_names, 0.0) | {"elbow_flex": 70.0, "wrist_flex": 30.0}
    return SimulatedArm(name=name, model=x.model, limits=x.limits, joints=home | {"gripper": 30.0})


def _make_arm(name: str, _device):
    from lab_os.plugins.xarm.driver import XArm

    return XArm(name=name, device_name=name, allow_motion=True)


def _plugged_in(device) -> bool:
    """Its USB is there: a HID device, not a serial port. Opens nothing."""
    from lab_os import devices

    if not device.usb:
        return False
    try:
        return bool(devices.find_usb_device(device.name, None, devices.hid_enumerate))
    except (
        LookupError,
        devices.PortNotAllowed,
        ImportError,
        OSError,
    ):  # ImportError: no hidapi here
        return False


def _setup(registry, extras: bool = True) -> list:
    from lab_os.plugins.xarm.checks import check_hidapi, check_xarm_rule

    return [check_hidapi(), check_xarm_rule()]


PLUGIN = RobotPlugin(
    name="xarm",
    title="xArm",
    kinds=("xarm1s",),
    stop=_stop,
    live_kind="arm",
    top_speeds=lambda _name: arm_top_speeds("xarm1s"),
    monitor=MonitorKind(
        "xarm",
        "xArm Monitor",
        "xArm",
        ("xarm1s",),
        line="The xArm's joints and 3D view, with STOP; drives nothing.",
    ),
    models={"xarm1s": "/plugins/xarm/model.js"},
    model_choices=(
        ("xarm1s", "mesh", "xArm 1S (URDF meshes)"),
        ("xarm1s", "stick", "xArm 1S (light)"),
    ),
    requirements=Requirements(files=("models/xarm/xarm.urdf",)),
    web=Path(__file__).parent / "web",
    setup=_setup,
    arm_kinds={"xarm1s": "xArm"},
    make_arm=_make_arm,
    arm_plugged_in=_plugged_in,
    simulated_arm=_fake,
    fake_arms={"fake-xarm1": _fake},
    fake_arm="fake-xarm1",
)
