"""Safety limits that can be switched off (quick job 2): the per-move limit and the
floor, each on by default, off in place.yaml or from Settings; never off with
`limits_locked: true`. On the fake arm; no hardware."""

import argparse
import asyncio
import math

import pytest

from lab_os import REPO_ROOT, config, settings
from lab_os.motion_rules import load_rules
from lab_os.robots.fake import FakeArm
from lab_os.speeds import LIMITS
from lab_os.teleop.cli import make_arms
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.tools.robot import AiLimits, Refused, RobotTools

FAST = "  deg_per_s: 900   # tests don't wait for real-time motion\n"


@pytest.fixture
def home(tmp_path):
    folder = config.new_place(tmp_path / "home")
    config.use(folder)
    return folder


def write_rules(home, limits: str = "", extra: str = "") -> None:
    (home / "place.yaml").write_text(
        "name: Home\nactive_devices: [fake-arm]\nmotion_allowed: true\n"
        f"one_to_one: true\nai_tools:\n  min_z_cm: 1\n{FAST}{extra}"
        + (f"limits:\n{limits}" if limits else "")
    )


async def tools_for(rules):
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState(), speed_scale=1.0)
    task = asyncio.create_task(loop.run())
    return RobotTools(loop, rules, {"ws": None}), task


def tip(tools):
    return tools._where()["gripper_point_cm"]


def loop_args(**kw):
    return argparse.Namespace(**({"arm": "fake", "venue": None, "speed": None, "quiet": True} | kw))


# ---------- place.yaml ----------


def test_all_on_by_default(home):
    write_rules(home)
    v = load_rules()
    assert v.limits_off == [] and not v.limits_locked
    assert v.one_to_one and v.floor_cm == 1


def test_the_lab_has_all_on_and_not_locked():
    lab = load_rules()
    assert lab.limits_off == [] and not lab.limits_locked


def test_each_can_be_switched_off(home):
    write_rules(home, "  per_move: off\n  floor: off\n")
    v = load_rules()
    assert v.limits_off == ["per_move", "floor"]
    assert v.floor_cm == -math.inf


def test_locked_limits_can_not_be_off(home):
    write_rules(home, "  floor: off\n", "limits_locked: true\n")
    with pytest.raises(config.ConfigError, match="can't be switched off here.*limits.floor"):
        load_rules()
    write_rules(home, "  per_move: off\n", "limits_locked: true\n")
    with pytest.raises(config.ConfigError, match="limits.per_move is off"):
        load_rules()


def test_unknown_limit_is_an_error(home):
    write_rules(home, "  joints: off\n")
    with pytest.raises(config.ConfigError, match="unknown limit joints"):
        load_rules()


# ---------- teleop ----------


def test_teleop_gets_the_limits_and_the_floor(home):
    write_rules(home)
    LIMITS.load()
    LIMITS.set_max("fake-arm", 0.3)
    LIMITS.__init__()  # the next start of the brain
    loop = make_arms(loop_args()).right
    assert loop.limit == 0.3 and loop.speed_scale == 0.3
    assert loop.follow_deg_per_s == 180 and loop.one_to_one
    assert loop.mapper.config.floor_m == 0.01
    assert loop.set_speed(0.9) == 0.3
    assert make_arms(loop_args(speed=0.8)).right.speed_scale == 0.3  # --speed: up to the limit
    assert make_arms(loop_args(speed=0.2)).right.speed_scale == 0.2


def test_teleop_with_the_floor_off(home):
    write_rules(home, "  floor: off\n")
    loop = make_arms(loop_args()).right
    assert loop.speed_scale == 0.5 and loop.set_speed(0.9) == 0.9
    assert loop.mapper.config.floor_m == -math.inf
    assert make_arms(loop_args(speed=0.8)).right.speed_scale == 0.8


# ---------- the AI tools ----------


