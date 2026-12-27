"""The Raspbot's two programs, started and stopped from the Raspbot Control page (issue #583).

raspbot1 runs one of two programs. Both use the motors and the camera, so one runs at a time:
- Yahboom's app program (`raspbot.pyc`). At login, `~/.config/autostart/start_raspbot.desktop`
  runs `raspbot_start.sh`, which starts `python3 …/raspbot.pyc &` and `python3 …/yb-discover.py &`.
  Start does the same (the same command, folder and display), and starts `yb-discover.py` only
  when it does not run. Stop does what Yahboom's `killprocess.sh` does: it ends `raspbot.pyc`.
  The autostart file stays as it is.
- lab-os's program: the user service `lab-os-raspbot` (`lab-os raspbot deploy`).

Each button is one `ssh <name> bash -s <action>` with SCRIPT on its stdin, so the command line on
the Raspbot holds no program path for `pgrep -f` to find. Every call has a time limit: when the
Raspbot does not answer, the page says so, and nothing waits forever.

`FakePrograms` is the same without a Raspbot, for tests and the fake Raspbot.
"""

import asyncio
import contextlib
import logging

from lab_os.plugins.raspbot.driver import deploy_commands, key_command

log = logging.getLogger(__name__)

SSH_OPTIONS = ["-o", "ConnectTimeout=5", "-o", "BatchMode=yes"]
STATE_TIMEOUT_S = 10.0
ACTION_TIMEOUT_S = 25.0
DEPLOY_TIMEOUT_S = 90.0
POLL_S = 5.0  # the page's "Runs now" updates this often, while a page is open
YAHBOOM, LAB = "Yahboom program", "lab-os program"

# The actions, in sh. Each prints "did <what>" or "fail <what>" lines, and then "state <runs>".
SCRIPT = r"""
d=/home/pi/project_demo/raspbot
YB="^python3 $d/raspbot.pyc"
yb() { pgrep -f "$YB" >/dev/null; }
lab() { systemctl --user is-active -q lab-os-raspbot; }
stop_yb() {
  yb || return 0
  pkill -f "$YB"
  for i in 1 2 3 4 5 6 7 8 9 10; do yb || break; sleep 0.3; done
  if yb; then echo fail stop-yahboom; else echo did stopped-yahboom; fi
}
stop_lab() {
  lab || return 0
  systemctl --user stop lab-os-raspbot
  if lab; then echo fail stop-lab; else echo did stopped-lab; fi
}
start_yb() {
  yb && return 0
  cd ~
  export DISPLAY=:0 WAYLAND_DISPLAY=wayland-1 XDG_RUNTIME_DIR=/run/user/$(id -u)
  setsid nohup python3 $d/raspbot.pyc >/dev/null 2>&1 </dev/null &
  pgrep -f "^python3 $d/yb-discover.py" >/dev/null ||
    setsid nohup python3 $d/yb-discover.py >/dev/null 2>&1 </dev/null &
  sleep 1
  if yb; then echo did started-yahboom; else echo fail start-yahboom; fi
}
start_lab() {
  lab && return 0
  systemctl --user start lab-os-raspbot
  sleep 1
  if lab; then echo did started-lab; else echo fail start-lab; fi
}
case "$1" in
  start-yahboom) stop_lab; start_yb ;;
  stop-yahboom) yb || echo none yahboom; stop_yb ;;
  start-lab) stop_yb; start_lab ;;
  stop-lab) lab || echo none lab; stop_lab ;;
  before-deploy) stop_yb ;;
esac
runs=""
yb && runs=yahboom
lab && runs="$runs lab"
echo state $runs
"""

SAID = {
    "did stopped-yahboom": f"Stopped the {YAHBOOM}.",
    "did stopped-lab": f"Stopped the {LAB}.",
    "did started-yahboom": f"Started the {YAHBOOM}.",
    "did started-lab": f"Started the {LAB}.",
    "fail stop-yahboom": f"The {YAHBOOM} did not stop.",
    "fail stop-lab": f"The {LAB} did not stop.",
    "fail start-yahboom": f"The {YAHBOOM} did not start.",
    "fail start-lab": f"The {LAB} did not start.",
    "none yahboom": f"The {YAHBOOM} was not running.",
    "none lab": f"The {LAB} was not running.",
}
ACTIONS = ("start-yahboom", "stop-yahboom", "start-lab", "stop-lab", "deploy")
BUSY = "Wait: the last program button is not done yet."


def parse(out: str) -> tuple[str, str | None]:
    """The script's output → (what it did, as sentences; the program that runs now, or None).
    "Runs now" is "yahboom", "lab", "both" or "none"."""
    said, runs = [], None
    for line in out.splitlines():
        line = line.strip()
        if line in SAID:
            said.append(SAID[line])
        elif line.startswith("state"):
            words = set(line.split()[1:])
            runs = "both" if len(words) == 2 else words.pop() if words else "none"
    return " ".join(said), runs


