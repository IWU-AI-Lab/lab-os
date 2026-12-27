"""The test mode, part 1 (issue #563): `lab-os serve --simulate` fakes every robot and camera in
devices.yaml, opens no real device, and saves everything in its own folder. No hardware."""

import argparse
import logging
import shutil

import pytest

from lab_os import REPO_ROOT, camera_feed, config, devices, settings
from lab_os.hub import live_devices_api, server
from lab_os.hub.live_devices import LiveDevices, SeenStore
from lab_os.plugins.raspbot import driver as raspbot
from lab_os.plugins.so101 import training as training_api
from lab_os.robots.fake import FakeArm
from lab_os.teleop import cli as teleop_cli
from lab_os.teleop.arms import Arms
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.venues import load_venue

KEY = "place:name"  # a setting in ⚙ (place.yaml)


@pytest.fixture
def lab(tmp_path):
    """A copy of the lab's place (its devices.yaml), with its own local/ folder."""
    folder = tmp_path / "lab"
    folder.mkdir()
    for name in ("place.yaml", "devices.yaml"):
        shutil.copyfile(REPO_ROOT / "config" / name, folder / name)
    shutil.copytree(REPO_ROOT / "config" / "venues", folder / "venues")
    config.use(folder)
    return folder


@pytest.fixture
def sim(lab):
    config.start_simulation()
    return lab


def test_the_real_version_is_unchanged(lab):
    assert not config.simulating()
    assert config.local_dir() == lab / "local"
    assert config.layers("place.yaml") == [lab / "place.yaml"]


def test_a_setting_goes_to_the_test_folder_and_the_real_one_stays(lab):
    settings.write(KEY, "Real lab")  # the real version's own change: the start point
    local = lab / "local" / "place.yaml"
    before = local.read_text()
    config.start_simulation()
    assert config.local_dir() == lab / "simulation"
    assert settings.values("place")["name"] == "Real lab"  # read from the real local/
    settings.write(KEY, "Test lab")
    assert config.load_place().name == "Test lab"
    assert (lab / "simulation" / "place.yaml").is_file()
    assert local.read_text() == before  # never written
    assert settings.reset(KEY) == "Real lab"  # "Reset to default" goes back to the real value
    settings.write(KEY, "Test lab")
    config.stop_simulation()
    assert config.load_place().name == "Real lab"  # the real one is back


def test_the_start_point_is_copied_once(lab):
    (lab / "local").mkdir()
    (lab / "local" / "hub-devices.yaml").write_text("devices: {}\n")
    (lab / "local" / "seen-devices.yaml").write_text("devices: {}\n")
    sim = config.start_simulation()
    assert (sim / "hub-devices.yaml").read_text() == "devices: {}\n"
    assert not (sim / "seen-devices.yaml").exists()  # the simulated list starts empty
    (sim / "hub-devices.yaml").write_text("changed in the test mode\n")
    config.start_simulation()
    assert (sim / "hub-devices.yaml").read_text() == "changed in the test mode\n"
    assert (lab / "local" / "hub-devices.yaml").read_text() == "devices: {}\n"


def test_logs_go_to_the_test_folder(sim):
    from lab_os import brainlog

    assert brainlog.log_folder() == sim / "simulation" / "logs"


def test_no_real_port_or_usb_device_opens(sim):
    for opener in (devices.serial_port, devices.find_usb_device):
        with pytest.raises(devices.PortNotAllowed, match="test mode"):
            opener("so101-white")
    with pytest.raises(devices.PortNotAllowed, match="test mode"):
        devices.check_port_allowed("/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B41532410-if00")


def test_a_camera_is_a_moving_test_picture(sim):
    name = "so101-white-cam-stand"
    path = devices.camera_device(name)
    assert path == devices.SIM_CAMERA + name
    cap = camera_feed._open_capture(path)
    assert isinstance(cap, camera_feed.TestPicture)
    ok, first = cap.retrieve()
    assert ok and first.shape == (480, 640, 3)
    cap.start -= 1.0  # a second later: the bar moved
    assert (cap.retrieve()[1] != first).any()
    jpeg = camera_feed.pil_jpeg(first, 320)
    assert jpeg[:2] == b"\xff\xd8"
    feeds = camera_feed.CameraFeeds()
    try:
        assert feeds.jpeg(name)[:2] == b"\xff\xd8"  # what the Cameras page gets
    finally:
        feeds.close_all()


def test_an_off_limits_or_unknown_camera_still_refuses(sim):
    with pytest.raises(KeyError):
        devices.camera_device("no-such-camera")


def loop_args(**kw):
    base = {"venue": None, "arm": None, "left_arm": None, "speed": None, "quiet": True}
    return argparse.Namespace(**(base | kw))


def test_the_brain_drives_both_simulated_so101s(sim):
    args = loop_args()
    loop = teleop_cli.make_arms(args)
    try:
        assert isinstance(loop.right.arm, FakeArm) and loop.right.arm.name == "so101-white"
        assert isinstance(loop.left.arm, FakeArm) and loop.left.arm.name == "so101-green"
        assert not teleop_cli.any_real_arm(args)
        assert args.auto_arm is False  # it looks for no real arm
    finally:
        teleop_cli.close_arms(loop)


def test_the_simulated_xarm_is_the_xarm_model(sim):
    loop = teleop_cli.make_arms(loop_args(arm="xarm1"))
    try:
        assert isinstance(loop.right.arm, FakeArm) and loop.right.arm.name == "xarm1"
        assert loop.right.arm.model != "so101"
    finally:
        teleop_cli.close_arms(loop)


