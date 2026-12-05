"""Quick job 63: camera pictures on the teleop page. No camera: the device check, the camera and
the JPEG encoder are faked."""

import sys
import time
import types

import pytest
from test_hub_server import make_app  # same folder (pytest puts it on the path)

from lab_os import camera_feed, devices
from lab_os.camera_feed import CameraError, CameraFeeds, arm_cameras
from lab_os.devices import Device, Registry
from lab_os.hub import cameras_api


class FakeCapture:
    def __init__(self, path):
        self.path, self.released, self.reads, self.unpacked = path, False, 0, 0

    def grab(self):
        self.reads += 1
        time.sleep(0.01)
        return True

    def retrieve(self):
        self.unpacked += 1
        return True, f"frame {self.reads}"

    def release(self):
        self.released = True


@pytest.fixture
def feeds(monkeypatch):
    monkeypatch.setattr(camera_feed, "IDLE_S", 0.3)
    opened: list[FakeCapture] = []
    busy: set[str] = set()

    def device(name):
        if name in busy:
            raise devices.InUse(f"{name} is in use by lelab (pid 42): one program per port.")
        if name == "unplugged":
            raise LookupError("unplugged: not plugged in")
        return {
            "white-cam-stand": "/dev/v4l/by-path/usb-0:8",
            "green-cam-stand": "/dev/v4l/by-path/usb-0:8",
        }.get(name, f"/dev/{name}")

    def capture(path):
        opened.append(FakeCapture(path))
        return opened[-1]

    def locate(name):  # no in-use check: where the camera is
        if name == "unplugged":
            raise LookupError("unplugged: not plugged in")
        return {
            "white-cam-stand": "/dev/v4l/by-path/usb-0:8",
            "green-cam-stand": "/dev/v4l/by-path/usb-0:8",
        }.get(name, f"/dev/{name}")

    f = CameraFeeds(
        device=device,
        capture=capture,
        encode=lambda frame, w: frame.encode(),
        locate=locate,
        level=lambda frame: 100.0,  # the exposure holds still at once
    )
    f.opened, f.busy = opened, busy
    yield f
    f.close_all()


def test_a_camera_opens_when_asked_and_closes_when_nobody_looks(feeds):
    assert feeds.jpeg("white-cam-stand").startswith(b"frame")
    time.sleep(0.1)  # a few frames: the exposure settles
    assert len(feeds.opened) == 1 and feeds.frame("white-cam-stand") is not None
    feeds.jpeg("white-cam-stand")
    assert len(feeds.opened) == 1  # still open: the same reader
    time.sleep(0.6)  # nobody asked for longer than IDLE_S
    assert feeds.opened[0].released and feeds.frame("white-cam-stand") is None
    feeds.jpeg("white-cam-stand")
    assert len(feeds.opened) == 2  # opened again on the next picture


def test_two_names_for_one_socket_share_one_reader(feeds):
    feeds.jpeg("white-cam-stand")
    feeds.jpeg("green-cam-stand")
    assert len(feeds.opened) == 1


def test_the_ai_sees_a_camera_a_page_has_open_under_another_name(feeds):
    """Quick job 116: the Cameras page shows socket 8 as the green stand camera; the AI asks for
    the white one. It gets the page's frame, and nothing opens the camera a second time."""
    feeds.jpeg("green-cam-stand")
    time.sleep(0.1)  # a few frames: the exposure settles
    assert feeds.frame("white-cam-stand") is not None
    assert feeds.grab("white-cam-stand", "/dev/v4l/by-path/usb-0:8").startswith("frame")
    assert len(feeds.opened) == 1
    assert feeds.frame("unplugged") is None


def test_a_page_shares_the_camera_the_ai_opened(feeds):
    assert feeds.grab("white-cam-stand", "/dev/v4l/by-path/usb-0:8").startswith("frame")
    assert "white-cam-stand" in feeds.open_names()  # open IDLE_S after: LeRobot keeps off it
    feeds.jpeg("green-cam-stand")
    assert len(feeds.opened) == 1
    time.sleep(0.6)
    assert feeds.opened[0].released  # nobody looks: it closes


