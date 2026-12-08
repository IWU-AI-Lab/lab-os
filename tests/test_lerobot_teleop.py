"""LeRobot's own teleop for the green set (quick job 91): the command line, the read-only training
calibration (a temporary copy), the checks (one program per port), the calibration question that is
never answered, and Stop like Ctrl+C. Fake folders and fake programs; no LeRobot, no real port."""

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from lab_os import ctrl_c
from lab_os import lerobot_teleop as lt
from lab_os.devices import Device, Registry
from lab_os.plugins.so101 import training as training_api

FOLLOWER = "usb-1a86_USB_Single_Serial_5B41533501-if00"
LEADER = "usb-1a86_USB_Single_Serial_5B41531599-if00"


def world(tmp_path, plugged=True, files=True):
    """A registry with the green pair (ports in a fake by-id folder), the training files in a fake
    LeRobot cache, an empty /proc and an empty /dev/v4l/by-path."""
    by_id, root, proc, by_path = (tmp_path / d for d in ("by-id", "calibration", "proc", "v4l"))
    for d in (by_id, root / "robots/so_follower", root / "teleoperators/so_leader", proc, by_path):
        d.mkdir(parents=True)
    if plugged:
        for name in (FOLLOWER, LEADER):
            (by_id / name).touch()
    if files:
        (root / "robots/so_follower/sheep.json").write_text(json.dumps({"shoulder_pan": {"id": 1}}))
        (root / "teleoperators/so_leader/shepherd.json").write_text(json.dumps({"x": 2}))
    reg = Registry(
        devices={
            "so101-green": Device(
                name="so101-green",
                kind="so101",
                ports=(str(by_id / FOLLOWER),),
                borrowed=True,
                training_calibration="robots/so_follower/sheep.json",
            ),
            "so101-green-leader": Device(
                name="so101-green-leader",
                kind="so101-leader",
                ports=(str(by_id / LEADER),),
                borrowed=True,
                training_calibration="teleoperators/so_leader/shepherd.json",
            ),
        }
    )
    return {
        "registry": reg,
        "root": root,
        "proc": proc,
        "by_path": str(by_path) + "/",
        "is_installed": lambda: True,
    }


@pytest.fixture(autouse=True)
def lelab_not_running(monkeypatch):
    monkeypatch.setattr(lt, "_answers", lambda port: False)


def test_all_fine(tmp_path):
    c, plan = lt.check(**world(tmp_path))
    assert c.ok, c.lines
    assert plan.follower_calibration.name == "sheep.json"
    assert plan.leader_calibration.name == "shepherd.json"
    assert plan.cameras == {}  # the cameras aren't plugged in: it runs without them


def test_refusals(tmp_path, monkeypatch):
    assert not lt.check(**world(tmp_path / "a", plugged=False))[0].ok
    assert not lt.check(**world(tmp_path / "b", files=False))[0].ok
    w = world(tmp_path / "c")
    assert not lt.check(**w | {"is_installed": lambda: False})[0].ok
    c, _ = lt.check(**w, brain_uses=("so101-green",), brain_drives="Arm Control on desk")
    assert not c.ok  # someone drives the brain's green arm: the brain doesn't let go
    assert any("Arm Control on desk has so101-green now" in t for ok, t in c.lines if not ok)
    monkeypatch.setattr(lt, "_answers", lambda port: port == lt.LELAB_PORT)
    c, _ = lt.check(**w)
    assert not c.ok and any("LeLab is running" in t for ok, t in c.lines if not ok)


def test_the_brain_lets_go_of_a_green_device_nobody_drives(tmp_path):
    """Issue #541: the brain's own open green arm and camera don't refuse the start: the brain
    lets go of them at the start, and opens them again after Stop."""
    c, _ = lt.check(**world(tmp_path), brain_uses=("so101-green", "so101-green-cam-stand"))
    assert c.ok, c.lines
    assert any("lets go at the start" in t and "them again" in t for ok, t in c.lines if ok)


