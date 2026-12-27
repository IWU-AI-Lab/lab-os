"""Safety limits that can be switched off (quick job 2): the per-move limit and the
floor, each on by default, off in the venue file or from Settings; never off on a public venue or
one with `limits_locked: true`. On the fake arm; no hardware."""

import argparse
import asyncio
import math

import pytest

from lab_os import REPO_ROOT, config, settings
from lab_os.robots.fake import FakeArm
from lab_os.speeds import LIMITS
from lab_os.teleop.cli import make_arms
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.tools.robot import AiLimits, Refused, RobotTools
from lab_os.venues import load_venue

FAST = "  deg_per_s: 900   # tests don't wait for real-time motion\n"


@pytest.fixture
def home(tmp_path):
    folder = config.new_place(tmp_path / "home")
    config.use(folder)
    return folder


def write_venue(home, limits: str = "", extra: str = "", name: str = "home") -> None:
    (home / "venues" / f"{name}.yaml").write_text(
        f"name: {name}\nactive_devices: [fake-arm]\nmotion_allowed: true\n"
        f"one_to_one: true\nai_tools:\n  min_z_cm: 1\n{FAST}{extra}"
        + (f"limits:\n{limits}" if limits else "")
    )


async def tools_for(venue):
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState(), speed_scale=1.0)
    task = asyncio.create_task(loop.run())
    return RobotTools(loop, venue, {"ws": None}), task


def tip(tools):
    return tools._where()["gripper_point_cm"]


def loop_args(**kw):
    return argparse.Namespace(
        **({"arm": "fake", "venue": "home", "speed": None, "quiet": True} | kw)
    )


# ---------- the venue file ----------


def test_all_on_by_default(home):
    write_venue(home)
    v = load_venue("home")
    assert v.limits_off == [] and not v.limits_fixed
    assert v.one_to_one and v.floor_cm == 1
    for name in ("lab", "visit-day"):  # the repo's venues: all on
        assert load_venue(name, config.DEFAULT_DIR).limits_off == []


def test_each_can_be_switched_off(home):
    write_venue(home, "  per_move: off\n  floor: off\n")
    v = load_venue("home")
    assert v.limits_off == ["per_move", "floor"]
    assert v.floor_cm == -math.inf


def test_a_venue_with_the_old_speed_keys_starts_and_the_log_says_it_once(home, caplog):
    """Issue #776: the venue has no speed limit any more. An old file must not stop the brain, also
    not with the old speed cap off in a public venue."""
    (home / "venues" / "home.yaml").write_text(
        "name: home\nactive_devices: [fake-arm]\nmotion_allowed: true\npublic: true\n"
        "max_speed_scale: 0.3\none_to_one_max_deg_per_s: 180\nlimits:\n  speed_cap: off\n"
    )
    loop = make_arms(loop_args()).right
    load_venue("home")
    said = [r.getMessage() for r in caplog.records if "not used any more" in r.getMessage()]
    assert len(said) == 1
    for key in ("max_speed_scale", "one_to_one_max_deg_per_s", "limits.speed_cap"):
        assert key in said[0]
    assert loop.speed_scale == 0.5 and loop.set_speed(1.0) == 1.0  # the old cap does nothing
    assert not load_venue("home").one_to_one and load_venue("home").limits_off == []


def test_locked_and_public_venues_refuse(home):
    write_venue(home, "  floor: off\n", "limits_locked: true\n")
    with pytest.raises(config.ConfigError, match="can't be switched off here.*limits.floor"):
        load_venue("home")
    write_venue(home, "  per_move: off\n", "public: true\n")
    with pytest.raises(config.ConfigError, match="limits.per_move is off"):
        load_venue("home")
    # visit-day was locked until 2026-11-18; the builder then asked for no extra restrictions
    assert not load_venue("visit-day", config.DEFAULT_DIR).limits_fixed


def test_unknown_limit_is_an_error(home):
    write_venue(home, "  joints: off\n")
    with pytest.raises(config.ConfigError, match="unknown limit joints"):
        load_venue("home")


