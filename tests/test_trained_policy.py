"""The trained policy on the green follower (quick job 172): the checks (the follower only, the
checkpoint, its cameras, one LeRobot program at a time), the command line (no dataset, no Hub, the
calibration through a temporary copy), "Loading the model…" until the first action, and the page.
Fake folders and fake programs; no LeRobot, no real port, no arm moves."""

import json
import shutil
import sys

import pytest
from test_lerobot_teleop import wait_for, world

from lab_os import ctrl_c
from lab_os import lerobot_teleop as lt
from lab_os import trained_policy as tp
from lab_os.plugins.so101 import training as training_api


@pytest.fixture(autouse=True)
def lelab_not_running(monkeypatch, tmp_path):
    monkeypatch.setattr(lt, "_answers", lambda port: False)
    env = tmp_path / "miniforge3/envs/lerobot"  # a fake training env
    (env / "bin").mkdir(parents=True)
    (env / "bin/lerobot-rollout").touch()
    (env / "lib/python3.12/site-packages/lerobot-0.6.2.dist-info").mkdir(parents=True)
    monkeypatch.setattr(tp, "TRAINING_ENV", env)
    monkeypatch.setattr(tp, "TRAINING_ROLLOUT", env / "bin/lerobot-rollout")


def checkpoint(tmp_path, cameras=("stand", "wrist"), rename_map=None):
    path = tmp_path / "outputs/train/smolvla_cube/checkpoints/last/pretrained_model"
    path.mkdir(parents=True)
    features = {f"observation.images.{c}": {"type": "VISUAL"} for c in cameras}
    features["observation.state"] = {"type": "STATE"}
    (path / "config.json").write_text(json.dumps({"type": "smolvla", "input_features": features}))
    if rename_map is not None:
        (path / "train_config.json").write_text(json.dumps({"rename_map": rename_map}))
    return path


# The lab's SmolVLA (smolvla_cube_v1, 2026-11-05): smolvla_base's three cameras and one empty
# camera; the training renamed the recorded tower (the stand camera) and wrist cameras.
SMOLVLA_CUBE = {
    "cameras": ("camera1", "camera2", "camera3", "empty_camera_0"),
    "rename_map": {
        "observation.images.tower": "observation.images.camera1",
        "observation.images.wrist": "observation.images.camera2",
    },
}


def test_the_training_rename_map_goes_to_the_rollout(tmp_path):
    c, plan = check(tmp_path, place=place(checkpoint(tmp_path / "ck", **SMOLVLA_CUBE)))
    assert c.ok, c.lines
    assert plan.rename == {"stand": "camera1", "wrist": "camera2"}
    argv = tp.command(plan, tmp_path / "calib")
    assert f"--rename_map={json.dumps(_images(plan.rename))}" in argv
    _, plain = check(tmp_path / "plain")  # trained with lab-os's own names: no map
    assert not plain.rename and not any(
        a.startswith("--rename_map") for a in tp.command(plain, tmp_path)
    )
    cams = dict(SMOLVLA_CUBE, rename_map={})  # no map: the policy's names, without the padding
    assert tp.policy_cameras(checkpoint(tmp_path / "nomap", **cams)) == {
        "camera1": "camera1", "camera2": "camera2", "camera3": "camera3"
    }  # fmt: skip


def _images(names):
    return {f"observation.images.{a}": f"observation.images.{b}" for a, b in names.items()}


def place(path, task="Put the cube in the box."):
    return {"trained_policy": {"path": str(path), "task": task}}


def follower_only(tmp_path):
    """The green follower, with its two cameras plugged in; the leader is unplugged."""
    w = world(tmp_path)
    del w["registry"].devices["so101-green-leader"]
    return w


def check(tmp_path, cams=("stand", "wrist"), **kw):
    w = follower_only(tmp_path)
    by_path = tmp_path / "v4l"
    cameras = {"stand": "usb-0:8", "wrist": "usb-0:7"}
    for socket in cameras.values():
        (by_path / f"pci-0000:00:14.0-{socket}:1.0-video-index0").touch()
    from lab_os.devices import Device

    for name, socket in cameras.items():
        w["registry"].devices[f"so101-green-cam-{name}"] = Device(
            name=f"so101-green-cam-{name}", kind="camera", socket=socket, borrowed=True
        )
    return tp.check(place=kw.pop("place", None) or place(checkpoint(tmp_path, cams)), **w, **kw)


