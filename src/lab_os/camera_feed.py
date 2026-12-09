"""Live camera pictures for the teleop page (quick job 63): a few frames a second from each camera
of the arm (stand and wrist). The brain opens a camera only while someone looks at it: the first
picture asked for opens it, and it closes `IDLE_S` after the last one. A camera another program has
open (LeLab, a recording: the green set's rule) is refused with a sentence, before it's opened.

One reader thread per camera keeps its newest frame; `jpeg(name)` gives it as a JPEG for a page,
`frame(name)` and `grab(name, path)` give the raw frame to `camera_snapshot` (two opens of one
camera in the same program can fail: quick job 116). Cameras are keyed by their device file: two
names for one camera (the white set's and the green set's for one socket) share one reader, so the
AI and the Cameras page see through one open camera.
Other programs still get "in use" (`devices.InUse`).

In the test mode (`lab-os serve --simulate`, issue #563) a camera is a `TestPicture`: a moving
picture with the camera's name, drawn with Pillow (no OpenCV needed, as on a laptop with plain
`uv sync`).
"""

import logging
import threading
import time
from collections import deque
from collections.abc import Callable

from lab_os import devices, jpeg_warnings
from lab_os.term import ROUTINE

log = logging.getLogger(__name__)

IDLE_S = 5.0  # no picture asked for this long: the camera closes
FPS = 4.0  # pictures a second, at most
# The camera's picture size (issue #465): the arm cameras' biggest 4:3 MJPEG size, the same view
# as 640 × 480 (the table maps keep working). Before, OpenCV's default 640 × 480, sent 480 wide.
CAPTURE_PX = (1280, 960)
WIDTH_PX = 1280  # the pictures' width, at most (the pages and the Quest get the whole picture)
JPEG_QUALITY = 80
FIRST_WAIT_S = 6.0  # the first picture after opening (the camera settles its exposure)
SETTLE_S = 6.0  # the AI's picture: wait at most this long for the exposure to hold still


class CameraError(Exception):
    """Why there's no picture, as a sentence for the page."""