# ---------- teleop ----------


def test_teleop_gets_the_limits_and_the_floor(home):
    write_venue(home)
    LIMITS.load("home")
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
    write_venue(home, "  floor: off\n")
    loop = make_arms(loop_args()).right
    assert loop.speed_scale == 0.5 and loop.set_speed(0.9) == 0.9
    assert loop.mapper.config.floor_m == -math.inf
    assert make_arms(loop_args(speed=0.8)).right.speed_scale == 0.8


# ---------- the AI tools ----------


async def test_ai_per_move_limit_on_and_off(home):
    write_venue(home)
    assert AiLimits.from_venue(load_venue("home")).max_move_cm == 10
    write_venue(home, "  per_move: off\n")
    tools, task = await tools_for(load_venue("home"))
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
    write_venue(home)
    tools, task = await tools_for(load_venue("home"))
    try:
        with pytest.raises(Refused, match="below the 1 cm floor"):
            await tools.call("move_to", x_cm=25, y_cm=0, z_cm=0.5)
    finally:
        task.cancel()
    write_venue(home, "  floor: off\n")
    tools, task = await tools_for(load_venue("home"))
    try:
        assert (await tools.arm_status())["per_call"]["min_z_cm"] == "off"
        r = await tools.call("move_to", x_cm=25, y_cm=0, z_cm=0.5)
        assert r["gripper_point_cm"]["z"] < 1
    finally:
        task.cancel()


# ---------- the Settings page ----------


def limit_fields():
    return {f["key"]: f for s in settings.read("home") for f in s["fields"] if f["safety"]}


def test_settings_switch_each_off_and_on(home):
    write_venue(home)
    fields = limit_fields()
    assert set(fields) == {"venue:limits.per_move", "venue:limits.floor"}
    assert all(f["value"] is True and f["locked"] == "" for f in fields.values())
    for key in fields:
        settings.write(key, False, "home")
    assert load_venue("home").limits_off == ["per_move", "floor"]
    assert not any(f["value"] for f in limit_fields().values())
    settings.write("venue:limits.floor", True, "home")
    assert load_venue("home").limits_off == ["per_move"]


def test_settings_refuse_on_a_locked_venue(home):
    write_venue(home, extra="limits_locked: true\n")
    assert all("limits_locked: true" in f["locked"] for f in limit_fields().values())
    with pytest.raises(settings.SettingError, match="can't be switched off here"):
        settings.write("venue:limits.floor", False, "home")
    assert settings.write("venue:limits.floor", True, "home") is True  # on is always fine
    assert load_venue("home").limits_off == []
    write_venue(home, extra="public: true\n")
    with pytest.raises(settings.SettingError, match="public venue"):
        settings.write("venue:limits.per_move", False, "home")


def test_the_page_marks_a_limit_thats_off():
    js = (REPO_ROOT / "src" / "lab_os" / "hub" / "web" / "settings.js").read_text()
    html = (REPO_ROOT / "src" / "lab_os" / "hub" / "web" / "settings.html").read_text()
    assert "limit-off" in js and 'id="limits-off"' in html and ".row.limit-off" in html


def test_the_floor_is_the_same_for_the_ai_tools_and_teleop(monkeypatch):
    """Quick job 3 (2026-11-13: -0.5 cm from so101-white's base, which stands on a plate),
    measured from the table since quick job 28: 1.1 cm; 0.2 cm, then 0.8 cm since 2026-11-24
    (quick job 106: the jaw tips reach 0.6 cm below the gripper point)."""
    monkeypatch.setattr(config, "active_dir", lambda: config.DEFAULT_DIR)
    for name in ("lab", "visit-day"):
        v = load_venue(name, config.DEFAULT_DIR)
        assert v.floor_cm == 0.8 and AiLimits.from_venue(v).min_z_cm == 0.8
    loop = make_arms(loop_args(venue="lab")).right  # the fake arm stands on the table
    assert loop.mapper.config.floor_m == pytest.approx(0.008)
