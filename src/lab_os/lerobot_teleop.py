"""LeRobot's own teleop for the green set, with its Rerun view (quick job 91).

The Training page's second choice, beside LeLab: `lerobot-teleoperate` (the leader drives the
follower) with `--display_data=true`, which streams the cameras and the joints to Rerun. Run through
lab-os's own environment (its `so101` extra), never the `lerobot` conda env. Not through `uv run`:
it gives LeRobot each Ctrl+C a second time, while LeRobot lets go of the motors (issue #651).

The green rules (AGENTS.md → "Hard rules") and how this keeps them:
- **Calibration read only:** the ids of the training files (`sheep`, `shepherd`), but LeRobot reads
  them from a fresh temporary copy (`--robot.calibration_dir`), so nothing it does can write into
  LeRobot's cache. If it wants to calibrate (the motors hold another calibration than the file),
  it is stopped at once and the page says why. Its question is never answered: its input is
  closed, so even a question that gets through ends LeRobot.
- **One program per port:** the same checks as LeLab's (`lab_os.green`), and more: no program has a
  green port or a green camera open, and LeLab doesn't run. The brain itself lets go of the green
  arm and the green cameras it has open at the start, and opens them again only after LeRobot's
  program has ended (issue #541); not while someone drives that arm (Arm Control, AI Control).
- **No motor setup:** LeRobot's teleop connects and drives; it never sets IDs or baud rates.

Stop is like Ctrl+C: LeRobot lets go of the arms, so the follower goes limp. STOP on any page ends
it the same way (issue #627: `lab_os.plugins.so101.training.page_stop`), and the pages warn before.
The pages say "limp" only when LeRobot ended in its normal way, else that the arm may still hold or
move (issue #651).
lab-os's soft limits do not apply: it is LeRobot's tool, as LeLab is.
LeRobot opens Rerun in its own window on this computer (`rr.spawn`), as in the builder's working
command. Not in the page (Rerun's web viewer in a frame crashed the browser tab), and not a window
the brain starts (it froze), 2026-11-24. The window stays open after Stop.
"""

import contextlib
import importlib.util
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from lab_os import REPO_ROOT, ctrl_c
from lab_os.devices import Registry, camera_paths, load_registry, users_of
from lab_os.green import GREEN, LELAB_PORT, Check, _answers, _serial

log = logging.getLogger(__name__)

FOLLOWER_ID, LEADER_ID = "sheep", "shepherd"  # the training files' ids (AGENTS.md)
CAMERAS = ("so101-green-cam-stand", "so101-green-cam-wrist")
# LeRobot's lines when it would calibrate (lerobot 0.6.1, so_follower.py / so_leader.py)
CALIBRATION_SIGNS = (
    "Mismatch between calibration values",
    "Press ENTER to use provided calibration",
    "Running calibration",
    "middle of its range of motion",
)
CALIBRATION_REFUSED = (
    "Stopped: LeRobot wanted to calibrate a green arm (the motors hold another calibration than "
    "the training file). Nothing was answered and nothing was written. Ask the builder."
)
# what the pages say about the arm after the end (issue #651)
LIMP = "The green follower is limp."
MAY_HOLD = "The green arm may still hold or move: hold it, and switch off its power."
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# a line for the brain's log: Rerun's " WARN " and " ERROR ", Python's "WARNING" (LeRobot's
# logging) and warnings ("UserWarning: …"), and a panic (issue #452: only Rerun's form was logged)
WARNS = re.compile(r"\bWARN(?:ING)?\b|\w+Warning:|\bERROR\b|panicked")
NUMBERS = re.compile(r"\d+(?:\.\d+)?")  # a repeated warning differs only in its time and numbers


# the programs of the environment that the brain itself runs in (the `so101` extra is in it)
BIN = Path(sys.executable).parent


def child_env() -> dict[str, str]:
    """The environment for LeRobot and Rerun. HACK: `CI=1` turns off Rerun's anonymous usage
    data (its viewer and SDK skip it "on CI"; Rerun 0.33 has no other switch but a setting in the
    user's own config). Only for these two programs (docs/plan/current-focus.md → Hacks)."""
    return os.environ | {"CI": "1"}


def calibration_root() -> Path:
    """LeRobot's own calibration cache, where the training files are (read only)."""
    hf_home = os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface"
    return Path(hf_home) / "lerobot" / "calibration"