def test_a_port_open_in_another_program_refuses(tmp_path):
    w = world(tmp_path)
    pid = w["proc"] / "4242"
    (pid / "fd").mkdir(parents=True)
    (pid / "comm").write_text("lelab\n")
    (pid / "fd" / "3").symlink_to(w["registry"].devices["so101-green"].ports[0])
    c, _ = lt.check(**w)
    assert not c.ok
    assert any("lelab (pid 4242)" in t for ok, t in c.lines if not ok)


def test_the_brains_own_teleop_is_not_another_program(tmp_path):
    """While the brain's LeRobot teleop runs, it holds the green ports: not "another program"."""
    w = world(tmp_path)
    pid = w["proc"] / "697362"
    (pid / "fd").mkdir(parents=True)
    (pid / "comm").write_text("lerobot-teleope\n")
    (pid / "stat").write_text("697362 (lerobot-teleope) S 697360 697360 697360 0 -1\n")
    (pid / "fd" / "3").symlink_to(w["registry"].devices["so101-green"].ports[0])
    assert lt.check(**w, own_group=697360)[0].ok
    c, _ = lt.check(**w, own_group=1)  # another group: refused
    assert any("lerobot-teleope (pid 697362)" in t for ok, t in c.lines if not ok)


def test_the_command_line(tmp_path):
    """LeRobot's teleop through lab-os's so101 extra, with the training files' ids, read from a
    temporary copy: LeRobot never touches its cache. Its data view on, sent to our Rerun."""
    _, plan = lt.check(**world(tmp_path))
    plan.cameras = {"stand": "/dev/v4l/by-path/pci-0000:00:14.0-usb-0:8:1.0-video-index0"}
    copy = lt.copy_calibration(plan)
    try:
        argv = lt.command(plan, copy)
        # not through `uv run`: it gives LeRobot each Ctrl+C a second time (issue #651)
        assert argv[0] == str(Path(sys.executable).parent / "lerobot-teleoperate")
        assert lt.Runner().env()["PATH"].startswith(str(Path(sys.executable).parent))  # Rerun
        assert "--robot.type=so101_follower" in argv and "--teleop.type=so101_leader" in argv
        assert "--robot.id=sheep" in argv and "--teleop.id=shepherd" in argv
        assert f"--robot.port={plan.follower_port}" in argv  # by-id names only
        assert f"--teleop.port={plan.leader_port}" in argv
        assert f"--robot.calibration_dir={copy / 'robot'}" in argv
        assert f"--teleop.calibration_dir={copy / 'teleop'}" in argv
        assert "--display_data=true" in argv
        # LeRobot opens its own Rerun window, as in the builder's working command
        assert not any(a.startswith(("--display_ip", "--display_port")) for a in argv)
        cams = json.loads(
            next(a for a in argv if a.startswith("--robot.cameras=")).split("=", 1)[1]
        )
        assert cams["stand"]["fourcc"] == "MJPG"
        assert cams["stand"]["type"] == "opencv" and cams["stand"]["index_or_path"].endswith(
            "index0"
        )
        assert not any("miniforge" in a or "conda" in a for a in argv)
        # the copy has the training numbers, under their ids; the cache stays as it was
        assert (copy / "robot/sheep.json").read_bytes() == plan.follower_calibration.read_bytes()
        assert (copy / "teleop/shepherd.json").read_bytes() == plan.leader_calibration.read_bytes()
        assert not str(copy).startswith(str(tmp_path / "calibration"))
    finally:
        import shutil

        shutil.rmtree(copy)


# "run": the KeyboardInterrupt handler is in place before "connecting" (issue #589: a SIGINT right
# after "connecting", before the `try`, ended the fake with no "torque off", and the test failed)
FAKE_LEROBOT = """
import sys, time
if sys.argv[1] == "calibrate":
    print("connecting", flush=True)
    print("Mismatch between calibration values in the motor and the calibration file", flush=True)
    print("Press ENTER to use provided calibration file associated with the id sheep, or type 'c'",
          flush=True)
    try:
        answer = input()
        print("ANSWERED " + answer, flush=True)  # must never happen
    except EOFError:
        print("no answer", flush=True)
    time.sleep(30)
else:
    try:
        print("connecting", flush=True)
        while True:
            time.sleep(0.05)
    except KeyboardInterrupt:
        if sys.argv[1] == "error":
            raise ConnectionError("Failed to write 'Torque_Enable'")
        if sys.argv[1] == "hangs":
            time.sleep(30)
        print("disconnected: torque off", flush=True)
"""