class TestPicture:
    """The test mode's camera (issue #563): the OpenCV capture's grab / retrieve / release, with
    a moving test picture: a bar that sweeps across, the camera's name and the time."""

    SIZE = (640, 480)
    RATE = 15.0  # pictures a second, like a slow camera

    def __init__(self, name: str) -> None:
        self.name = name
        self.start = time.monotonic()

    def grab(self) -> bool:
        """False while the Simulation page has the camera unplugged (issue #564), as a real
        camera whose cable is out gives no picture."""
        from lab_os import simulation

        time.sleep(1 / self.RATE)
        return self.name not in simulation.unplugged()

    def retrieve(self):
        """(True, the picture now as a BGR array), like OpenCV's."""
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont

        w, h = self.SIZE
        t = time.monotonic() - self.start
        picture = Image.new("RGB", (w, h), (52, 58, 66))
        draw = ImageDraw.Draw(picture)
        for i in range(8):  # the grid of a test card
            draw.line([(i * w // 8, 0), (i * w // 8, h)], fill=(70, 78, 88))
            draw.line([(0, i * h // 8), (w, i * h // 8)], fill=(70, 78, 88))
        x = int((t * 120) % (w + 80)) - 80  # the bar sweeps across in about 6 s
        draw.rectangle([x, 0, x + 80, h], fill=(41, 160, 200))
        font = ImageFont.load_default(size=26)
        draw.text((16, 16), f"Simulated: {self.name}", fill=(240, 240, 240), font=font)
        draw.text((16, h - 42), time.strftime("%H:%M:%S"), fill=(240, 240, 240), font=font)
        return True, np.asarray(picture)[:, :, ::-1].copy()  # RGB → BGR, as a camera gives

    def release(self) -> None:
        pass


def _open_capture(path: str):
    if path.startswith(devices.SIM_CAMERA):  # the test mode: never a real camera
        return TestPicture(path.removeprefix(devices.SIM_CAMERA))
    import cv2  # headless OpenCV, imported late

    cap = cv2.VideoCapture(path, cv2.CAP_V4L2)
    if not cap.isOpened():
        cap.release()
        raise CameraError(f"couldn't open the camera at {path}")
    # MJPEG, not the raw default: a raw picture takes much of a USB 2.0 controller's time, which
    # the other cameras and the USB microphone need (quick job 115). A camera without it ignores it.
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    # A camera without this size takes its nearest one (the picture's size is what came).
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAPTURE_PX[0])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAPTURE_PX[1])
    return cap


def _level(frame) -> float:
    """A frame's brightness (0 to 255)."""
    return float(frame.mean())


def _locate(name: str) -> str:
    """The device file of camera `name`, with no check of who has it open (to find it here)."""
    return devices.camera_paths(name)[0]


def pil_jpeg(frame, width_px: int, quality: int = JPEG_QUALITY) -> bytes:
    """A BGR frame as a JPEG at most `width_px` wide, with Pillow: where OpenCV isn't installed
    (the test mode on a laptop with plain `uv sync`, issue #563)."""
    import io

    from PIL import Image

    picture = Image.fromarray(frame[:, :, ::-1])  # BGR → RGB
    if picture.width > width_px:
        picture = picture.resize((width_px, round(picture.height * width_px / picture.width)))
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=quality)
    return out.getvalue()


def _encode(frame, width_px: int) -> bytes:
    try:
        import cv2
    except ImportError:
        return pil_jpeg(frame, width_px)

    h, w = frame.shape[:2]
    if w > width_px:
        frame = cv2.resize(frame, (width_px, round(h * width_px / w)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise CameraError("couldn't encode the picture")
    return buf.tobytes()


class _Feed:
    def __init__(self, path: str, cap, encode: Callable, level: Callable = _level, name: str = ""):
        self.path, self.cap, self.encode, self.level = path, cap, encode, level
        self.name = name or path  # the name it opened under: the JPEG warnings name it
        self.frame = None
        self.settled = threading.Event()  # the exposure held still (or SETTLE_S went by)
        self.opened = time.monotonic()
        self._steady, self._last_level = 0, None
        self.jpeg: bytes | None = None
        self.error = ""
        self.asked = time.monotonic()
        self.reads: deque[float] = deque(maxlen=90)  # when each frame came (the picture rate)
        self.size = (0, 0)  # the camera's frame: width, height
        self.got = threading.Event()
        self.done = False
        self.thread = threading.Thread(target=self._run, name=f"camera {path}", daemon=True)

    def _settle(self, frame) -> None:
        """These cameras start black, then auto-exposure overshoots to white: settled once the
        brightness has held still for a few frames (as `tools.robot_pictures.grab_frame`)."""
        level = self.level(frame)
        before = self._last_level
        self._steady = self._steady + 1 if before is not None and abs(level - before) < 3 else 0
        self._last_level = level
        if (self._steady >= 4 and 8 < level < 245) or time.monotonic() - self.opened > SETTLE_S:
            self.settled.set()

    def _run(self) -> None:
        last = 0.0
        try:
            while not self.done and time.monotonic() - self.asked < IDLE_S:
                if not self.cap.grab():
                    time.sleep(0.05)
                    continue
                self.reads.append(time.monotonic())
                # Unpack only the frames used: the camera sends ~30 a second, and unpacking each
                # 1280 × 960 picture costs the processor about twice as much as before.
                if self.settled.is_set() and time.monotonic() - last < 1 / FPS:
                    continue
                ok, frame = self._retrieve()
                if not ok:
                    continue
                self.frame = frame
                if not self.size[0] and hasattr(frame, "shape"):
                    self.size = (int(frame.shape[1]), int(frame.shape[0]))
                if not self.settled.is_set():
                    self._settle(frame)
                now = time.monotonic()
                if now - last >= 1 / FPS:
                    last = now
                    try:
                        self.jpeg = self.encode(frame, WIDTH_PX)
                        self.got.set()
                    except Exception as e:  # one bad frame: say it, keep reading
                        self.error = str(e)
        finally:
            self.done = True
            self.cap.release()
            log.info("camera %s closed (nobody looks at it)", self.path, extra=ROUTINE)

    def _retrieve(self):
        """Unpack the grabbed picture. libjpeg's lines are counted for this camera, not printed
        to the terminal (issue #695). The test mode's picture has none."""
        if isinstance(self.cap, TestPicture):
            return self.cap.retrieve()
        return jpeg_warnings.retrieve(self.cap, self.name)

    def rate(self, window_s: float = 2.0) -> float:
        """Frames a second the camera gave over the last `window_s` (0 when none came)."""
        now = time.monotonic()
        recent = [t for t in self.reads if now - t <= window_s]
        if len(recent) < 2:
            return 0.0
        return (
            round((len(recent) - 1) / (recent[-1] - recent[0]), 1)
            if recent[-1] > recent[0]
            else 0.0
        )


class CameraFeeds:
    """The brain's open cameras. `device` and `capture` are replaceable for tests."""

    def __init__(
        self,
        device: Callable[[str], str] = devices.camera_device,
        capture: Callable[[str], object] = _open_capture,
        encode: Callable = _encode,
        locate: Callable[[str], str] = _locate,
        level: Callable = _level,
    ):
        self.device, self.capture, self.encode = device, capture, encode
        self.locate, self.level = locate, level
        self.feeds: dict[str, _Feed] = {}  # by device file
        self.paths: dict[str, str] = {}  # camera name → its device file, once opened
        self.lent: dict[str, str] = {}  # device file → why: another program of the brain's has it
        self.lock = threading.Lock()

    def lend(self, names: list[str] | tuple[str, ...], why: str) -> None:
        """Close these cameras and open none of them until take_back(): another program the
        brain starts uses them (the trained policy, issue #541). `why`: what a page is told."""
        closing = []
        with self.lock:
            for name in names:
                try:
                    path = self.locate(name)
                except (KeyError, LookupError, devices.PortNotAllowed):
                    continue  # not plugged in: nothing to close or keep closed
                self.lent[path] = why
                feed = self.feeds.get(path)
                if feed is not None and not feed.done:
                    feed.done = True
                    closing.append(feed)
        for feed in closing:  # its reader releases the camera when it stops
            feed.thread.join(timeout=2.0)

    def take_back(self) -> None:
        """The other program has ended: a page's next picture opens the cameras again."""
        with self.lock:
            self.lent.clear()

    def _lent_why(self, name: str) -> str:
        if not self.lent:
            return ""
        try:
            return self.lent.get(self.locate(name), "")
        except (KeyError, LookupError, devices.PortNotAllowed):
            return ""

    def _path_if_open(self, name: str, find: bool = False) -> str | None:
        """`name`'s device file while it's open here. `find`: also when it's open under another
        name for the same socket (the white and the green names: GOTCHAS 2026-11-24)."""
        path = self.paths.get(name)
        if path is None and find:
            try:
                path = self.locate(name)
            except (KeyError, LookupError, devices.PortNotAllowed):
                return None
        feed = self.feeds.get(path) if path else None
        if feed and not feed.done:
            self.paths[name] = path
            return path
        return None

    def _open(self, name: str, path: str, why: str) -> _Feed:
        """The reader of `path` (lock held): the one open now, or a new one."""
        self.paths[name] = path
        feed = self.feeds.get(path)
        if feed is None or feed.done:  # not open under another name for the same socket
            feed = _Feed(path, self.capture(path), self.encode, self.level, name)
            self.feeds[path] = feed
            feed.thread.start()
            log.info("camera %s (%s) opened for %s", name, path, why)
        feed.asked = time.monotonic()
        return feed

    def jpeg(self, name: str) -> bytes:
        """The newest picture of camera `name`, opening it if needed (blocks up to FIRST_WAIT_S).
        Raises CameraError with the reason (not listed, unplugged, in use by another program)."""
        with self.lock:
            if why := self._lent_why(name):
                raise CameraError(why)
            path = self._path_if_open(name, find=True)
            if path is None:
                try:
                    path = self.device(name)  # the checks: listed, plugged in, nobody else has it
                except (KeyError, LookupError, devices.InUse, devices.PortNotAllowed) as e:
                    raise CameraError(str(e).strip("'\"")) from None
            feed = self._open(name, path, "a page")
        if not feed.got.wait(FIRST_WAIT_S):
            raise CameraError(f"{name} gave no picture yet")
        return feed.jpeg

    def frame(self, name: str):
        """The newest settled raw frame while `name`'s camera is open here, under any of its
        names, else None (then check it and `grab` it)."""
        with self.lock:
            path = self._path_if_open(name, find=True)
            feed = self.feeds[path] if path else None
            if feed is None or not feed.settled.is_set() or feed.frame is None:
                return None
            feed.asked = time.monotonic()
            return feed.frame

    def grab(self, name: str, path: str):
        """One settled raw frame of camera `name` at `path` (checked by the caller: nobody else
        has it). It stays open IDLE_S after, so a page that asks shares it. Blocks up to
        SETTLE_S + FIRST_WAIT_S. Raises CameraError."""
        with self.lock:
            if path in self.lent:
                raise CameraError(self.lent[path])
            feed = self._open(name, path, "the AI")
        end = time.monotonic() + SETTLE_S + FIRST_WAIT_S
        while not feed.settled.wait(0.5):
            feed.asked = time.monotonic()  # keep it open while it settles
            if feed.done or time.monotonic() > end:
                break
        if feed.frame is None:
            raise CameraError(f"{name} gave no picture")
        return feed.frame

    def stats(self, name: str) -> dict | None:
        """A camera that is open now: its picture rate, size and last error (quick job 135's
        diagnostics); None when it is closed."""
        with self.lock:
            path = self.paths.get(name)
            feed = self.feeds.get(path) if path else None
        if feed is None or feed.done:
            return None
        return {
            "fps": feed.rate(),
            "sent_fps": FPS,
            "width": feed.size[0],
            "height": feed.size[1],
            "error": feed.error,
        }

    def open_names(self) -> list[str]:
        """The cameras open now, by name (LeRobot's teleop must not open them: quick job 91)."""
        return [n for n in list(self.paths) if self._path_if_open(n)]

    def close_all(self) -> None:
        for feed in list(self.feeds.values()):
            feed.done = True
        for feed in list(self.feeds.values()):
            feed.thread.join(timeout=1.0)
        self.feeds.clear()


FEEDS = CameraFeeds()  # the brain's (camera_snapshot uses it too)


def arm_cameras(arm: str, registry: devices.Registry | None = None) -> list[str]:
    """The cameras of arm `arm`, by name (`<arm>-cam-…` in devices.yaml), stand before wrist."""
    registry = registry or devices.load_registry()
    names = [
        d.name
        for d in registry.devices.values()
        if d.kind == "camera" and not d.off_limits and d.name.startswith(f"{arm}-cam-")
    ]
    return sorted(names, key=lambda n: (not n.endswith("stand"), n))


def all_cameras(registry: devices.Registry | None = None) -> list[dict]:
    """Every camera in devices.yaml for the Cameras page (quick job 93), one entry per USB socket
    (or port of an arm's hub): {"id": the first name (the one to ask pictures for), "names": every
    name for that place}. Two names for one place are one camera: one picture, not two.
    Off-limits cameras are left out. In devices.yaml order; opens and lists nothing."""
    registry = registry or devices.load_registry()
    out: dict[str, dict] = {}
    for d in registry.devices.values():
        if d.kind != "camera" or d.off_limits:
            continue
        # no socket: its own entry (the picture says what's missing)
        key = d.socket or (f"{d.beside}/{d.hub_port}" if d.beside else d.name)
        if key in out:
            out[key]["names"].append(d.name)
        else:
            out[key] = {"id": d.name, "names": [d.name]}
    return list(out.values())