@dataclass
class Plan:
    """What to run, after the check: the two ports, the two training files, the cameras."""

    follower_port: str = ""
    leader_port: str = ""
    follower_calibration: Path = Path()
    leader_calibration: Path = Path()
    cameras: dict[str, str] = field(default_factory=dict)  # name in Rerun → /dev/v4l/by-path/…


def installed() -> bool:
    return all(importlib.util.find_spec(m) is not None for m in ("lerobot", "rerun"))


def check(
    registry: Registry | None = None,
    root: Path | None = None,
    proc: Path = Path("/proc"),
    by_path: str = "/dev/v4l/by-path/",
    brain_uses: tuple[str, ...] = (),
    is_installed=installed,
    own_group: int | None = None,
    leader: bool = True,
    busy: str = "",
    brain_drives: str = "",
) -> tuple[Check, Plan]:
    """Is it safe to start LeRobot's teleop on the green set now? Opens nothing. `brain_uses`: the
    devices the brain itself has open (its arms, its open cameras): the brain's own process isn't
    seen by `users_of`. `own_group`: the process group of the teleop the brain started (not
    "another program"). `leader=False`: the follower only (the trained policy, quick job 172).
    `busy`: the other LeRobot program the brain runs on the green set (one at a time).
    `brain_drives`: who drives the brain's green arm now ("Arm Control on desk"), else "". The
    brain lets go of a green device it has open at the start (issue #541), but not while someone
    drives it."""
    c, plan = Check(), Plan()
    registry = registry or load_registry()
    root = root or calibration_root()
    c.add(
        is_installed(),
        "LeRobot and Rerun installed (lab-os's so101 extra)"
        if is_installed()
        else "LeRobot isn't installed here: run uv sync --extra so101",
    )
    names = GREEN if leader else GREEN[:1]
    devices = [registry.devices.get(n) for n in names]
    if not all(d and len(d.ports) == 1 for d in devices):
        c.add(False, f"{' and '.join(names)} aren't in devices.yaml with a port each")
        return c, plan
    follower = devices[0]
    plan.follower_port = follower.ports[0]
    if leader:
        plan.leader_port = devices[1].ports[0]
    ports = [(d, p) for d, p in zip(devices, (plan.follower_port, plan.leader_port), strict=False)]
    if busy:
        c.add(False, f"{busy} is running on the green arm: stop it first (one at a time)")
    for device, port in ports:
        there = Path(port).exists()
        c.add(there, f"{device.name} (…{_serial(port)[-4:]}): plugged in" if there else
              f"{device.name} (…{_serial(port)[-4:]}): not plugged in")  # fmt: skip
    for device, ident in zip(devices, (FOLLOWER_ID, LEADER_ID), strict=False):
        path = root / device.training_calibration
        if not device.training_calibration or path.stem != ident:
            c.add(False, f"{device.name}: devices.yaml doesn't name the training file {ident}.json")
        elif not path.is_file():
            c.add(False, f"{device.name}: {path.name} is missing. Copy the training file to {path}")
        else:
            c.add(True, f"{device.name}: training calibration {path.name} (read only)")
            if device is follower:
                plan.follower_calibration = path
            else:
                plan.leader_calibration = path
    for name in CAMERAS:
        try:
            plan.cameras[name.rsplit("-", 1)[-1]] = camera_paths(name, registry, by_path)[0]
        except (KeyError, LookupError) as e:
            c.add(True, f"{name}: not used ({str(e).strip(chr(39))})")
    if _answers(LELAB_PORT):
        c.add(False, "LeLab is running: stop it first (it can open the green arms at any time)")
    mine = [n for n in (*names, *CAMERAS) if n in brain_uses]
    if mine and brain_drives:
        c.add(False, f"{brain_drives} has {names[0]} now: stop it there first")
    elif mine:
        them = "them" if len(mine) > 1 else "it"
        c.add(True, f"lab-os has {', '.join(mine)} open: it lets go at the start, and opens "
              f"{them} again after Stop")  # fmt: skip
    for label, path in [(d.name, p) for d, p in ports] + [
        (f"camera {n}", p) for n, p in plan.cameras.items()
    ]:
        if not Path(path).exists():
            continue
        users = users_of(path, proc)
        if users and own_group is not None:
            users = [u for u in users if _group(u, proc) != own_group]
        if users is None:
            c.add(False, f"can't tell on this computer whether another program has {label} open")
        elif users:
            who = ", ".join(users)
            c.add(False, f"{label} is open in {who}: stop it first (one program per port)")
    return c, plan