class RaspbotPrograms:
    """Starts and stops the programs on one Raspbot over ssh. `runs` is the program that runs now
    ("yahboom", "lab", "both", "none"), or "" when the Raspbot did not answer."""

    def __init__(self, host: str) -> None:
        self.host = host
        self.runs = ""
        self.said = ""  # why "runs" is unknown, for the page
        self.busy = False
        self.watchers = 0  # open pages: the poll runs only while one is open
        self._lock = asyncio.Lock()

    @property
    def no_answer(self) -> str:
        return f"{self.host} does not answer. Is it on, and on the Wi-Fi?"

    async def _run(self, cmd: list[str], timeout: float, stdin: str | None = None) -> str:
        """Run `cmd` here. Its output, or OSError / TimeoutError."""
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, err = await asyncio.wait_for(
                proc.communicate(stdin.encode() if stdin is not None else None), timeout
            )
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
            raise
        if proc.returncode == 255:  # ssh's own error: no route, no answer, no key
            raise OSError(err.decode(errors="replace").strip()[-200:])
        if proc.returncode != 0:
            log.info("%s: %s ended with %s: %s", self.host, cmd[0], proc.returncode, err[-200:])
        return out.decode(errors="replace")

    async def _script(self, action: str, timeout: float) -> str:
        return await self._run(
            ["ssh", *SSH_OPTIONS, self.host, "bash", "-s", action], timeout, SCRIPT
        )

    async def refresh(self) -> None:
        """Ask the Raspbot which program runs now."""
        try:
            _, runs = parse(await self._script("state", STATE_TIMEOUT_S))
        except (OSError, TimeoutError) as e:
            log.debug("%s: programs: %s", self.host, e)
            self.runs, self.said = "", self.no_answer
            return
        self.runs, self.said = runs or "", "" if runs else self.no_answer

    async def act(self, action: str) -> str:
        """One button: start or stop a program, or deploy. Returns what it did, in sentences."""
        if action not in ACTIONS:
            raise ValueError(f"unknown program action {action!r}")
        if self._lock.locked():
            return BUSY
        async with self._lock:
            self.busy = True
            try:
                said = await self._act(action)
            except (OSError, TimeoutError) as e:
                log.info("%s: programs: %s: %s", self.host, action, e)
                self.runs, self.said = "", self.no_answer
                return self.no_answer
            finally:
                self.busy = False
            if not said and action.startswith("start"):
                said = f"The {YAHBOOM if action == 'start-yahboom' else LAB} already runs."
            log.info("%s: programs: %s: %s", self.host, action, said)
            return said

    async def _act(self, action: str) -> str:
        if action != "deploy":
            said, runs = parse(await self._script(action, ACTION_TIMEOUT_S))
            self.runs, self.said = runs or "", ""
            return said
        said, _ = parse(await self._script("before-deploy", ACTION_TIMEOUT_S))
        key_cmd, key_line = key_command(self.host)
        key_cmd = ["ssh", *SSH_OPTIONS, *key_cmd[1:]]
        if "fail key" in await self._run(key_cmd, ACTION_TIMEOUT_S, key_line):
            await self.refresh()
            return f"{said} The brain's key was not copied, so nothing was deployed.".strip()
        for cmd in deploy_commands(self.host):
            if cmd[0] == "ssh":
                cmd = ["ssh", *SSH_OPTIONS, *cmd[1:]]
            elif cmd[0] == "rsync":
                cmd = [cmd[0], "-e", " ".join(["ssh", *SSH_OPTIONS]), *cmd[1:]]
            await self._run(cmd, DEPLOY_TIMEOUT_S)
        await self.refresh()
        if self.runs in ("lab", "both"):
            done = f"Copied the current {LAB} and started it."
        else:
            done = f"Copied the current {LAB}. It did not start."
        return f"{said} {done}".strip()

    def status(self) -> dict:
        return {"runs": self.runs, "busy": self.busy, "message": self.said}

    async def run(self) -> None:
        """Keep `runs` current while a page is open."""
        while True:
            if self.watchers and not self._lock.locked():
                await self.refresh()
            await asyncio.sleep(POLL_S)


class FakePrograms(RaspbotPrograms):
    """The programs without a Raspbot: the fake Raspbot runs lab-os's program."""

    def __init__(self, host: str = "fake-raspbot") -> None:
        super().__init__(host)
        self.runs = "lab"
        self.calls: list[str] = []

    async def refresh(self) -> None:
        pass

    async def _act(self, action: str) -> str:
        self.calls.append(action)
        said = []
        want = {"start-yahboom": "yahboom", "start-lab": "lab", "deploy": "lab"}.get(action)
        if want:
            other = "lab" if want == "yahboom" else "yahboom"
            if self.runs == other:
                said.append(SAID[f"did stopped-{other}"])
            if action == "deploy":
                said.append(f"Copied the current {LAB} and started it.")
            elif self.runs != want:
                said.append(SAID[f"did started-{want}"])
            self.runs = want
        else:
            gone = "yahboom" if action == "stop-yahboom" else "lab"
            said.append(SAID[f"did stopped-{gone}" if self.runs == gone else f"none {gone}"])
            if self.runs == gone:
                self.runs = "none"
        return " ".join(said)


def for_bot(bot) -> RaspbotPrograms:
    """The fake programs for the fake Raspbot, else the real ones (ssh by the device's name)."""
    return FakePrograms(bot.name) if bot.is_fake else RaspbotPrograms(bot.name)