def test_the_ai_waits_for_the_exposure(feeds, monkeypatch):
    levels = iter([0, 0, 255, 120] + [121] * 100)  # black, then too bright, then still
    feeds.level = lambda frame: next(levels, 121)
    frame = feeds.grab("white-cam-wrist", "/dev/white-cam-wrist")
    assert int(frame.split()[1]) >= 8  # not one of the first, dark frames


def test_a_settled_camera_unpacks_only_the_pictures_it_sends(feeds, monkeypatch):
    """Issue #465: 1280 × 960 pictures cost more to unpack, so a settled camera unpacks only
    FPS pictures a second, and skips the camera's other frames."""
    monkeypatch.setattr(camera_feed, "FPS", 5.0)
    feeds.jpeg("white-cam-stand")
    time.sleep(0.6)
    feeds.jpeg("white-cam-stand")  # keep it open
    cap = feeds.opened[0]
    assert cap.reads > 25 and cap.unpacked < cap.reads / 3


def test_the_camera_is_asked_for_its_biggest_4_3_picture(monkeypatch):
    """Issue #465: before, OpenCV's default 640 × 480 (the same view: the table maps stay)."""
    asked = {}

    class Cap:
        def isOpened(self):
            return True

        def set(self, prop, value):
            asked[prop] = value

    cv2 = types.SimpleNamespace(
        VideoCapture=lambda path, api: Cap(),
        CAP_V4L2=200,
        CAP_PROP_FOURCC=6,
        CAP_PROP_FRAME_WIDTH=3,
        CAP_PROP_FRAME_HEIGHT=4,
        VideoWriter_fourcc=lambda *c: "".join(c),
    )
    monkeypatch.setitem(sys.modules, "cv2", cv2)
    camera_feed._open_capture("/dev/video0")
    assert asked == {6: "MJPG", 3: 1280, 4: 960}
    assert camera_feed.WIDTH_PX >= 1280  # the pages get the whole picture


def test_a_camera_another_program_has_is_refused(feeds):
    feeds.busy.add("white-cam-wrist")
    with pytest.raises(CameraError, match="in use by lelab"):
        feeds.jpeg("white-cam-wrist")
    with pytest.raises(CameraError, match="not plugged in"):
        feeds.jpeg("unplugged")
    assert feeds.opened == []  # nothing was opened


def test_an_arms_cameras_by_name():
    reg = Registry(
        {
            "so101-white": Device("so101-white", "so101"),
            "so101-white-cam-wrist": Device("so101-white-cam-wrist", "camera", socket="usb-0:7"),
            "so101-white-cam-stand": Device("so101-white-cam-stand", "camera", socket="usb-0:8"),
            "so101-green-cam-stand": Device("so101-green-cam-stand", "camera", socket="usb-0:8"),
        }
    )
    assert arm_cameras("so101-white", reg) == ["so101-white-cam-stand", "so101-white-cam-wrist"]
    assert arm_cameras("fake-arm", reg) == []


async def test_the_brain_serves_the_pictures(aiohttp_client, feeds, monkeypatch):
    from lab_os.hub.server import FEEDS

    app = make_app()
    app[FEEDS] = feeds
    client = await aiohttp_client(app)
    cams = await (await client.get("/api/arm-cameras")).json()
    assert cams == {"arm": "fake-arm", "cameras": []}  # the fake arm has none
    res = await client.get("/api/camera-feed/white-cam-stand")
    assert res.status == 200 and res.content_type == "image/jpeg"
    assert res.headers["Cache-Control"] == "no-store"
    feeds.busy.add("white-cam-wrist")
    res = await client.get("/api/camera-feed/white-cam-wrist")
    assert res.status == 409 and "in use by lelab" in await res.text()


def test_the_teleop_page_shows_them_under_the_joints():
    from test_hub_server import SRC

    web = SRC / "teleop" / "web"
    assert 'id="arm-cams"' in (web / "arm" / "arm-panel.js").read_text()
    assert "initCams(link)" in (web / "teleop-page.js").read_text()
    cams = (web / "cams.js").read_text()
    assert "/api/camera-feed/" in cams and "document.hidden" in cams  # only while it's shown