def _group(user: str, proc: Path) -> int | None:
    """The process group of "name (pid 123)", from /proc/123/stat (None if it's gone)."""
    m = re.search(r"\(pid (\d+)\)", user)
    try:
        stat = (proc / m.group(1) / "stat").read_text() if m else ""
    except OSError:
        return None
    fields = stat.rsplit(")", 1)[-1].split()
    return int(fields[2]) if len(fields) > 2 else None


def command(plan: Plan, calibration_dir: Path) -> list[str]:
    """LeRobot's teleop command for the green set. `calibration_dir`: the temporary copy (robot/
    and teleop/ inside). LeRobot opens its own Rerun window, as in the builder's working command
    (a Rerun window that the brain started froze, 2026-11-24)."""
    cameras = {
        name: {
            "type": "opencv",
            "index_or_path": path,
            "width": 640,
            "height": 480,
            "fps": 30,
            "fourcc": "MJPG",  # as in the builder's working command: two cameras on one USB hub
        }  # fmt: skip
        for name, path in plan.cameras.items()
    }
    argv = [
        str(BIN / "lerobot-teleoperate"),
        "--robot.type=so101_follower",
        f"--robot.port={plan.follower_port}",
        f"--robot.id={FOLLOWER_ID}",
        f"--robot.calibration_dir={calibration_dir / 'robot'}",
        f"--robot.cameras={json.dumps(cameras)}",
        "--teleop.type=so101_leader",
        f"--teleop.port={plan.leader_port}",
        f"--teleop.id={LEADER_ID}",
        f"--teleop.calibration_dir={calibration_dir / 'teleop'}",
        "--display_data=true",
    ]  # fmt: skip
    return argv


def copy_calibration(plan: Plan) -> Path:
    """A fresh temporary copy of the training files in the plan (the follower's, and the leader's
    when it has one), under their ids. Only reads the cache."""
    tmp = Path(tempfile.mkdtemp(prefix="lab-os-lerobot-"))
    for sub, src, ident in (
        ("robot", plan.follower_calibration, FOLLOWER_ID),
        ("teleop", plan.leader_calibration, LEADER_ID),
    ):
        if src == Path():
            continue
        (tmp / sub).mkdir()
        (tmp / sub / f"{ident}.json").write_bytes(src.read_bytes())
    return tmp


