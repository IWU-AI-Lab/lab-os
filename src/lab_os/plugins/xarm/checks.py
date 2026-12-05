"""The xArm's `lab-os setup` lines (issue #477, from lab_os.brain_setup): hidapi and the USB rule
that opens the arm to the user."""

from collections.abc import Callable
from ctypes.util import find_library
from pathlib import Path

from lab_os.brain_setup import OK, TODO, Line

XARM_RULE = Path("/etc/udev/rules.d/99-xarm.rules")
XARM_RULE_TEXT = (
    'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="5750", MODE="0666"'
)


def check_hidapi(lib: Callable[[str], str | None] = find_library) -> Line:
    part = "hidapi (the xArm arms)"
    if lib("hidapi-hidraw"):
        return Line(OK, part, "installed")
    return Line(TODO, part, "not installed", apt="libhidapi-hidraw0")


def check_xarm_rule(rule: Path = XARM_RULE) -> Line:
    part = "xArm USB rule"
    if rule.is_file():
        return Line(OK, part, str(rule))
    return Line(
        TODO,
        part,
        "missing (the xArm opens only as root)",
        sudo=f"echo '{XARM_RULE_TEXT}' | sudo tee {rule} && sudo udevadm control --reload-rules "
        "&& sudo udevadm trigger --subsystem-match=hidraw",
    )
