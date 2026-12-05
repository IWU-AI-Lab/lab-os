"""How long the trained policy runs (issue #452): `trained_policy.duration` in place.yaml (seconds,
0: until Stop), on the Training page's card and the Settings page, and passed to lerobot-rollout.
Also LeRobot's Python warnings in the brain's log, each once. No LeRobot, no arm moves."""

import logging
import shutil
import subprocess
import sys

import pytest
from test_hub_server import SRC
from test_lerobot_teleop import wait_for, world
from test_trained_policy import check, checkpoint, place

from lab_os import lerobot_teleop as lt
from lab_os import settings
from lab_os import trained_policy as tp


@pytest.fixture(autouse=True)
def lelab_not_running(monkeypatch):
    monkeypatch.setattr(lt, "_answers", lambda port: False)


def test_the_duration_comes_from_the_place():
    assert tp.duration({}) == tp.DEFAULT_DURATION_S == 60  # it stops by itself
    assert tp.duration({"trained_policy": {"duration": 30}}) == 30
    assert tp.duration({"trained_policy": {"duration": 0}}) == 0  # until Stop
    assert tp.duration({"trained_policy": {"duration": -5}}) == 0
    assert tp.duration({"trained_policy": {"duration": "soon"}}) == 60


def test_the_rollout_gets_the_duration(tmp_path):
    p = place(checkpoint(tmp_path)) | {}
    p["trained_policy"]["duration"] = 30
    _, plan = check(tmp_path, place=p)
    assert plan.duration_s == 30
    copy = lt.copy_calibration(plan)
    try:
        argv = tp.command(plan, copy)
        assert "--duration=30" in argv and "--duration=0" not in argv
    finally:
        shutil.rmtree(copy)


def test_the_card_and_the_settings_page_change_it():
    f = settings.find("place:trained_policy.duration")
    assert (f.kind, f.default, f.min, f.unit) == ("number", 60, 0, "s")
    page = (SRC / "plugins" / "so101" / "web" / "training.html").read_text()
    assert 'id="tp-duration"' in page and '"place:trained_policy.duration"' in page
    assert "if (!(await saveDuration())) return;" in page  # saved before the start
    api = (SRC / "plugins" / "so101" / "training.py").read_text()
    assert '"duration_s": trained_policy.duration()' in api


WARNING_LINES = """
import sys
print("INFO 2026-12-01 14:00:00 base.py:52 Base strategy control loop started", flush=True)
for hz in (12.5, 11.0, 9.8):
    print(f"WARNING 2026-12-01 14:00:0{int(hz)} base.py:75 Record loop is running slower ({hz} Hz)"
          " than the target FPS (30 Hz).", flush=True)
print("/x/torch/nn.py:12: UserWarning: something is old", flush=True)
print("2026-12-01T14:00:01Z WARN rerun: a Rerun warning", flush=True)
print("an ordinary line", flush=True)
"""


def test_python_warnings_go_to_the_brains_log_once(tmp_path, caplog):
    script = tmp_path / "warns.py"
    script.write_text(WARNING_LINES)
    runner = lt.Runner(
        popen=lambda argv, **kw: subprocess.Popen([sys.executable, str(script)], **kw)
    )
    _, plan = lt.check(**world(tmp_path))
    with caplog.at_level(logging.INFO, logger=lt.log.name):
        runner.start(plan)
        assert wait_for(lambda: runner.said, s=5.0)
    said = [r.getMessage() for r in caplog.records]
    slower = [m for m in said if "Record loop is running slower" in m]
    assert len(slower) == 2  # the first one, then the count at the end
    assert "3 times in all" in slower[1]
    assert any("UserWarning: something is old" in m for m in said)
    assert any("a Rerun warning" in m for m in said)
    assert not any("an ordinary line" in m for m in said)