class Runner:
    """The one LeRobot teleop the brain started. `popen` for the tests. A subclass runs another
    LeRobot command on the green set (`lab_os.trained_policy`): `title`, `argv`, `_on_line`."""

    title = "LeRobot Control"
    starting = "Starting LeRobot Control: the follower follows the leader."

    def __init__(self, popen=ctrl_c.popen):
        self.popen = popen
        self.proc = None
        self.tmp: Path | None = None
        self.lines: deque[str] = deque(maxlen=30)
        # each warning once in the brain's log: its first line, its count
        self.warned: dict[str, list] = {}
        self.said = ""
        self.lock = threading.Lock()
        self.stopping = threading.Lock()  # held while `stop` ends the program
        self.asked = False  # `stop` ends this program, so `stop` says how it ended, not `_wait`
        self.stops = 0  # STOPs on the pages so far: one during a Start ends that Start (#627)
        # called once LeRobot's program has ended (by Stop or by itself), from its waiting thread:
        # the brain opens the green arm and its cameras again (issue #541)
        self.on_end = None

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def group(self) -> int | None:
        """The process group of the running teleop (LeRobot and what it started), else None."""
        return self.proc.pid if self.running() else None

    def state(self) -> dict:
        return {
            "running": self.running(),
            "said": self.said,
            "log": list(self.lines)[-12:],
        }

    def start(self, plan: Plan) -> str:
        with self.lock:
            if self.running():
                return f"{self.title} is already running."
            self.lines.clear()
            self.warned = {}
            self.said = ""
            self.asked = False
            self._reset()
            self.tmp = copy_calibration(plan)
            argv = self.argv(plan, self.tmp)
            log.info("%s: %s", self.title, " ".join(argv))
            self.proc = self.popen(
                argv,
                cwd=REPO_ROOT,
                env=self.env(),
                stdin=subprocess.DEVNULL,  # its calibration question can never be answered
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                start_new_session=True,  # its own group: Stop reaches all of it, not the brain
            )
            reader = threading.Thread(target=self._read, args=(self.proc,), daemon=True)
            reader.start()
            threading.Thread(target=self._wait, args=(self.proc, reader), daemon=True).start()
            return self.starting

    def argv(self, plan: Plan, calibration_dir: Path) -> list[str]:
        return command(plan, calibration_dir)

    def env(self) -> dict[str, str]:
        """LeRobot finds Rerun's program on the PATH, also when the brain did not start with uv."""
        env = child_env()
        return env | {"PATH": os.pathsep.join((str(BIN), env.get("PATH", os.defpath)))}

    def _reset(self) -> None:
        """A subclass's own state, cleared at each Start."""

    def _on_line(self, line: str) -> None:
        """A subclass reads each of LeRobot's lines here."""

    def _read(self, proc) -> None:
        """LeRobot's lines (and its Rerun window's: the window keeps this pipe open after
        LeRobot exits, so the end of LeRobot is in `_wait`)."""
        for raw in proc.stdout:
            line = ANSI.sub("", raw).rstrip()
            if not line:
                continue
            self.lines.append(line)
            if WARNS.search(line):
                self._warn(line)
            self._on_line(line)
            if any(sign in line for sign in CALIBRATION_SIGNS):
                self.said = CALIBRATION_REFUSED
                log.warning("%s: %s (%s)", self.title, CALIBRATION_REFUSED, line)
                self._signal(proc, signal.SIGTERM)  # not torqued yet: it was still connecting

    def _warn(self, line: str) -> None:
        """A warning or an error in the brain's log: the first time only; the count at the end."""
        seen = self.warned.setdefault(NUMBERS.sub("#", line), [line, 0])
        seen[1] += 1
        if seen[1] == 1:
            log.info("%s: %s", self.title, line)

    def _wait(self, proc, reader: threading.Thread) -> None:
        code = proc.wait()
        reader.join(timeout=1.0)  # its last lines
        for first, count in self.warned.values():
            if count > 1:
                log.info("%s: %d times in all: %s", self.title, count, first)
        if not self.said and not self.asked:
            self.said = self._ended(code)
        self._clean_up()
        if self.on_end is not None:
            try:
                self.on_end()
            except Exception:  # the brain's own cleanup: say it, never end the thread loudly
                log.exception("%s: after the end", self.title)

    def _ended(self, code: int) -> str:
        """What the page says when LeRobot ended by itself."""
        if not code:
            return f"{self.title} stopped."
        last = next((x for x in reversed(self.lines) if "Error" in x), "")
        return " ".join(x for x in (f"{self.title} stopped.", MAY_HOLD, last) if x)

    @staticmethod
    def _signal(proc, sig) -> None:
        with contextlib.suppress(ProcessLookupError, PermissionError):  # already gone
            os.killpg(proc.pid, sig)

    def _clean_up(self) -> None:
        if self.tmp is not None:
            shutil.rmtree(self.tmp, ignore_errors=True)
            self.tmp = None

    def stop(self, wait_s: float = 5.0, by: str = "") -> str:
        """Like Ctrl+C: LeRobot lets go of the arms (the follower goes limp), then exits. The
        Rerun window stays open, as after Ctrl+C in a terminal. `by`: "STOP on desk", when a page's
        STOP ends it (else the Training page's Stop). One stop at a time: a second Ctrl+C while
        LeRobot lets go of the motors could leave them on."""
        with self.stopping:
            return self._stop(wait_s, by)

    def ended_by(self, by: str) -> str:
        """How the Training page's and the activity list's text after STOP begins (then the arm)."""
        return f"{by} ended {self.title.replace('The ', 'the ', 1)}."

    def _stop(self, wait_s: float, by: str) -> str:
        proc = self.proc
        if proc is None or proc.poll() is not None:
            self._clean_up()
            return f"{self.title} isn't running."
        self.asked = True
        limp = False
        self._signal(proc, signal.SIGINT)
        try:
            # LeRobot ends with 0 only after it let go of the motors. An error on the way, or a
            # Ctrl+C before its control loop, can leave them on.
            limp = proc.wait(timeout=wait_s) == 0
        except subprocess.TimeoutExpired:
            log.warning("%s: no end %g s after Ctrl+C: ended by force", self.title, wait_s)
            self._signal(proc, signal.SIGTERM)
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self._signal(proc, signal.SIGKILL)
        self._clean_up()
        ended = self.ended_by(by) if by else f"{self.title} stopped."
        self.said = f"{ended} {LIMP if limp else MAY_HOLD}"
        return self.said


RUNNER = Runner()