def test_all_fine_without_the_leader(tmp_path):
    c, plan = check(tmp_path)
    assert c.ok, c.lines
    assert plan.leader_port == "" and plan.leader_calibration == lt.Plan().leader_calibration
    assert sorted(plan.cameras) == ["stand", "wrist"]
    assert plan.checkpoint.name == "pretrained_model" and plan.task == "Put the cube in the box."


def test_refusals(tmp_path):
    c, _ = check(tmp_path / "a", cams=("front", "wrist"))  # trained with other camera names
    assert not c.ok and any("front, wrist" in t for ok, t in c.lines if not ok)
    c, _ = check(tmp_path / "b", place=place(tmp_path / "nothing"))
    assert not c.ok and any("no config.json" in t for ok, t in c.lines if not ok)
    c, _ = check(tmp_path / "c", busy="LeRobot Control")  # one LeRobot program at a time
    assert not c.ok and any("LeRobot Control is running" in t for ok, t in c.lines if not ok)
    tp.TRAINING_ROLLOUT.unlink()  # no training env on this computer
    c, _ = check(tmp_path / "d")
    assert not c.ok and any("No lerobot-rollout" in t for ok, t in c.lines if not ok)


def test_the_newest_checkpoint_is_the_default(tmp_path, monkeypatch):
    path = checkpoint(tmp_path)
    monkeypatch.setattr(tp, "TRAIN_OUTPUTS", tmp_path / "outputs/train")
    assert tp.newest_checkpoint(tmp_path / "outputs/train") == path
    assert tp.settings({}) == (path, tp.DEFAULT_TASK)
    assert tp.newest_checkpoint(tmp_path / "none") is None


def test_the_command_line(tmp_path):
    """The training env's lerobot-rollout, by its full path (never activated): no dataset (nothing
    in LeRobot's cache, no Hub), the training file's id read from a temporary copy, limp at the
    end, no spoken events."""
    _, plan = check(tmp_path)
    copy = lt.copy_calibration(plan)
    try:
        argv = tp.command(plan, copy)
        assert argv[0] == str(tp.TRAINING_ROLLOUT)
        assert argv[0].endswith("envs/lerobot/bin/lerobot-rollout")
        assert "--strategy.type=base" in argv
        assert f"--policy.path={plan.checkpoint}" in argv
        assert "--robot.id=sheep" in argv and f"--robot.port={plan.follower_port}" in argv
        assert f"--robot.calibration_dir={copy / 'robot'}" in argv
        assert "--task=Put the cube in the box." in argv
        assert "--return_to_initial_position=false" in argv and "--play_sounds=false" in argv
        assert not any(a.startswith(("--dataset", "--teleop")) for a in argv)
        assert not any("activate" in a or a == "conda" for a in argv)
        assert (copy / "robot/sheep.json").read_bytes() == plan.follower_calibration.read_bytes()
        assert not (copy / "teleop").exists()  # no leader
    finally:
        shutil.rmtree(copy)


FAKE_ROLLOUT = """
import sys, time
print("Loading policy from 'x'...", flush=True)
if sys.argv[1] == "bad":
    print("ValueError: unknown policy config", flush=True)
    sys.exit(1)
time.sleep(0.3)
print("INFO Base strategy control loop started", flush=True)
try:
    while True:
        time.sleep(0.05)
except KeyboardInterrupt:
    print("disconnected: torque off", flush=True)
"""


def fake_runner(tmp_path, mode):
    script = tmp_path / "fake_rollout.py"
    script.write_text(FAKE_ROLLOUT)
    return tp.Runner(
        popen=lambda argv, **kw: ctrl_c.popen([sys.executable, str(script), mode], **kw)
    )


def test_loading_until_the_first_action_then_running(tmp_path):
    _, plan = check(tmp_path)
    runner = fake_runner(tmp_path, "good")
    assert runner.start(plan) == "Loading the model…"
    assert runner.state()["phase"] == "loading"
    assert wait_for(lambda: runner.state()["phase"] == "running")
    assert "limp" in runner.stop() and not runner.running()
    assert wait_for(lambda: "disconnected: torque off" in runner.lines)  # it got SIGINT
    assert runner.tmp is None
    assert runner.stop() == "The trained policy isn't running."


