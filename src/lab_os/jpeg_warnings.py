"""The camera's JPEG warnings (issue #695): libjpeg, inside OpenCV, writes a line such as
"Corrupt JPEG data: 2 extraneous bytes before marker 0xd9" straight to the terminal (file 2) for
each picture it unpacks with a fault. With the Cameras page open, the terminal filled with them, and
no line said which camera sent them.

`retrieve(cap, name)` unpacks one picture with file 2 sent to a pipe for that moment. Then it reads
the pipe: it counts libjpeg's lines for camera `name` and sends every other line on to the terminal
unchanged. The log gets one line for each camera at once, then at most one each `EVERY_S`, with the
count. One lock: one camera unpacks at a time, so each line has its camera.
"""

import logging
import os
import re
import threading
import time
from collections.abc import Callable

log = logging.getLogger(__name__)

EVERY_S = 300.0  # one log line for each camera, at most, in this time
JPEG_LINE = re.compile(rb"^(Corrupt JPEG data|Premature end of JPEG file|Invalid JPEG file)")

_lock = threading.Lock()
_pipe: tuple[int, int] | None = None  # (read end, write end), made at the first use


class JpegWarnings:
    """The count of libjpeg's lines for each camera, and when the log said it last."""

    def __init__(self, every_s: float = EVERY_S, clock: Callable[[], float] = time.monotonic):
        self.every_s, self.clock = every_s, clock
        self.counts: dict[str, int] = {}  # since the last log line
        self.said: dict[str, float] = {}  # when the log said it
        self.totals: dict[str, int] = {}  # this run

    def count(self, name: str, line: str) -> None:
        """One libjpeg line for camera `name`: the log says it now and then, with the count."""
        self.counts[name] = self.counts.get(name, 0) + 1
        self.totals[name] = self.totals.get(name, 0) + 1
        now = self.clock()
        last = self.said.get(name)
        if last is not None and now - last < self.every_s:
            return
        n = self.counts.pop(name)
        since = "" if last is None else f" in the last {now - last:.0f} s"
        log.warning(
            "camera %s: %d %s with JPEG faults%s (libjpeg: %s)",
            name,
            n,
            "picture" if n == 1 else "pictures",
            since,
            line,
        )
        self.said[name] = now


WARNINGS = JpegWarnings()


def _drain(fd: int, name: str, warnings: JpegWarnings) -> None:
    data = b""
    while True:
        try:
            chunk = os.read(fd, 65536)
        except BlockingIOError:
            break
        if not chunk:
            break
        data += chunk
    if not data:
        return
    other = b""
    for line in data.splitlines(keepends=True):
        if JPEG_LINE.match(line):
            warnings.count(name, line.decode("utf-8", "replace").strip())
        else:
            other += line
    if other:  # not libjpeg's: the terminal gets it, unchanged
        os.write(2, other)


def retrieve(cap, name: str, warnings: JpegWarnings = WARNINGS):
    """`cap.retrieve()` (OpenCV's: unpack the grabbed picture), with libjpeg's lines counted for
    camera `name` instead of printed. Other lines written in that moment still reach the
    terminal."""
    global _pipe
    with _lock:
        if _pipe is None:
            r, w = os.pipe()
            os.set_blocking(r, False)
            _pipe = (r, w)
        r, w = _pipe
        try:
            saved = os.dup(2)
        except OSError:  # no file 2 (a program started with it closed): nothing to keep clean
            return cap.retrieve()
        os.dup2(w, 2)
        try:
            return cap.retrieve()
        finally:
            os.dup2(saved, 2)
            os.close(saved)
            _drain(r, name, warnings)
