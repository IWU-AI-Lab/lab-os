"""Shared test setup: no test ever sees a real API key (no .env, none from the shell), each test
starts with the repo's own config/ as the place, without the lab's own changes (config/local/: an
empty folder instead), and nothing is written to the repo's logs/ (AI spend, kept chats)."""

import pytest

from lab_os import config


@pytest.fixture(autouse=True)
def _no_env_file_and_default_place(monkeypatch, tmp_path_factory):
    nowhere = tmp_path_factory.mktemp("no-env") / ".env"
    monkeypatch.setattr(config, "env_file", lambda: nowhere)
    lab_local = tmp_path_factory.mktemp("lab-local")  # the settings page's changes in the lab
    real_local_dir = config.real_local_dir

    def local_dir(folder=None):
        folder = folder or config.active_dir()
        return (
            lab_local
            if folder.resolve() == config.DEFAULT_DIR.resolve()
            else real_local_dir(folder)
        )

    monkeypatch.setattr(config, "real_local_dir", local_dir)  # local_dir() too, unless simulating
    monkeypatch.setattr(config, "_simulating", False)
    monkeypatch.setattr(config, "_active", None)
    logs = tmp_path_factory.mktemp("logs")
    monkeypatch.setattr(config, "logs_dir", lambda: logs)
    recordings = tmp_path_factory.mktemp("recordings")  # the saved greetings: never into the repo
    monkeypatch.setattr(config, "recordings_dir", lambda: recordings)
    monkeypatch.delenv("LAB_OS_CONFIG", raising=False)
    monkeypatch.delenv("LAB_OS_VENUE", raising=False)
    monkeypatch.delenv("LAB_OS_PERSONA", raising=False)
    for key in ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)  # a key in the shell never reaches a test
    monkeypatch.setenv("LAB_OS_RASPBOT_KEY", "")  # a key that a test makes ends with the test


@pytest.fixture(autouse=True)
def real_find(monkeypatch):
    """No test starts the real Claude Code, which uses the plan of the person who is logged in here
    (issue #711). The value: the real `claude_code.find`."""
    from lab_os.ai import claude_code

    real = claude_code.find
    monkeypatch.setattr(claude_code, "find", lambda home=None: None)
    return real


@pytest.fixture(autouse=True)
def _no_arm_plugged_in(monkeypatch):
    """No serial port counts as there, even when an arm is plugged in to this computer: `lab-os
    serve` with no --arm takes the fake arm in every test (quick job 61)."""
    from lab_os import devices

    monkeypatch.setattr(devices, "port_exists", lambda path: False)


@pytest.fixture(autouse=True)
def _no_real_camera(monkeypatch, tmp_path_factory):
    """No camera counts as plugged in, and no camera stays open for the next test (issue #650): on
    the lab desktop, a test opened the real stand camera, and the next test got its picture. A test
    that gives its own folder of cameras, and the test mode's cameras, work as before."""
    from lab_os import camera_feed, devices

    real, none = devices.camera_paths, str(tmp_path_factory.mktemp("no-cameras"))

    def camera_paths(name, registry=None, by_path=devices.BY_PATH_DIR, sys_dir=devices.SYS_DIR):
        return real(name, registry, none if by_path == devices.BY_PATH_DIR else by_path, sys_dir)

    monkeypatch.setattr(devices, "camera_paths", camera_paths)
    yield
    camera_feed.FEEDS.close_all()
    camera_feed.FEEDS.take_back()


@pytest.fixture(autouse=True)
def _nothing_stopped_and_no_lelab(monkeypatch):
    """No STOP of an earlier test stays on (`lab_os.stops.MARKS` is for the whole process), and no
    test's STOP reaches a LeLab that runs on this computer (issue #750)."""
    from lab_os import green
    from lab_os.stops import MARKS

    monkeypatch.setattr(green, "LELAB_URL", "http://127.0.0.1:9")  # nothing answers there
    MARKS.__init__()
    yield
    MARKS.__init__()


@pytest.fixture
def locked():
    """A registry with off-limits devices: the lab has none since step 11 (the green arms are
    borrowed now), but another place may, and off_limits must keep refusing them."""
    from lab_os.devices import Device, Registry, UsbId

    port = "/dev/serial/by-id/usb-1a86_USB_Single_Serial_LOCKED0001-if00"
    return Registry(
        {
            "locked-arm": Device(
                "locked-arm",
                "so101",
                off_limits=True,
                ports=(port,),
                usb=(UsbId(0x1A86, serial="LOCKED0001"),),
                notes="someone else's",
            ),
            "locked-cams": Device(
                "locked-cams", "camera", off_limits=True, usb=(UsbId(0x0C45, 0x6366),)
            ),
            "xarm1": Device("xarm1", "xarm1s", usb=(UsbId(0x0483, 0x5750, "xArm", "X1"),)),
        }
    )


@pytest.fixture
def aiohttp_client(aiohttp_server, aiohttp_client):
    """pytest-aiohttp's own, set up after `aiohttp_server` so that it closes first: the brain lets
    go of the fake AI and voice services while they still answer (closed the other way round, a
    hearing's goodbye waited 3 s for a service that had stopped answering)."""
    return aiohttp_client


@pytest.fixture(autouse=True)
def _fake_arm_needs_no_settling(monkeypatch):
    """The robot tools hold the last waypoint 0.5 s and wait 0.2 s more before reading where the
    arm is, for real servos that trail behind. The fake arm arrives at once, so the tests keep one
    tick of the hold (the code still runs) and skip the rest: about 0.7 s saved per move."""
    from lab_os.tools import robot

    monkeypatch.setattr(robot, "HOLD_S", 0.02)
    monkeypatch.setattr(robot, "SETTLE_S", 0.0)


@pytest.fixture(autouse=True)
def _no_live_device_scan(monkeypatch):
    """The live device list (quick job 109) sees nothing of the computer the tests run on."""
    from lab_os.hub import live_devices_api

    monkeypatch.setattr(live_devices_api, "scan_system", lambda: ([], [], []))