def test_a_checkpoint_it_cannot_load_says_the_version(tmp_path):
    _, plan = check(tmp_path)
    runner = fake_runner(tmp_path, "bad")
    runner.start(plan)
    assert wait_for(lambda: runner.said and not runner.running())
    assert (
        "before its first action" in runner.said
        and "The lerobot env's LeRobot is 0.6.2" in runner.said
    )
    assert "Do not change the lerobot env" in runner.said


async def test_the_page_and_its_api(aiohttp_client, monkeypatch):
    from test_hub_server import make_app

    from lab_os.green import Check

    calls = []
    monkeypatch.setattr(tp, "check", lambda **kw: (Check([(False, "unplugged")]), tp.Plan()))
    monkeypatch.setattr(tp.RUNNER, "start", lambda plan: calls.append(plan) or "Loading")
    client = await aiohttp_client(make_app())
    page = await (await client.get("/training")).text()
    assert 'id="tp-start"' in page and "Run the trained policy" in page
    assert "Loading the model…" in page
    got = await (await client.get("/api/trained-policy")).json()
    assert got["ok"] is False and got["running"] is False and got["phase"] == ""
    res = await (await client.post("/api/trained-policy/start")).json()
    assert not calls and res["said"].startswith("Not started")
    monkeypatch.setattr(tp, "check", lambda **kw: (Check([(True, "fine")]), tp.Plan()))
    await client.post("/api/trained-policy/start")
    assert len(calls) == 1
    monkeypatch.setattr(training_api, "is_local", lambda request: False)  # another screen
    assert (await client.post("/api/trained-policy/start")).status == 403
    assert (await client.post("/api/trained-policy/stop")).status == 403
    assert len(calls) == 1


async def test_the_brain_lets_go_of_its_green_arm_and_takes_it_back(aiohttp_client, monkeypatch):
    """Issue #541: the brain drives so101-green. Run the trained policy: the brain closes the arm
    and the green cameras first, and opens them again once the policy's program has ended. Not
    while someone drives the arm: then the page says who."""
    from test_hub_server import VENUE

    from lab_os.green import Check
    from lab_os.hub import server as hub_server
    from lab_os.robots.fake import FakeArm
    from lab_os.teleop.loop import InputState, TeleopLoop
    from lab_os.teleop.server import CONTROL, NAMES

    arm = FakeArm(name="so101-green")
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState())
    app = hub_server.create_brain_app(loop, VENUE, internet=None)
    feeds = app[hub_server.FEEDS]
    lent = []
    monkeypatch.setattr(feeds, "lend", lambda names, why: lent.append((tuple(names), why)))
    monkeypatch.setattr(feeds, "take_back", lambda: lent.append("back"))
    seen = []
    monkeypatch.setattr(
        tp, "check", lambda **kw: seen.append(kw) or (Check([(True, "fine")]), tp.Plan())
    )
    calls = []
    monkeypatch.setattr(tp.RUNNER, "start", lambda plan: calls.append(plan) or "Loading")
    client = await aiohttp_client(app)

    page = object()  # Arm Control on "desk" drives the green arm: the brain keeps it
    app[CONTROL]["ws"], app[NAMES][page] = page, "desk"
    res = await (await client.post("/api/trained-policy/start")).json()
    assert seen[-1]["brain_drives"] == "Arm Control on desk"
    assert "so101-green" in seen[-1]["brain_uses"]
    assert (
        res["said"] == "Not started: Arm Control on desk has so101-green now. Stop it there first."
    )
    assert not calls and loop.arm_connected and not lent

    app[CONTROL]["ws"] = None  # nobody drives it: the brain lets go, then the policy starts
    await client.post("/api/trained-policy/start")
    assert len(calls) == 1 and seen[-1]["brain_drives"] == ""
    assert not loop.arm_connected and not arm.connected and loop.lent_to
    assert lent == [(lt.CAMERAS, loop.lent_to)]
    loop.check_link(1e9)
    assert not loop.arm_connected  # lent: never reopened while the policy runs

    tp.RUNNER.on_end()  # the policy's program ended (Stop, or by itself)
    assert lent[-1] == "back"
    loop.check_link(1e9 + 1)
    assert loop.arm_connected and arm.connected
