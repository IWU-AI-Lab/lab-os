"""Shared test setup: no test ever sees a real API key (no .env, none from the shell), each test
starts with the repo's own config/ as the place, without the lab's own changes (config/local/: an
empty folder instead), and nothing is written to the repo's logs/ (AI spend, kept chats)."""

import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from lab_os import config, venues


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
    monkeypatch.setattr(config, "_venue", None)  # no venue of an earlier test (issue #806)
    monkeypatch.setattr(venues, "_next_start", None)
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
    monkeypatch.setenv("LAB_OS_COMMAND_CENTER_KEY", "")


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
    """No serial port and no HID device (the xArm) counts as there, even when an arm is plugged in
    to this computer: `lab-os serve` with no --arm takes the fake arm in every test."""
    from lab_os import devices

    monkeypatch.setattr(devices, "port_exists", lambda path: False)
    monkeypatch.setattr(devices, "hid_enumerate", lambda vendor_id, product_id: [])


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


@pytest.fixture(autouse=True)
def _every_robot_at_100_percent(_no_env_file_and_default_place):
    """No speed limit of an earlier test stays on (`lab_os.speeds.LIMITS` is for the whole process),
    and each test reads its own place's files (issue #776)."""
    from lab_os.speeds import LIMITS

    LIMITS.__init__()
    yield
    LIMITS.__init__()


@pytest.fixture(autouse=True)
def _no_ai_waits_for_a_question(request, monkeypatch, _no_env_file_and_default_place):
    """`lab_os.permissions.PERMISSIONS` is for the whole process: each test starts with a new one.
    Every robot is in the AI mode Auto, so that a test of a move waits for no person's answer. A
    test of the modes (issue #777) uses the fixture `ai_modes`: then place.yaml decides."""
    from lab_os.permissions import AUTO, PERMISSIONS

    PERMISSIONS.__init__()

    if "ai_modes" not in request.fixturenames:
        monkeypatch.setattr(PERMISSIONS, "read", lambda: (AUTO, {}))
    yield
    PERMISSIONS.__init__()


@pytest.fixture
def ai_modes():
    """The AI modes of place.yaml: Ask, and raspbot1 in Auto."""
    from lab_os.permissions import PERMISSIONS

    return PERMISSIONS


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


class FileServer:
    """Files on this computer over HTTP, for the downloads: no test uses the internet."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.asked: list[str] = []
        self.short: set[str] = set()  # the connection ends in the middle of these
        self.go = threading.Event()  # clear: each answer waits after its first byte
        self.go.set()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                outer.asked.append(self.path)
                data = outer.files.get(self.path)
                if data is None:
                    return self.send_error(404)
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data[:1])
                self.wfile.flush()
                outer.go.wait(10)
                if self.path not in outer.short:
                    self.wfile.write(data[1:])

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.http.daemon_threads = True
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def url(self, name: str, data: bytes) -> str:
        self.files[f"/{name}"] = data
        return f"http://127.0.0.1:{self.http.server_port}/{name}"

    def file(self, name: str, data: bytes):
        from lab_os.downloads import File

        return File(name, self.url(name, data), len(data), hashlib.sha256(data).hexdigest())


@pytest.fixture
def file_server():
    server = FileServer()
    yield server
    server.go.set()
    server.http.shutdown()
    server.http.server_close()