def fake_runner(tmp_path, mode):
    script = tmp_path / "fake_lerobot.py"
    script.write_text(FAKE_LEROBOT)
    seen = {}

    def popen(argv, **kw):
        seen.update(kw)
        return ctrl_c.popen([sys.executable, str(script), mode], **kw)

    return lt.Runner(popen=popen), seen


def started(tmp_path, runner):
    _, plan = lt.check(**world(tmp_path))
    runner.start(plan)


def wait_for(cond, s=10.0):
    end = time.monotonic() + s
    while time.monotonic() < end and not cond():
        time.sleep(0.05)
    return cond()


def test_the_calibration_question_is_never_answered(tmp_path):
    runner, seen = fake_runner(tmp_path, "calibrate")
    started(tmp_path, runner)
    assert seen["stdin"] == subprocess.DEVNULL  # nothing can answer it
    assert seen["start_new_session"] is True
    assert wait_for(lambda: not runner.running())  # stopped at once, not after its 30 s
    assert runner.said == lt.CALIBRATION_REFUSED
    assert not any("ANSWERED" in line for line in runner.lines)
    assert runner.tmp is None  # the temporary copy is gone


def test_stop_is_like_ctrl_c(tmp_path):
    runner, _ = fake_runner(tmp_path, "run")
    started(tmp_path, runner)
    assert wait_for(lambda: "connecting" in runner.lines)
    said = runner.stop()
    assert said == "LeRobot Control stopped. The green follower is limp." and not runner.running()
    assert wait_for(lambda: "disconnected: torque off" in runner.lines)  # it got SIGINT
    assert runner.stop() == "LeRobot Control isn't running."


@pytest.mark.parametrize("mode", ["hangs", "error"])
def test_limp_only_after_a_normal_end(tmp_path, mode):
    """Issue #651: ended by force, or with an error while it let go: the motors can still be on."""
    runner, _ = fake_runner(tmp_path, mode)
    started(tmp_path, runner)
    assert wait_for(lambda: "connecting" in runner.lines)
    said = runner.stop(wait_s=0.5 if mode == "hangs" else 5.0, by="STOP on pi7")
    assert said == f"STOP on pi7 ended LeRobot Control. {lt.MAY_HOLD}"
    assert runner.said == said and "limp" not in said and not runner.running()


# a brain that a script started with `&`: it ignores SIGINT (issue #651)
IGNORES = ["sh", "-c", "trap '' INT; exec \"$@\"", "sh"]
BRAIN = """
import importlib, signal, sys, tempfile, time
from pathlib import Path
from lab_os import lerobot_teleop as lt
module, script, when = sys.argv[1:]
assert signal.getsignal(signal.SIGINT) == signal.SIG_IGN
lt.copy_calibration = lambda plan: Path(tempfile.mkdtemp())
runner = importlib.import_module(module).Runner()
runner.argv = lambda plan, tmp: [sys.executable, script, "run"]
runner.start(lt.Plan())
end = time.monotonic() + 10
while when == "running" and "connecting" not in runner.lines and time.monotonic() < end:
    time.sleep(0.02)
runner.stop(wait_s=20)  # no SIGTERM in this test: only Ctrl+C can end it
print(runner.proc.returncode, runner.said)
"""


