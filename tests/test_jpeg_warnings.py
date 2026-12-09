"""libjpeg's "Corrupt JPEG data" lines (issue #695): many damaged pictures give a few log lines,
each with its camera and the count, and other lines still reach the terminal."""

import logging
import os

from lab_os import jpeg_warnings
from lab_os.jpeg_warnings import JpegWarnings

LINE = b"Corrupt JPEG data: 2 extraneous bytes before marker 0xd9\n"


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class DamagedCamera:
    """A capture whose libjpeg writes its line to file 2, as OpenCV's does."""

    def __init__(self, other: bytes = b""):
        self.other = other

    def retrieve(self):
        os.write(2, LINE)
        if self.other:
            os.write(2, self.other)
        return True, "picture"


def test_many_damaged_pictures_give_few_lines(capfd, caplog):
    clock = Clock()
    warnings = JpegWarnings(every_s=300, clock=clock)
    caplog.set_level(logging.WARNING, logger="lab_os.jpeg_warnings")
    for _ in range(500):  # 4 pictures a second for about 2 minutes, from two cameras
        clock.t += 0.25
        assert jpeg_warnings.retrieve(DamagedCamera(), "wrist", warnings) == (True, "picture")
        assert jpeg_warnings.retrieve(DamagedCamera(), "stand", warnings) == (True, "picture")
    lines = [r.getMessage() for r in caplog.records]
    assert len(lines) == 2  # one for each camera, at once
    assert any(line.startswith("camera wrist: 1 picture with JPEG faults") for line in lines)
    assert "extraneous bytes" in lines[0]
    assert "Corrupt JPEG" not in capfd.readouterr().err  # the terminal stays clean
    clock.t += 300  # the next line comes later, with the count since the last one
    jpeg_warnings.retrieve(DamagedCamera(), "wrist", warnings)
    assert caplog.records[-1].getMessage().startswith("camera wrist: 500 pictures with JPEG faults")
    assert "in the last 425 s" in caplog.records[-1].getMessage()
    assert warnings.totals == {"wrist": 501, "stand": 500}


def test_other_lines_still_reach_the_terminal(capfd):
    warnings = JpegWarnings()
    other = b"VIDEOIO ERROR: V4L2: select() timeout.\n"
    jpeg_warnings.retrieve(DamagedCamera(other), "wrist", warnings)
    err = capfd.readouterr().err
    assert "select() timeout" in err and "Corrupt JPEG" not in err
    os.write(2, b"after\n")  # file 2 is the terminal again
    assert capfd.readouterr().err == "after\n"


def test_the_camera_feed_names_the_camera(monkeypatch):
    from lab_os import camera_feed

    seen = []
    monkeypatch.setattr(jpeg_warnings, "retrieve", lambda cap, name: seen.append(name) or (1, 2))
    feed = camera_feed._Feed("/dev/video4", object(), lambda f, w: b"", name="white-wrist")
    assert feed._retrieve() == (1, 2) and seen == ["white-wrist"]