def test_the_raspbot_is_simulated(sim):
    (desk,) = raspbot.from_registry(devices.load_registry())
    assert isinstance(desk.bot, raspbot.FakeRaspbot) and desk.bot.name == "raspbot1"


def test_every_robot_and_camera_is_on_the_list_as_simulated(sim):
    registry = devices.load_registry()
    arm = FakeArm(name="so101-white")
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState())

    class Hub:
        def listing(self):
            return []

    app = {server.ARMS: Arms(loop), server.HUB_DEVICES: Hub()}
    got = {d["id"]: d for d in live_devices_api.live_entries(app, [], [], [], {})}
    want = {
        d.name
        for d in registry.devices.values()
        if d.kind in ("so101", "so101-leader", "xarm1s", "raspbot", "camera") and not d.off_limits
    }
    assert want <= set(got)
    assert {"so101-green", "xarm1", "raspbot1", "so101-white-cam-wrist"} <= want
    assert all(got[n]["simulated"] and got[n]["via"] == "Simulated" for n in want)
    assert got["so101-white"]["driven"] is True  # the arm the brain drives: its power line
    assert "quest-a" not in got  # not a robot or a camera


@pytest.mark.documents
async def test_the_status_says_simulated(sim, aiohttp_client):
    arm = FakeArm(name="so101-white")
    arm.connect()
    app = server.create_brain_app(
        TeleopLoop(arm=arm, inputs=InputState()),
        load_venue(),
        internet=None,
        seen_devices=SeenStore(sim / "seen.yaml"),
    )
    assert app[server.LIVE_SCAN]() == ([], [], [])  # nothing on the computer is looked at
    client = await aiohttp_client(app)
    assert (await (await client.get("/api/status")).json())["simulated"] is True
    assert "simulated" in server.lab_status(app)
    green = await training_api.green_start()
    assert green["started"] is False and "test mode" in green["said"]
    assert isinstance(app[server.LIVE], LiveDevices)


async def test_the_real_status_says_not_simulated(lab, aiohttp_client):
    arm = FakeArm()
    arm.connect()
    app = server.create_brain_app(TeleopLoop(arm=arm, inputs=InputState()), load_venue())
    client = await aiohttp_client(app)
    assert (await (await client.get("/api/status")).json())["simulated"] is False


def test_the_pages_show_the_mark():
    src = REPO_ROOT / "src" / "lab_os"
    hub = (src / "hub" / "web" / "design.html").read_text()
    assert 'id="f-sim"' in hub and '$("#f-sim").hidden = !st.simulated' in hub
    assert "<small>Simulated</small>" in hub and '<span class="sim">Simulated</span>' in hub
    cc = (src / "hub" / "web" / "command-center.js").read_text()
    assert 'sub: d.simulated ? "Simulated" : ""' in cc
    monitor = (src / "teleop" / "web" / "monitor-list.js").read_text()
    assert '". Simulated"' in monitor


def test_serve_simulate_opens_no_real_arm(lab, monkeypatch, caplog):
    from lab_os import cli

    def no_real_arm(**kw):
        raise AssertionError("the test mode made a real arm")

    monkeypatch.setattr("lab_os.plugins.so101.driver.SO101Arm", no_real_arm)
    monkeypatch.setattr("asyncio.run", lambda coro: coro.close())
    seen = {}
    real = cli.create_brain_app

    def spy(loop, venue, **kw):
        seen.update(kw, loop=loop)
        return real(loop, venue, **kw)

    monkeypatch.setattr(cli, "create_brain_app", spy)
    caplog.set_level(logging.INFO)
    cli.main(["serve", "--simulate", "--config", str(lab), "--mcp-port", "0"])
    assert config.simulating()
    assert [x.arm.name for x in seen["loop"].chosen] == ["so101-white", "so101-green"]
    assert seen["adb_reverse"] is None
    seen["find_arm"].look(load_venue(), seen["loop"].names())
    assert seen["find_arm"].to_open == ["xarm1"]  # the third simulated arm
    assert isinstance(seen["robots"]["raspbot"][0].bot, raspbot.FakeRaspbot)
    assert "TEST MODE" in caplog.text  # the log file; the startup summary says it (#593)
    assert not (lab / "local").exists()  # nothing written to the real folder


def test_the_startup_summary_says_the_test_mode_and_the_simulated_robots(lab, monkeypatch):
    """Issue #593: the summary block names what the brain runs with; the Raspbot's line comes
    from its own module (`logparts.add_part`)."""
    from types import SimpleNamespace

    from lab_os import cli, logparts, startup_summary

    monkeypatch.setattr("asyncio.run", lambda coro: coro.close())
    apps = []
    real = cli.create_brain_app
    monkeypatch.setattr(
        cli, "create_brain_app", lambda *a, **kw: apps.append(real(*a, **kw)) or apps[-1]
    )
    cli.main(["serve", "--simulate", "--config", str(lab), "--mcp-port", "0"])
    args = SimpleNamespace(port=8080, host="0.0.0.0", mcp_port=0)
    lines = startup_summary.lines(
        logparts.Start(app=apps[0], args=args), config.load_place(), devices.load_registry()
    )
    by_label = {line.label: line for line in lines}
    assert by_label["Hub"].text.startswith("http://localhost:8080/")
    assert by_label["Other devices"].mark == "ok"
    assert by_label["Test mode"].mark == "warn"
    assert by_label["Arms"].text == "so101-white (simulated), so101-green (left, simulated)"
    assert by_label["Raspbot"].text == "raspbot1 (simulated)"
    assert " simulated: so101-" in by_label["Cameras"].text
    assert by_label["AI tools"].mark == "off"
    labels = [line.label for line in lines]
    assert labels.index("Arms") < labels.index("Raspbot") < labels.index("Cameras")