@pytest.mark.parametrize("module", ["lab_os.lerobot_teleop", "lab_os.trained_policy"])
@pytest.mark.parametrize("when", ["running", "at the start"])
def test_ctrl_c_reaches_it_from_a_brain_that_ignores_it(tmp_path, module, when):
    script = tmp_path / "fake_lerobot.py"
    script.write_text(FAKE_LEROBOT)
    argv = [*IGNORES, sys.executable, "-c", BRAIN, module, str(script), when]
    out = subprocess.run(argv, capture_output=True, text=True, timeout=40)
    code, _, said = out.stdout.strip().partition(" ")
    if when == "running":
        assert code == "0" and said.endswith(" stopped. The green follower is limp."), out
    else:  # before LeRobot's own code runs: the Ctrl+C is not lost
        assert code == "-2" and said.endswith(lt.MAY_HOLD), out


def test_a_program_that_is_not_there_is_not_started():
    with pytest.raises(FileNotFoundError, match="no-such-lerobot"):
        ctrl_c.popen(["no-such-lerobot"])


def test_the_brain_hears_when_the_program_ends(tmp_path):
    """Issue #541: `on_end` runs once LeRobot's program has ended (by Stop or by itself), so the
    brain opens the green arm again only after the port is free."""
    for mode, stop in (("run", True), ("calibrate", False)):
        (tmp_path / mode).mkdir()
        runner, _ = fake_runner(tmp_path / mode, mode)
        ended = []
        runner.on_end = lambda r=runner, e=ended: e.append(r.proc.poll())
        started(tmp_path / mode, runner)
        assert wait_for(lambda r=runner: "connecting" in r.lines)
        if stop:
            assert not ended  # still running
            runner.stop()
        assert wait_for(lambda e=ended: e, s=5.0)
        assert len(ended) == 1 and ended[0] is not None  # the program had ended


def test_a_window_that_keeps_the_pipe_open_does_not_hide_the_end(tmp_path):
    """LeRobot's Rerun window keeps LeRobot's output pipe open after LeRobot exits: the page must
    still see that LeRobot stopped, and the temporary copy must still go."""
    script = tmp_path / "exits_but_child_stays.py"
    script.write_text(
        "import subprocess, sys\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])\n"
        "print('Error: gone', flush=True)\n"
        "sys.exit(1)\n"
    )
    runner = lt.Runner(
        popen=lambda argv, **kw: subprocess.Popen([sys.executable, str(script)], **kw)
    )
    _, plan = lt.check(**world(tmp_path))
    runner.start(plan)
    assert wait_for(lambda: runner.said, s=5.0)
    assert runner.said == f"LeRobot Control stopped. {lt.MAY_HOLD} Error: gone"
    assert wait_for(lambda: runner.tmp is None, s=2.0)
    runner._signal(runner.proc, 15)  # the "window" too


@pytest.mark.documents
def test_a_hack_line_for_rerun_usage_data():
    assert lt.child_env()["CI"] == "1"
    focus = (Path(__file__).resolve().parents[1] / "docs/plan/current-focus.md").read_text()
    assert "lerobot_teleop.py" in focus.split("## Hacks to clean up", 1)[1]


async def test_the_page_and_its_api(aiohttp_client, monkeypatch):
    from test_hub_server import make_app

    from lab_os.green import Check

    calls = []
    monkeypatch.setattr(lt, "check", lambda **kw: (Check([(False, "unplugged")]), lt.Plan()))
    monkeypatch.setattr(lt.RUNNER, "start", lambda plan: calls.append(plan) or "started")
    client = await aiohttp_client(make_app())
    page = await (await client.get("/training")).text()
    assert 'id="lr-start"' in page and "<iframe" not in page and "follower goes limp" in page
    got = await (await client.get("/api/lerobot-teleop")).json()
    assert got["ok"] is False and got["running"] is False and got["here"] is True
    res = await (await client.post("/api/lerobot-teleop/start")).json()
    assert not calls and res["said"].startswith("Not started")
    monkeypatch.setattr(lt, "check", lambda **kw: (Check([(True, "fine")]), lt.Plan()))
    await client.post("/api/lerobot-teleop/start")
    assert len(calls) == 1
    monkeypatch.setattr(training_api, "is_local", lambda request: False)  # another screen
    assert (await client.post("/api/lerobot-teleop/start")).status == 403
    assert (await client.post("/api/lerobot-teleop/stop")).status == 403
    assert len(calls) == 1