def test_every_camera_once_for_each_socket():
    """Quick job 93: two names for one socket are one camera on the Cameras page."""
    reg = Registry(
        {
            "so101-green-cam-wrist": Device("so101-green-cam-wrist", "camera", socket="usb-0:7"),
            "so101-white": Device("so101-white", "so101"),
            "so101-white-cam-wrist": Device("so101-white-cam-wrist", "camera", socket="usb-0:7"),
            "so101-white-cam-stand": Device("so101-white-cam-stand", "camera", socket="usb-0:8"),
            "secret-cam": Device("secret-cam", "camera", off_limits=True, socket="usb-0:9"),
            "new-cam": Device("new-cam", "camera"),  # no socket yet: shown, its picture says why
            "hub-cam": Device("hub-cam", "camera", beside="so101-white", hub_port="2"),
            "hub-cam-2": Device("hub-cam-2", "camera", beside="so101-white", hub_port="2"),
        }
    )
    assert camera_feed.all_cameras(reg) == [
        {
            "id": "so101-green-cam-wrist",
            "names": ["so101-green-cam-wrist", "so101-white-cam-wrist"],
        },
        {"id": "so101-white-cam-stand", "names": ["so101-white-cam-stand"]},
        {"id": "new-cam", "names": ["new-cam"]},
        {"id": "hub-cam", "names": ["hub-cam", "hub-cam-2"]},  # one port of the arm's hub
    ]
    assert camera_feed.all_cameras(Registry({})) == []


async def test_the_cameras_page(aiohttp_client, monkeypatch):
    """Quick job 93: the page and its list; it asks only for the pictures it shows, and keeps the
    switches for each device."""
    from test_hub_server import SRC

    from lab_os.hub import live_devices_api

    # quick job 109: the cameras plugged in now (the live list), not every one in devices.yaml
    cam = {"video": "/dev/video0", "title": "USB Camera", "usb": "1-8", "socket": "usb-0:8"}
    webcam = {"video": "/dev/video2", "title": "HD Webcam C615", "usb": "3-2", "socket": "usb-0:2"}
    monkeypatch.setattr(live_devices_api, "scan_system", lambda: ([], [cam, webcam], []))
    client = await aiohttp_client(make_app())
    await live_devices_api.look_at_devices(client.app)
    got = (await (await client.get("/api/cameras")).json())["cameras"]
    # socket 8 is the green set's stand camera (the white set's are on its arm's hub, quick job 115)
    assert [c["id"] for c in got] == ["so101-green-cam-stand", "camera-usb-0-2"]
    assert got[0]["names"] == ["so101-green-cam-stand"]
    assert got[1]["known"] is False and "C615" in got[1]["title"]
    page = await (await client.get("/cameras")).text()
    assert "/web/design/kit.css" in page and "/api/cameras" in page
    assert "/api/camera-feed/" in page and "document.hidden" in page
    assert 'setPref("cameras_hidden"' in page and "There is no camera" in page
    views = (await (await client.get("/api/hub")).json())["views"]
    assert {"id": "cameras", "title": "Cameras", "page": "/cameras"} in views
    # a button around the core (the builder, 2026-11-23), with its icon in the designed hub
    assert {"id": "cameras", "title": "Cameras", "page": "/cameras"} in (
        await (await client.get("/api/hub")).json()
    )["modules"]
    assert (
        'cameras: ["Cameras", "i-cam", "page"]' in (SRC / "hub" / "web" / "design.html").read_text()
    )


async def test_the_board_drawn_on_the_live_picture(aiohttp_client, monkeypatch):
    """The Cameras page's Board button: the brain draws the tic-tac-toe board on the board
    camera's live pictures (also under another name for its socket), and on no other camera."""
    from test_table_map import _jpeg, _plain_map

    from lab_os.hub import server
    from lab_os.tools import tic_tac_toe

    game = tic_tac_toe.load()
    plain = _jpeg()

    class Feeds:
        def jpeg(self, name):
            return plain

        def close_all(self):
            pass

    monkeypatch.setattr(cameras_api.table_map, "load", lambda cam: _plain_map(cam))
    cams = [
        {"id": "other-cam", "names": [game.camera, "other-cam"]},  # one socket, two names
        {"id": "wrist-cam", "names": ["wrist-cam"]},
    ]
    monkeypatch.setattr(camera_feed, "all_cameras", lambda: cams)
    monkeypatch.setattr(cameras_api, "live_cameras", lambda app: [dict(c) for c in cams])
    app = make_app()
    app[server.FEEDS] = Feeds()
    client = await aiohttp_client(app)
    got = (await (await client.get("/api/cameras")).json())["cameras"]
    assert [c["board"] for c in got] == [True, False]
    drawn = await (await client.get("/api/camera-feed/other-cam?board=1")).read()
    assert drawn != plain
    assert await (await client.get("/api/camera-feed/other-cam")).read() == plain
    assert await (await client.get("/api/camera-feed/wrist-cam?board=1")).read() == plain
    monkeypatch.setattr(cameras_api.table_map, "load", lambda cam: None)  # no table map: no board
    got = (await (await client.get("/api/cameras")).json())["cameras"]
    assert not any(c["board"] for c in got)
    assert await (await client.get("/api/camera-feed/other-cam?board=1")).read() == plain
    page = await (await client.get("/cameras")).text()
    assert "?board=1" in page and "c.board" in page