async def test_ai_per_move_limit_on_and_off(home):
    write_rules(home)
    assert AiLimits.from_rules(load_rules()).max_move_cm == 10
    write_rules(home, "  per_move: off\n")
    tools, task = await tools_for(load_rules())
    try:
        assert (await tools.arm_status())["per_call"]["max_move_cm"] == "off"
        start = tip(tools)
        r = await tools.call("move_to", x_cm=start["x"], y_cm=start["y"] + 20, z_cm=start["z"])
        assert math.dist(start.values(), r["gripper_point_cm"].values()) > 19
        assert r["clipped"] == []
        j0 = tools.arm.read_joints()["shoulder_pan"]
        r = await tools.call("move_joints", joints={"shoulder_pan": 50}, relative=True)
        assert math.isclose(tools.arm.read_joints()["shoulder_pan"] - j0, 50, abs_tol=1e-6)
    finally:
        task.cancel()


async def test_ai_floor_on_and_off(home):
    write_rules(home)
    tools, task = await tools_for(load_rules())
    try:
        with pytest.raises(Refused, match="below the 1 cm floor"):
            await tools.call("move_to", x_cm=25, y_cm=0, z_cm=0.5)
    finally:
        task.cancel()
    write_rules(home, "  floor: off\n")
    tools, task = await tools_for(load_rules())
    try:
        assert (await tools.arm_status())["per_call"]["min_z_cm"] == "off"
        r = await tools.call("move_to", x_cm=25, y_cm=0, z_cm=0.5)
        assert r["gripper_point_cm"]["z"] < 1
    finally:
        task.cancel()


# ---------- the Settings page ----------


def limit_fields():
    return {f["key"]: f for s in settings.read() for f in s["fields"] if f["safety"]}


def test_settings_switch_each_off_and_on(home):
    write_rules(home)
    fields = limit_fields()
    assert set(fields) == {"place:limits.per_move", "place:limits.floor"}
    assert all(f["value"] is True and f["locked"] == "" for f in fields.values())
    for key in fields:
        settings.write(key, False)
    assert load_rules().limits_off == ["per_move", "floor"]
    assert not any(f["value"] for f in limit_fields().values())
    settings.write("place:limits.floor", True)
    assert load_rules().limits_off == ["per_move"]


def test_settings_refuse_while_the_limits_are_locked(home):
    write_rules(home, extra="limits_locked: true\n")
    assert all("limits_locked: true" in f["locked"] for f in limit_fields().values())
    with pytest.raises(settings.SettingError, match="can't be switched off here"):
        settings.write("place:limits.floor", False)
    assert settings.write("place:limits.floor", True) is True  # on is always fine
    assert load_rules().limits_off == []
    with pytest.raises(settings.SettingError, match="limits_locked: true"):
        settings.write("place:limits.per_move", False)


def test_the_page_marks_a_limit_thats_off():
    js = (REPO_ROOT / "src" / "lab_os" / "hub" / "web" / "settings.js").read_text()
    html = (REPO_ROOT / "src" / "lab_os" / "hub" / "web" / "settings.html").read_text()
    assert "limit-off" in js and 'id="limits-off"' in html and ".row.limit-off" in html


def test_the_floor_is_the_same_for_the_ai_tools_and_teleop(monkeypatch):
    """Quick job 3 (2026-11-13: -0.5 cm from so101-white's base, which stands on a plate),
    measured from the table since quick job 28: 1.1 cm; 0.2 cm, then 0.8 cm since 2026-11-24
    (quick job 106: the jaw tips reach 0.6 cm below the gripper point)."""
    monkeypatch.setattr(config, "active_dir", lambda: config.DEFAULT_DIR)
    v = load_rules()
    assert v.floor_cm == 0.8 and AiLimits.from_rules(v).min_z_cm == 0.8
    loop = make_arms(loop_args()).right  # the fake arm stands on the table
    assert loop.mapper.config.floor_m == pytest.approx(0.008)
