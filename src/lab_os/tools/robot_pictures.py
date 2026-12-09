"""The robot tools' pictures (lab_os.tools.robot, issue #566): a picture from
each camera before and after a move, and one settled frame for camera_snapshot.
"""

import asyncio
import logging
import time

from lab_os import jpeg_warnings
from lab_os.tools.robot_rules import PICTURE_WAIT_S, PICTURE_WIDTH_PX, Refused

log = logging.getLogger(__name__)


async def take_pictures(cameras: list[str]) -> dict[str, bytes]:
    """A picture from each camera through the brain's camera feeds ({camera: JPEG}). A camera
    that is busy, unplugged or slow is left out: a picture never holds up or stops a move."""
    from lab_os.camera_feed import FEEDS

    async def one(name: str) -> bytes | None:
        try:
            jpeg = await asyncio.wait_for(asyncio.to_thread(FEEDS.jpeg, name), PICTURE_WAIT_S)
            return await asyncio.to_thread(shrink_jpeg, jpeg, PICTURE_WIDTH_PX)
        except Exception as e:  # the move goes on without this picture
            log.info("no picture from %s for the AI tool log: %s", name, e)
            return None

    got = await asyncio.gather(*(one(n) for n in cameras))
    return {n: j for n, j in zip(cameras, got, strict=True) if j}


def shrink_jpeg(jpeg: bytes, width_px: int) -> bytes:
    """A JPEG at most `width_px` wide."""
    import io

    from PIL import Image

    with Image.open(io.BytesIO(jpeg)) as img:
        if img.width <= width_px:
            return jpeg
        small = img.convert("RGB").resize((width_px, round(img.height * width_px / img.width)))
    out = io.BytesIO()
    small.save(out, "JPEG", quality=80)
    return out.getvalue()


def grab_jpeg(path: str, width_px: int, camera: str) -> bytes:
    """One settled frame of `camera` at `path` as a JPEG `width_px` wide. It opens through the
    brain's camera feeds, so a page that shows the camera now shares it (quick job 116)."""
    from lab_os.camera_feed import FEEDS, CameraError

    try:
        return frame_jpeg(FEEDS.grab(camera, path), width_px)
    except CameraError as e:
        raise Refused(str(e)) from e


def frame_jpeg(frame, width_px: int) -> bytes:
    """A frame as a JPEG `width_px` wide (at most its own width)."""
    try:
        import cv2  # headless OpenCV, imported late
    except ImportError:  # the test mode on a laptop (issue #563): Pillow does it
        from lab_os.camera_feed import pil_jpeg

        return pil_jpeg(frame, width_px)

    h, w = frame.shape[:2]
    if w > width_px:
        frame = cv2.resize(frame, (width_px, round(h * width_px / w)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise Refused("couldn't encode the picture")
    return buf.tobytes()


def grab_frame(path: str):
    """One settled frame (BGR array, the camera's own size) from the camera at `path`."""
    import cv2

    cap = cv2.VideoCapture(path, cv2.CAP_V4L2)
    try:
        if not cap.isOpened():
            raise Refused(f"couldn't open the camera at {path}")
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))  # as camera_feed: USB time
        frame = None
        last = None
        steady = 0
        start = time.monotonic()
        # These cameras start black, then auto-exposure overshoots to white: keep reading until
        # the brightness has held still for a few frames (at most ~6 s).
        while time.monotonic() - start < 6:
            ok = cap.grab()
            if ok:  # libjpeg's lines counted, not printed (issue #695)
                ok, got = jpeg_warnings.retrieve(cap, path)
            if not ok:
                continue
            frame = got
            level = float(got.mean())
            steady = steady + 1 if last is not None and abs(level - last) < 3 else 0
            last = level
            if steady >= 4 and 8 < level < 245:
                break
        if frame is None:
            raise Refused(f"the camera at {path} gave no picture")
    finally:
        cap.release()
    return frame