def _png(w: int, h: int, shade: int) -> bytes:
    """A plain grey PNG of w×h (a stand-in for a camera picture)."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = b"".join(b"\0" + bytes([shade]) * w for _ in range(h))
    head = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


async def test_the_shown_picture_never_goes_blank():
    """Issue #463: the camera pictures flickered on slower devices. Each change to the Arm Control
    page's picture box shows a picture that is already decoded (never an empty frame)."""
    from headless import launch
    from test_hub_server import SRC

    cams_js = (SRC / "teleop" / "web" / "cams.js").read_text()
    page_html = """<!doctype html><div id="arm-cams" hidden></div><script type="module">
      import { initCams } from "/cams.js";
      window.blank = 0; window.changes = 0;
      new MutationObserver(() => {
        for (const img of document.querySelectorAll("#arm-cams img")) {
          if (img.hidden || !img.src) continue;
          window.changes++;
          if (!(img.complete && img.naturalWidth > 0)) window.blank++;
        }
      }).observe(document.getElementById("arm-cams"),
        { subtree: true, childList: true, attributes: true, attributeFilter: ["src"] });
      initCams({ on() {} });
    </script>"""
    frames = [_png(640, 480, s) for s in (40, 120, 200)]
    sent = 0

    async def serve(route):
        nonlocal sent
        url = route.request.url
        if url.endswith("/cams.js"):
            await route.fulfill(body=cams_js, content_type="text/javascript")
        elif url.endswith("/api/arm-cameras"):
            cams = [{"name": "white-cam-stand", "label": "Stand"}]
            await route.fulfill(json={"arm": "so101-white", "cameras": cams})
        elif "/api/camera-feed/" in url:
            sent += 1
            await route.fulfill(body=frames[sent % len(frames)], content_type="image/png")
        else:
            await route.fulfill(body=page_html, content_type="text/html")

    p, browser = await launch()
    try:
        page = await browser.new_page()
        cdp = await page.context.new_cdp_session(page)
        await cdp.send("Emulation.setCPUThrottlingRate", {"rate": 6})  # a slower device
        await page.route("http://cams.test/**", serve)
        await page.goto("http://cams.test/")
        await page.wait_for_function("window.changes >= 5", timeout=20_000)
        assert await page.evaluate("window.blank") == 0
        assert await page.evaluate("document.querySelectorAll('#arm-cams img').length") == 1
    finally:
        await browser.close()
        await p.stop()


def test_cameras_lent_to_another_program_stay_closed_until_taken_back(feeds):
    """Issue #541: the brain closes the green cameras for the trained policy and opens none of
    them (for a page or the AI) until the policy's program has ended."""
    feeds.jpeg("green-cam-stand")
    feeds.lend(["green-cam-stand", "unplugged"], "The trained policy has it now.")
    assert feeds.opened[0].released and feeds.open_names() == []
    with pytest.raises(CameraError, match="The trained policy has it now"):
        feeds.jpeg("white-cam-stand")  # another name for the same socket
    with pytest.raises(CameraError, match="The trained policy has it now"):
        feeds.grab("white-cam-stand", "/dev/v4l/by-path/usb-0:8")
    assert len(feeds.opened) == 1
    feeds.take_back()
    assert feeds.jpeg("green-cam-stand").startswith(b"frame")
    assert len(feeds.opened) == 2
