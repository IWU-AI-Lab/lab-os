"""The SO-101's `lab-os setup` lines (issue #477, from lab_os.brain_setup): LeRobot (the so101
extra) and LeLab (the Training page)."""

import importlib.util
from collections.abc import Callable

from lab_os.brain_setup import OK, OPTIONAL, TODO, Line

LELAB = "uv tool install --with huggingface-hub git+https://github.com/huggingface/leLab.git"


def check_lerobot(want: bool = True) -> Line:
    part = "LeRobot (the SO-101 arms and the cameras)"
    if importlib.util.find_spec("lerobot") and importlib.util.find_spec("cv2"):
        return Line(OK, part, "installed (the so101 extra)")
    if not want:
        return Line(OPTIONAL, part, "not installed (--no-so101)")
    return Line(TODO, part, "not installed", run="uv sync --extra so101")


def check_lelab(find: Callable[[], str | None] | None = None) -> Line:
    from lab_os import green

    part = "LeLab (the Training page)"
    found = (find or green._lelab)()
    if found:
        return Line(OK, part, found)
    return Line(OPTIONAL, part, "not installed (only for the green arms' training)", run=LELAB)
