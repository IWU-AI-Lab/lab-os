"""Issue #657: the Raspbot calibrates itself, turns by degrees and drives by centimetres. On the
fake Raspbot in its room (tests/raspbot_room.py): wheels that are not equal, a late start, a roll
after the stop, noise, and a late camera picture."""

import asyncio
import io
import math

import numpy as np
import pytest
from PIL import Image
from raspbot_room import Car, play
from robots_of import the_car
from test_hub_server import make_app

from lab_os import config
from lab_os.hub.server import ROBOT_TOOLS
from lab_os.plugins.raspbot import calibrate, calibration, sight
from lab_os.plugins.raspbot.calibrate import NO_DISTANCE, NO_SIGHT, Calibrator, correct
from lab_os.plugins.raspbot.calibration import (
    KIND,
    Calibration,
    Level,
    Spread,
    Straight,
    wheel_factors,
)
from lab_os.plugins.raspbot.driver import CALIBRATES, FakeRaspbot, RaspbotDesk
from lab_os.plugins.raspbot.moves import Move
from lab_os.plugins.raspbot.steer import BACK_S, SURE_S, Steering
from lab_os.plugins.raspbot.tools import RaspbotTools, Refused
from lab_os.plugins.raspbot.world import RoomRaspbot
from lab_os.speeds import LIMITS
from lab_os.teleop import server as teleop
from lab_os.tools.calllog import CallLog


def known() -> Calibration:
    """What a calibration finds for the fake Raspbot (the room's own numbers)."""
    rates = {"turn": (15.4, 72.3), "drive": (9.0, 29.5), "side": (7.0, 23.3)}
    levels = {}
    for direction, kind in KIND.items():
        levels[direction] = [
            Level(speed, Spread(rate), Spread(0.11), Spread(rate * 0.06))
            for speed, rate in zip((0.2, 0.5), rates[kind], strict=True)
        ]
    return Calibration(
        date="2026-12-08 10:00",
        focal=0.9,
        turn_factor=0.97,
        delay_s=Spread(0.24),
        lowest=dict.fromkeys(KIND, 0.2),
        wheels=(0.985, 1.016, 1.016, 0.985),
        straight=[Straight(0.2, -0.008), Straight(0.5, -0.02)],  # its left wheels are stronger
        straight_date="2026-12-08 10:00",
        drive_turn=160.0,
        levels=levels,
    )


def tools_for(car: Car) -> RaspbotTools:
    async def snapshot() -> bytes:
        return car.room.picture()

    tools = RaspbotTools(car.desk, snapshot, CallLog(), lambda: car.allowed, car.bot.pictures)
    tools.mover.compute = car.mover.compute
    return tools


async def until(check, timeout: float = 10.0) -> None:
    async with asyncio.timeout(timeout):
        while not check():
            await asyncio.sleep(0.01)


# ---- the pictures ----


def test_a_fast_turn_is_followed_from_picture_to_picture(monkeypatch):
    """raspbot1, lab step RB.36: blurred pictures match the one before, not the key picture."""

    def fit(a, b, _focal):
        turn = b.xy - a.xy
        return sight.Fit(turn_deg=turn, corners=40) if abs(turn) <= 13 else None

    monkeypatch.setattr(sight, "fit_turn", fit)
    monkeypatch.setitem(sight.FITS, "turn", fit)
    track = sight.Track("turn")
    for n, heading in enumerate((0, 5, 12, 22, 32, 45, 57, 57)):
        assert track.add(sight.View(heading, range(40)), n * 0.1)
    assert [s[1] for s in track.samples] == [0, 5, 12, 22, 32, 45, 57, 57]
    assert not track.add(sight.View(90, range(40)), 0.8)  # too far from each picture
    assert track.samples[-1][1] == 57


def test_the_pictures_say_how_the_car_moved(monkeypatch):
    async def scene():
        async with Car() as car:
            room = car.room

            def at(x=0.0, y=0.0, turn=0.0, pan=0.0) -> sight.View:
                room.past = [(room.now, x, y, turn, pan, 0.0)]
                return sight.view(room.picture())

            first = at()
            for pan in (-20, 10, 20):  # the camera alone turns (its left is positive)
                assert sight.fit_turn(first, at(pan=-pan), 0.9).turn_deg == pytest.approx(
                    pan, abs=0.4
                )
                assert sight.find_focal(first, at(pan=-pan), pan) == pytest.approx(0.9, abs=0.01)
            for y, turn in ((20, 0), (30, 4), (-30, -3)):  # the turn during a drive
                fit = sight.fit_ahead(first, at(y=y, turn=turn), 0.9)
                assert fit.turn_deg == pytest.approx(turn, abs=0.7)
            for x, turn in ((20, 0), (-30, 4), (45, 2)):  # sideways, and a turn during it
                fit = sight.fit_side(first, at(x=x, turn=turn), 0.9)
                assert fit.turn_deg == pytest.approx(turn, abs=0.9)
                assert fit.side * 153 == pytest.approx(x, abs=3)
            room.plain = True
            assert sight.fit_turn(first, at(), 0.9) is None  # an empty wall
            assert sight.view(b"").desc is None

    play(monkeypatch, scene)


def test_the_direction_of_a_place_in_the_picture():
    edge = math.degrees(math.atan(0.5 / 0.9))
    assert sight.direction_deg(0.5, 0, 0.9, 0, 0) == pytest.approx(edge)
    assert sight.direction_deg(0, 0, 0.9, 30, 0) == pytest.approx(-30)  # the camera looks left
    assert sight.direction_deg(0.5, 0, 0.9, 30, 0) == pytest.approx(edge - 30)
    assert sight.direction_deg(0.3, 0.2, 0.9, 0, 20) < sight.direction_deg(0.3, 0, 0.9, 0, 0)


# ---- the calibration ----


def test_the_calibration_finds_the_cars_numbers(monkeypatch):
    monkeypatch.setattr(sight, "FEATURES", 350)  # less work: the numbers stay good

    async def scene():
        async with Car(seed=2) as car:
            room, desk = car.room, car.desk
            desk.set_speed(0.4)
            assert await car.calibrate() == "The calibration is complete."
            cal = desk.calibration
            assert cal.measured and desk.speed == 0.4 and desk.reserved is None
            assert desk.person_limit is None
            # the room's own numbers
            assert cal.focal == pytest.approx(room.focal, abs=0.02) and cal.width_deg.count >= 5
            assert cal.delay_s.mean == pytest.approx(room.camera_s, abs=0.06)
            left, right = sum(room.gains[:2]) / 2, sum(room.gains[2:]) / 2  # 0.985 and 0.945
            assert [s.speed for s in cal.straight][-1] == 0.5 and len(cal.straight) == 3
            for s in cal.straight:  # the right wheels have the full speed, the left ones less
                real = s.speed * right / left - s.speed
                assert s.gap == pytest.approx(real, abs=0.012) and abs(s.rest) < 6
            assert cal.straight_date
            # sideways: the front left and rear right wheels against the others
            (fl, rl, fr, rr), (a, b, c, d) = cal.wheels, room.gains
            assert abs(fl * a - rl * b - fr * c + rr * d) < 0.06
            for direction, kind in KIND.items():
                assert len(cal.levels[direction]) == 3 and cal.top(direction) == 0.5
                for level in cal.levels[direction]:
                    assert level.rate.count >= 5 and level.roll.count >= 5
                    # a turn uses 0.6 of the speed; sideways, the strongest factor is the full speed
                    part = {"turn": 0.6, "drive": 0.98, "side": 1 / max(cal.wheels)}[kind]
                    power = level.speed * part * 0.965 - room.dead
                    real = power * room.cm_s
                    if kind == "turn":
                        real = math.degrees(real / room.arm_cm)
                    elif kind == "side":
                        real *= room.slip
                    if level.speed > 0.3:
                        assert level.rate.mean == pytest.approx(real, rel=0.08), direction
            assert min(cal.lowest.values()) >= 0.15 and max(cal.lowest.values()) <= 0.25
            assert cal.circle_deg.count == 5 and 360 < cal.circle_deg.mean < 385
            # plain words, for the panel
            words = "\n".join(cal.words())
            assert "Turn 90° left: " in words and "Drive 50 cm back: " in words
            assert (
                "Lowest speed for the AI: a turn" in words
                and "Sideways: the AI can use it" in words
            )
            for name, (low, high) in cal.tests.items():
                target = 90 if "90" in name else 50 if "50" in name else 30
                assert target * 0.9 <= low <= high <= target * 1.1, name
            assert car.calibrator.status()["date"] == cal.date
            # kept for this car, and only for it
            assert calibration.load(car.bot.name) == cal
            assert not calibration.load("raspbot2").measured
            assert RaspbotDesk(RoomRaspbot(room=room)).calibration == cal
            assert (config.local_dir() / calibration.FILE).exists()

    play(monkeypatch, scene)


def test_a_car_that_needs_more_speed_says_which_max_speed(monkeypatch):
    async def scene():
        async with Car(dead=0.35) as car:
            said = await car.calibrate()
            assert "does not turn reliably at 50 %" in said and "Max Speed of about 65 %" in said
            assert car.desk.limit == 0.5 and not car.desk.calibration.measured
            sent = [max(abs(w) for w in c[1:]) for c in car.bot.sent if c[0] == "drive"]
            assert max(sent) <= 0.5

    play(monkeypatch, scene)


def test_a_calibration_that_cannot_start_well_says_why(monkeypatch):
    async def scene():
        async with Car(plain=True) as car:
            assert NO_SIGHT in await car.calibrate()
        async with Car(wall_cm=60) as car:
            assert "sees something at 60 cm" in await car.calibrate()
            assert not any(c[0] == "drive" for c in car.bot.sent)
            car.allowed = False
            assert car.calibrator.start(object()) == "Robots May Move is off (Settings → Robots)."
            car.allowed = True
            await car.desk.press(object(), "back")
            assert car.calibrator.start(object()) == "Another page has control."

    play(monkeypatch, scene)


@pytest.mark.parametrize(("misses", "who"), [(1, "the car"), (1, "the brain"), (99, "the car")])
def test_a_missing_distance_stops_the_drive_and_not_the_calibration(monkeypatch, misses, who):
    """raspbot1, lab step RB.36: one missing reading ended a calibration after 6 minutes."""

    async def scene():
        async with Car() as car:
            bot, drive, missed, gone = car.bot, car.bot.drive, [], []
            real = RoomRaspbot.fresh_distance_mm.fget

            def distance(self):
                late = gone and asyncio.get_running_loop().time() < gone[0]
                return None if late else real(self)

            monkeypatch.setattr(RoomRaspbot, "fresh_distance_mm", property(distance))

            async def miss(wheels, **how):
                await drive(wheels, **how)
                if bot._forward and bot._ai and not bot.drive_stop and len(missed) < misses:
                    missed.append(1)
                    if who == "the car":
                        bot._end("sensor_unavailable")  # as its program does
                    else:
                        gone.append(asyncio.get_running_loop().time() + 0.4)

            bot.drive = miss
            said = await car.calibrate()
            if misses == 1:
                assert said == "The calibration is complete."
            else:
                assert NO_DISTANCE in said and len(missed) == 3
            assert len(missed) == min(misses, 3) and not car.desk.moving

    play(monkeypatch, scene)


@pytest.mark.parametrize("times", [1, 99])
def test_a_late_brain_stops_the_move_and_not_the_calibration(monkeypatch, times):
    """raspbot1, lab step RB.36: the brain's computer was busy, and the car stopped as it must."""

    async def scene():
        async with Car() as car:
            desk, press, late = car.desk, car.desk.press, []

            async def slow(page, direction, **how):
                if desk.driver is page and desk.moving and len(late) < times:
                    late.append(direction)
                    await asyncio.sleep(desk.INPUT_TIMEOUT_S + 0.3)
                return await press(page, direction, **how)

            desk.press = slow
            said = await car.calibrate()
            if times == 1:
                assert said == "The calibration is complete."
            else:
                assert calibrate.TOO_LATE in said and len(late) == 3
            assert not desk.moving

    play(monkeypatch, scene)


@pytest.mark.parametrize("step", ["_straight_sideways", "_side_levels"])
def test_a_problem_sideways_keeps_the_turns_and_drives(monkeypatch, step):
    """raspbot1, lab step RB.36: a box in front of the car in the last steps lost 14 minutes."""

    async def scene():
        async with Car() as car:

            async def box(_low):
                car.calibrator.cal.wheels = (9.0,) * 4  # what a later step changes is not kept
                raise calibrate.Ended("Something is 20 cm in front of the car.")

            setattr(car.calibrator, step, box)
            said = await car.calibrate()
            assert said == f"Something is 20 cm in front of the car. {calibrate.KEEPS_NEW}"
            cal = car.desk.calibration
            assert cal.measured and not cal.sideways and max(cal.wheels) < 1.4
            assert set(cal.levels) == {"left", "right", "forward", "back"} and len(cal.tests) == 4
            assert calibration.load(car.bot.name) == cal

    play(monkeypatch, scene)


def test_a_car_that_turns_during_a_drive_sideways_does_not_do_it(monkeypatch):
    async def scene():
        monkeypatch.setattr(calibrate, "SIDE_DEG_S", -1.0)  # each car turns too much
        monkeypatch.setattr(calibrate, "STRAIGHT_DEG_S", -1.0)
        async with Car() as car:
            assert await car.calibrate() == "The calibration is complete."
            cal = car.desk.calibration
            assert "a second during it" in cal.no_side and not cal.sideways
            assert car.calibrator.trim[1:] == [0.0, 0.0] and len(cal.tests) == 4

    play(monkeypatch, scene)


@pytest.mark.parametrize("how", ["STOP", "the slider", "the page", "Robots May Move", "Max Speed"])
def test_a_calibration_ends_and_keeps_the_old_numbers(monkeypatch, how):
    async def scene():
        async with Car() as car:
            desk, page = car.desk, object()
            desk.calibration = old = known()
            assert car.calibrator.start(page) == ""
            assert desk.status(page)["control"] == "other"
            await until(lambda: desk.moving, 60)
            # nobody else drives or looks while it runs
            assert await desk.press(object(), "back") == CALIBRATES
            assert await desk.look(object(), 10, 0) == CALIBRATES
            out = await tools_for(car).call("turn", direction="left", degrees=5)
            assert out["result"] == "refused" and out["message"] == CALIBRATES
            await until(lambda: desk.moving, 60)
            if how == "STOP":
                await desk.stop("a page")
                assert car.bot.last == ("stop",)
            elif how == "the slider":
                desk.set_speed(0.1)
            elif how == "the page":
                await car.calibrator.end(object())  # another page closed: it goes on
                assert car.calibrator.running
                await car.calibrator.end(page, "The page that started it closed.")
                assert not car.calibrator.running
            elif how == "Robots May Move":
                car.allowed = False
            else:
                LIMITS.set_max(desk.name, 0.4)
            if how == "STOP":
                await until(lambda: not car.calibrator.running, 5)
            await until(lambda: not car.calibrator.running, 10)
            said = car.calibrator.message
            words = {
                "STOP": "STOP ended the calibration",
                "the slider": "moved the Speed slider",
                "the page": "The page that started it closed",
                "Robots May Move": "Robots May Move is off",
                "Max Speed": "The speed limit changed",
            }
            assert words[how] in said and "keeps the numbers" in said
            assert desk.calibration is old and desk.reserved is None and desk.driver is None
            assert car.bot.last == ("stop",)
            if how == "the slider":
                assert desk.speed == 0.1 and desk.person_limit == 0.1  # the person's value stays
            sent = len(car.bot.sent)
            await asyncio.sleep(3)
            assert len(car.bot.sent) == sent

    play(monkeypatch, scene)


def test_the_wheels_factors():
    assert wheel_factors(0, 0, 0) == (1, 1, 1, 1)
    fl, rl, fr, rr = wheel_factors(0.05, 0, 0)  # the left wheels are stronger
    assert fl == rl < 1 < fr == rr
    assert correct([(0.0, 5.0)], 100) == pytest.approx(0.05)
    assert correct([(0.0, 5.0)], 10) == pytest.approx(0.1)  # never a big step at once
    assert correct([(0.0, 5.0), (0.05, -5.0)], 100) == pytest.approx(0.025)  # the car says it


def test_the_numbers_between_and_past_the_measured_speeds():
    cal = known()
    assert cal.at("left", 0.35).rate == pytest.approx((15.4 + 72.3) / 2)
    assert cal.at("left", 0.5).measured and not cal.at("left", 0.6).measured
    assert cal.at("left", 0.6).rate > 72.3
    none = Calibration()
    assert not none.measured and not none.at("forward", 0.5).measured and not none.words()
    for broken in ("raspbot1: 5", "raspbot1: {date: x}", "{", "5"):
        path = config.local_dir() / calibration.FILE
        path.write_text(broken)
        assert not calibration.load("raspbot1").measured


def test_the_factors_never_make_a_wheel_faster_than_max_speed():
    async def drive():
        desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
        desk.calibration = known()
        for direction in ("forward", "strafe-left", "right"):
            page = object()
            assert await desk.press(page, direction, steer=0.3) == ""
            assert max(abs(w) for w in desk.bot.last[1:]) <= 0.5
            await desk.release(page)

    asyncio.run(drive())


RASPBOT1 = {  # raspbot1's calibration of 2026-12-08 18:24, from before issue #705
    "date": "2026-12-08 18:24",
    "focal": 1.0384,
    "width_deg": None,
    "circle_deg": None,
    "turn_factor": 1.0483,
    "delay_s": {"mean": 0.4737, "spread": 0.0338, "count": 5},
    "lowest": {"right": 0.1, "left": 0.1, "back": 0.1, "forward": 0.1},
    "wheels": [1.199, 1.199, 0.858, 0.858],
    "levels": {
        direction: [
            {
                "speed": speed,
                "rate": {"mean": mean, "spread": spread, "count": 5},
                "start_s": {"mean": 0.2, "spread": 0.02, "count": 5},
                "roll": {"mean": 3.0, "spread": 0.5, "count": 5},
            }
            for speed, mean, spread in zip((0.1, 0.22, 0.35), means, spreads, strict=True)
        ]
        for direction, means, spreads in (
            ("left", (76.3, 116.3, 147.0), (15.9, 4.4, 1.4)),
            ("right", (57.1, 111.8, 141.1), (12.7, 1.7, 1.7)),
            ("forward", (21.8, 30.4, 37.5), (10.4, 0.4, 1.1)),
            ("back", (21.5, 28.9, 37.6), (4.9, 5.4, 1.1)),
        )
    },
    "no_side": "The car turns by 9° a second during it.",
    "tests": {},
    "notes": [],
}


async def wheels_of(desk: RaspbotDesk, direction: str, speed: float, **how) -> tuple[float, float]:
    """The power of the left and the right wheels."""
    page = object()
    desk.set_speed(speed)
    assert await desk.press(page, direction, **how) == ""
    fl, rl, fr, rr = desk.bot.last[1:]
    await desk.release(page)
    assert fl == rl and fr == rr
    return fl, fr


async def test_an_older_calibration_drives_straighter_at_each_speed():
    """Issue #705: raspbot1's left motors need the same extra power at each speed."""
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    desk.calibration = cal = calibration.parse(RASPBOT1)
    assert cal.straight == [Straight(0.22, pytest.approx(0.075, abs=0.001))]
    assert cal.wheels == (1, 1, 1, 1) and "an estimate from one speed" in "\n".join(cal.words())
    for speed in (0.2, 0.35, 0.5):
        # the car turned to the left: the right wheels get less power, and no wheel gets more
        left, right = await wheels_of(desk, "forward", speed)
        assert left == speed and right == pytest.approx(speed - 0.075, abs=0.002)
        left, right = await wheels_of(desk, "back", speed)
        assert left == -speed and right == pytest.approx(-speed + 0.075, abs=0.002)
        left, right = await wheels_of(desk, "right", speed)
        assert left == -right == pytest.approx(0.6 * speed, abs=0.001)
    left, right = await wheels_of(desk, "forward", 0.1)  # the right wheels must still turn
    assert (left, right) == (0.1, 0.05)
    calibration.save("raspbot1", cal)
    assert calibration.load("raspbot1") == cal


async def test_to_steer_one_side_gets_less_power():
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    for gap in (0.0, 0.05, -0.05):
        desk.calibration = Calibration(date="x", straight=[Straight(0.4, gap)])
        for direction, sign in (("forward", 1), ("back", -1)):
            even = await wheels_of(desk, direction, 0.4)
            for steer in (0.1, -0.1):  # right is positive: the left wheels go on more
                left, right = await wheels_of(desk, direction, 0.4, steer=steer)
                assert (left - right) - (even[0] - even[1]) == pytest.approx(steer, abs=0.002)
                assert max(abs(left), abs(right)) == 0.4 and left * sign > 0 and right * sign > 0
            low, high = desk.steer_room(direction, desk.speed)
            assert low < -0.2 and high > 0.2
            for steer in (low, high):
                left, right = await wheels_of(desk, direction, 0.4, steer=steer)
                assert min(abs(left), abs(right)) == pytest.approx(0.1, abs=0.002)


async def test_a_sharp_curve_back_never_looks_like_a_drive_forward():
    desk = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    desk.calibration = calibration.parse(RASPBOT1)
    for turn in (-1.0, -0.5, 0.5, 1.0):
        for forward in (-0.05, -0.2, -1.0):
            page = object()
            await desk.press(page, "stick", (forward, turn))
            assert sum(desk.bot.last[1:]) < 0
            await desk.release(page)


def test_the_gap_between_and_past_the_measured_speeds():
    cal = Calibration(straight=[Straight(0.2, 0.06), Straight(0.4, 0.1)])
    assert cal.gap(0.3) == pytest.approx(0.08)
    assert cal.gap(0.2) == pytest.approx(0.06) and cal.gap(0.9) == pytest.approx(0.1)
    assert cal.gap(0.1) == pytest.approx(0.05) and cal.gap(0) == 0  # at most half of the power
    assert Calibration().gap(0.5) == 0


def test_the_next_gap_has_the_right_sign():
    """The numbers of raspbot1's three tries on 2026-12-08, at 22 %."""
    left = Calibrator._next_gap(0.22, [(0.0, -7.5)], 236.0)  # it turns to the left
    assert 0 < left < 0.05  # the left wheels get more than the right ones
    assert Calibrator._next_gap(0.22, [(0.0, 7.5)], 236.0) == -left
    tries = [(0.0, -7.5), (0.0273, -4.9), (0.0626, -1.4)]
    assert Calibrator._next_gap(0.22, tries, 236.0) == pytest.approx(0.077, abs=0.003)


def test_the_ai_does_not_use_a_speed_that_is_not_reliable(monkeypatch):
    cal = calibration.parse(RASPBOT1)
    for direction in ("left", "right", "forward", "back"):
        assert cal.lowest[direction] == 0.1 and cal.reliable(direction) == 0.22
    assert known().reliable("left") == 0.2 and Calibration().reliable("left") == 0

    async def scene():
        async with Car() as car:
            car.desk.calibration = cal
            tools = tools_for(car)
            assert set((await tools.call("status"))["lowest_speed_pct"].values()) == {22}
            for tool, args in (
                ("turn", {"direction": "left", "degrees": 20}),
                ("drive", {"direction": "forward", "cm": 10}),
                ("approach", {}),
            ):
                out = await tools.call(tool, speed_pct=10, **args)
                assert out["result"] == "refused" and "speed_pct 22 or more" in out["message"]
            assert not car.bot.sent

    play(monkeypatch, scene)


def test_the_factors_do_not_make_a_turn_look_like_a_drive_forward(monkeypatch):
    """The program on the car stops each drive with a forward part at 20 cm. Near an object, the
    car must still turn away and go sideways, also with a calibration."""

    async def scene():
        async with Car(wall_cm=18) as car:
            car.desk.calibration = known()
            tools = tools_for(car)
            for direction in ("left", "right"):
                out = await tools.call("turn", direction=direction, degrees=20, speed_pct=40)
                assert out["result"] == "done", out
            for direction in ("sideways left", "sideways right"):
                out = await tools.call("drive", direction=direction, cm=8, speed_pct=40)
                assert out["result"] == "done", out

    play(monkeypatch, scene)


# ---- the AI's exact moves ----


def test_a_turn_and_a_drive_are_close_to_the_target(monkeypatch):
    async def scene():
        async with Car(seed=3) as car:
            car.desk.calibration = known()
            tools, room = tools_for(car), car.room
            for direction, sign in (("right", 1), ("left", -1)):
                for speed in (30, 50):
                    before = room.turn
                    out = await tools.call("turn", direction=direction, degrees=90, speed_pct=speed)
                    real = (room.turn - before) * sign
                    assert real == pytest.approx(90, abs=5)
                    assert out["turned_deg"] == pytest.approx(real, abs=3)
                    assert out["result"] == "done" and out["how"] == "measured"
                    await tools.call("turn", direction="left" if sign > 0 else "right", degrees=90)
            room.turn = 0.0
            for direction, sign in (("forward", 1), ("back", -1)) * 2:
                before = room.y
                out = await tools.call("drive", direction=direction, cm=50, speed_pct=40)
                real = (room.y - before) * sign
                assert real == pytest.approx(50, abs=3)
                assert out["driven_cm"] == pytest.approx(real, abs=2) and out["how"] == "measured"
                assert "°" in out["drift"] and out["distance_mm"] == pytest.approx(
                    1500 - room.y * 10, abs=40
                )
                assert abs(room.turn) < 6
            for direction, sign in (("sideways right", 1), ("sideways left", -1)):
                before = room.x
                out = await tools.call("drive", direction=direction, cm=30, speed_pct=40)
                assert (room.x - before) * sign == pytest.approx(30, abs=4)
                assert out["driven_cm"] == pytest.approx(30, abs=4) and "forward_cm" in out

    play(monkeypatch, scene)


def test_the_camera_holds_the_direction_without_a_calibration(monkeypatch):
    """Wheels that are far from equal: the car would turn about 15° on the way."""

    async def scene():
        async with Car(gains=(1, 1, 0.92, 0.92), noise=0) as car:
            free = await car.mover.run("forward", 0, target=60, speed=0.4, hold=False)
            turned = car.room.turn
            car.room.x = car.room.y = car.room.turn = 0.0
            await asyncio.sleep(1)
            held = await car.mover.run("forward", 0, target=60, speed=0.4)
            assert turned > 12 and abs(car.room.turn) < turned / 2
            assert free.turned_deg == pytest.approx(turned, rel=0.3)
            assert abs(held.turned_deg) < turned / 2
            out = await tools_for(car).call("turn", direction="left", degrees=30)
            assert out["how"].startswith("estimate: the car has no calibration")

    play(monkeypatch, scene)


def weak_left(car: Car) -> None:
    """As raspbot1: the left wheels need more power before they turn, the same at each speed."""
    car.room.gains, car.room.noise = np.ones(4), 0.0
    car.room.dead = np.array([0.10, 0.10, 0.04, 0.04])


def test_straight_only_measures_the_gap_and_keeps_the_other_numbers(monkeypatch):
    async def scene():
        async with Car() as car:
            weak_left(car)
            desk, clock = car.desk, asyncio.get_running_loop().time
            assert car.calibrator.start(object(), True) == calibrate.NO_CALIBRATION
            desk.calibration = old = known()
            started = clock()
            assert car.calibrator.start(object(), True) == ""
            assert car.calibrator.status()["parts"] == 3
            while car.calibrator.running:
                await asyncio.sleep(0.5)
            assert car.calibrator.message == "Straight only is complete."
            assert clock() - started < 500
            cal = desk.calibration
            assert [s.speed for s in cal.straight] == [0.2, 0.35, 0.5]
            for s in cal.straight:
                assert s.gap == pytest.approx(0.06, abs=0.02), s
            assert (cal.date, cal.levels, cal.lowest) == (old.date, old.levels, old.lowest)
            assert cal.straight_date and calibration.load(car.bot.name) == cal
            sent = [max(abs(w) for w in c[1:]) for c in car.bot.sent if c[0] == "drive"]
            assert max(sent) <= desk.limit
            # STOP keeps the numbers
            assert car.calibrator.start(object(), True) == ""
            await until(lambda: desk.moving, 60)
            await desk.stop("a page")
            await until(lambda: not car.calibrator.running, 10)
            assert "STOP ended the calibration" in car.calibrator.message
            assert desk.calibration is cal

    play(monkeypatch, scene)


def test_the_camera_takes_the_drift_away_during_a_drive(monkeypatch):
    """Without the right gap, the car still ends in its direction, forward and back."""

    async def scene():
        async with Car() as car:
            weak_left(car)
            car.desk.calibration = cal = known()
            for gap in (0.02, 0.1):  # too small, and too large
                cal.straight = [Straight(0.3, gap)]
                for direction in ("forward", "back"):
                    car.room.x = car.room.y = car.room.turn = 0.0
                    await asyncio.sleep(1)
                    await car.mover.run(direction, 0, seconds=3, speed=0.3, hold=False)
                    free = car.room.turn
                    car.room.x = car.room.y = car.room.turn = 0.0
                    await asyncio.sleep(1)
                    await car.mover.run(direction, 0, seconds=3, speed=0.3)
                    assert abs(free) > 8 and abs(car.room.turn) < abs(free) / 2

    play(monkeypatch, scene)


def test_the_steering_knows_what_it_asked_for():
    steer = Steering(0.2)
    assert steer.rate(1.0, 0.5, 9.0, 0.0) == pytest.approx(9 / BACK_S)  # right is positive
    steer.ask(1.0, 10.0)
    steer.ask(1.5, 0.0)
    assert steer.turned(0, 9) == pytest.approx(5) and steer.turned(1.2, 1.4) == pytest.approx(2)
    # the picture of 1.2 s does not show the turn yet: 5 of the 9 degrees are on their way
    assert steer.rate(1.6, 1.2, 9.0, 0.0) == pytest.approx(4 / BACK_S)
    # at 2.2 s the car had to be 5 degrees to the right, and it is 5 degrees to the left
    drift = steer.drift(2.2, -5.0)
    assert drift == pytest.approx(-10 / (1.0 + SURE_S))
    assert steer.rate(2.2, 2.2, 5.0, drift) > 5 / BACK_S  # it steers to the right, against it
    assert steer.drift(1.1, 3.0) == 0  # before the car moved


@pytest.mark.parametrize("weak", [0.6, 1.0, 1.3])
def test_a_turn_ends_near_its_goal_also_with_a_weak_battery(monkeypatch, weak):
    async def scene():
        async with Car(seed=4) as car:
            car.desk.calibration = known()
            car.room.cm_s *= weak
            tools, clock = tools_for(car), asyncio.get_running_loop().time
            for direction, sign in (("right", 1), ("left", -1)):
                for degrees in (25, 45, 60):
                    before, driven = car.room.turn, 0.0
                    task = asyncio.create_task(
                        tools.call("turn", direction=direction, degrees=degrees, speed_pct=40)
                    )
                    while not task.done():
                        at = clock()
                        await asyncio.sleep(0.01)
                        driven += clock() - at if car.desk.moving else 0.0
                    out = task.result()
                    assert (car.room.turn - before) * sign == pytest.approx(degrees, abs=8)
                    assert out["result"] == "done" and "missing_deg" not in out
                    assert driven <= 5.3  # all its parts together

    play(monkeypatch, scene)


def test_a_turn_that_misses_its_goal_says_how_much(monkeypatch):
    async def scene():
        async with Car() as car:
            car.desk.calibration = known()
            tools, asked = tools_for(car), []

            async def run(direction, _stops, *, target, limit_s, **_how):
                asked.append((direction, target, limit_s))
                part = parts.pop(0)
                return Move(direction, amount=part, seen=True, started=1.0, ended=1.5, drove_s=0.5)

            tools.mover.run = run
            parts = [15.0, 11.0, 7.0, 2.0]  # of 45
            out = await tools.call("turn", direction="left", degrees=45)
            assert out["turned_deg"] == 35 and out["missing_deg"] == 10
            assert "10° of the 45° are missing" in out["message"]
            assert [a[2] for a in asked] == [5.0, 4.5, 4.0, 3.5]  # the time that is left
            assert all(a[0] == "left" for a in asked)
            asked.clear()
            parts = [60.0, 14.0]  # too far, and back
            out = await tools.call("turn", direction="left", degrees=45)
            assert [a[0] for a in asked] == ["left", "right"] and asked[1][1] == pytest.approx(15)
            assert out["turned_deg"] == 46 and out["message"] == ""

    play(monkeypatch, scene)


def test_stop_ends_a_turn_between_its_parts(monkeypatch):
    async def scene():
        async with Car() as car:
            car.desk.calibration = known()
            car.room.cm_s *= 0.5  # the first part is too short
            turn = asyncio.create_task(
                tools_for(car).call("turn", direction="left", degrees=45, speed_pct=40)
            )
            await until(lambda: car.desk.moving)
            await until(lambda: not car.desk.moving)
            await car.desk.stop("a page")
            sent = [c for c in car.bot.sent if c[0] == "drive"]
            assert (await turn)["result"] == "stopped"
            assert [c for c in car.bot.sent if c[0] == "drive"] == sent

    play(monkeypatch, scene)


def test_without_pictures_the_times_do_it_and_the_answer_says_estimate(monkeypatch):
    async def scene():
        async with Car(plain=True, noise=0) as car:
            car.desk.calibration = known()
            before = car.room.turn
            out = await tools_for(car).call("turn", direction="right", degrees=90, speed_pct=40)
            assert car.room.turn - before == pytest.approx(90, abs=9)
            assert out["result"] == "done" and out["how"].startswith("estimate: the camera could")
            out = await tools_for(car).call("turn", direction="left", degrees=90, speed_pct=40)
            # forward and back have the distance sensor, but nobody sees the direction
            out = await tools_for(car).call("drive", direction="forward", cm=30, speed_pct=40)
            assert out["how"] == "measured" and out["drift"] == "not seen"

    play(monkeypatch, scene)


def test_above_the_measured_speeds_it_is_an_estimate(monkeypatch):
    async def scene():
        async with Car() as car:
            car.desk.calibration = known()
            LIMITS.set_max(car.desk.name, 0.7)
            out = await tools_for(car).call("turn", direction="right", degrees=60, speed_pct=70)
            assert out["speed_pct"] == 70 and "did not measure this speed" in out["how"]
            assert "above the measured 50 %" in car.calibrator.status()["above"]
            LIMITS.set_max(car.desk.name, 0.5)
            assert car.calibrator.status()["above"] == ""

    play(monkeypatch, scene)


@pytest.mark.parametrize(
    "tool, args",
    [
        ("turn", {"direction": "left", "degrees": 300}),
        ("drive", {"direction": "forward", "cm": 90}),
        ("drive", {"direction": "back", "cm": 90}),
        ("drive", {"direction": "sideways right", "cm": 90}),
    ],
)
def test_stop_ends_each_move_at_once(monkeypatch, tool, args):
    async def scene():
        async with Car() as car:
            car.desk.calibration = known()
            tools = tools_for(car)
            move = asyncio.create_task(tools.call(tool, speed_pct=25, **args))
            await until(lambda: car.desk.moving)
            await asyncio.sleep(1.5)
            assert car.desk.moving
            await car.desk.stop("a page")
            assert car.bot.last == ("stop",) and not car.desk.moving
            sent = len(car.bot.sent)
            out = await asyncio.wait_for(move, 4)
            assert out["result"] == "stopped" and car.desk.driver is None
            assert not any(c[0] == "drive" for c in car.bot.sent[sent:])
            amount = out.get("turned_deg", out.get("driven_cm"))
            assert 3 < amount < 60  # it says how far it came

    play(monkeypatch, scene)


def test_one_move_lasts_5_s_at_most(monkeypatch):
    async def scene():
        async with Car() as car:
            car.desk.calibration = known()
            clock = asyncio.get_running_loop().time
            tools = tools_for(car)
            move = asyncio.create_task(tools.call("turn", direction="left", degrees=360))
            await until(lambda: car.desk.moving)
            started = clock()
            await until(lambda: not car.desk.moving)
            assert clock() - started == pytest.approx(5, abs=0.1)
            out = await move
            assert out["result"] == "time_limit" and "5 s at most" in out["message"]
            assert out["turned_deg"] == pytest.approx(-car.room.turn, abs=5)

    play(monkeypatch, scene)


def test_a_drive_forward_keeps_the_front_rules(monkeypatch):
    async def scene():
        async with Car(wall_cm=60) as car:
            car.desk.calibration = known()
            tools = tools_for(car)
            out = await tools.call("drive", direction="forward", cm=100, speed_pct=40)
            assert out["result"] == "obstacle" and 140 < out["distance_mm"] <= 205
            out = await tools.call("drive", direction="forward", cm=5)
            assert out["result"] == "obstacle" and "driven_cm" not in out
            monkeypatch.setattr(RoomRaspbot, "fresh_distance_mm", None)
            out = await tools.call("drive", direction="forward", cm=5)
            assert out["result"] == "refused" and "no current distance" in out["message"]

    play(monkeypatch, scene)


def test_the_lowest_speed_that_moves_the_car(monkeypatch):
    async def scene():
        async with Car() as car:
            car.desk.calibration = cal = known()
            cal.lowest["left"] = 0.35
            tools = tools_for(car)
            turn = {"direction": "left", "degrees": 20}
            assert (await tools.call("status"))["lowest_speed_pct"]["turn left"] == 35
            out = await tools.call("turn", speed_pct=20, **turn)
            assert out["result"] == "refused" and "give speed_pct 35 or more" in out["message"]
            assert not car.bot.sent
            out = await tools.call("turn", **turn)  # the AI starts at 25: too slow for this
            assert out["result"] == "done" and out["speed_pct"] == 35
            car.desk.set_speed(0.3)  # a person's limit
            out = await tools.call("turn", **turn)
            assert out["result"] == "refused" and "Ask the person" in out["message"]
            assert car.desk.speed == 0.3

    play(monkeypatch, scene)


def test_sideways_only_when_the_calibration_could_measure_it(monkeypatch):
    async def scene():
        async with Car() as car:
            tools = tools_for(car)
            assert (await tools.call("status"))["drive_directions"] == ["forward", "back"]
            with pytest.raises(Refused, match="no calibration"):
                await tools.call("drive", direction="sideways left", cm=10)
            car.desk.calibration = known()
            assert "sideways left" in (await tools.call("status"))["drive_directions"]
            for d in ("strafe-left", "strafe-right"):
                del car.desk.calibration.levels[d]
            car.desk.calibration.no_side = "It is not exact enough."
            with pytest.raises(Refused, match="not exact enough"):
                await tools.call("drive", direction="sideways left", cm=10)
            for wrong in (
                {"direction": "left", "cm": 10},
                {"direction": "forward", "seconds": 1},
                {"direction": "forward", "cm": 0},
                {"direction": "forward", "cm": float("nan")},
                {"direction": "up", "cm": 5},
            ):
                with pytest.raises(Refused):
                    await tools.call("drive", **wrong)
            assert not car.bot.sent

    play(monkeypatch, scene)


def test_look_turns_only_the_camera_and_a_move_looks_ahead(monkeypatch):
    async def scene():
        async with Car() as car:
            car.desk.calibration = known()
            tools = tools_for(car)
            out = await tools.call("look", direction="left", degrees=30)
            assert out["result"] == "done" and out["camera_direction"] == "30° left"
            out = await tools.call("look", direction="up", degrees=100)
            assert "its end" in out["message"] and out["camera_up_deg"] == 85
            assert not car.bot.sent and car.bot.looked == (30, 85)
            await tools.call("drive", direction="forward", cm=5)
            assert car.bot.looked == (0, 0)
            await tools.call("look", direction="right", degrees=10)
            out = await tools.call("look", direction="ahead")
            assert out["camera_direction"] == "0°"
            page = object()
            await car.desk.press(page, "back")
            out = await tools.call("look", direction="right", degrees=10)
            assert out["result"] == "refused" and "control" in out["message"]
            await car.desk.release(page)
            car.allowed = False
            out = await tools.call("look", direction="right", degrees=10)
            assert out["result"] == "refused" and car.bot.looked == (0, 0)

    play(monkeypatch, scene)


async def test_find_object_gives_the_direction_from_the_cars_front():
    desk = RaspbotDesk(FakeRaspbot(distance_mm=500))
    desk.calibration = known()
    image = io.BytesIO()
    Image.new("RGB", (640, 480)).save(image, format="JPEG")

    async def snapshot() -> bytes:
        return image.getvalue()

    class Detector:
        names = ["cup"]

        def detect(self, _jpeg):
            box = {"x": 0.9, "y": 0.5, "w": 0.1, "h": 0.1}
            return [{"name": "cup", "score": 0.9, "box": box}]

    tools = RaspbotTools(desk, snapshot, CallLog(), lambda: True)
    tools.detector = Detector
    out = await tools.call("find_object", label="cup")
    assert out["found"][0]["from_front"] == "26.6° right" and "Measured" in out["from_front"]
    await desk.look(object(), 40, 0)  # the camera looks left
    out = await tools.call("find_object", label="cup")
    assert out["found"][0]["from_front"] == "13.4° left"


# ---- the page ----


async def test_the_calibration_panel(aiohttp_client):
    desk = RaspbotDesk(RoomRaspbot())
    app = make_app(robots={"raspbot": [desk]})
    client = await aiohttp_client(app)
    html = await (await client.get("/raspbot")).text()
    assert 'id="calibrate-straight"' in html and 'only: "straight"' in html
    assert 'id="calibrate"' in html and "1.5 m in front of a flat wall" in html
    assert "The car moves by itself" in html
    picture = await client.get("/api/raspbot/camera.mjpg")  # the fake Raspbot's room
    assert picture.status == 200
    picture.close()

    async def status(ws, check) -> dict:
        async with asyncio.timeout(10):
            while True:
                m = await ws.receive_json()
                if m["type"] == "raspbot_status" and check(m["calibration"]):
                    return m["calibration"]

    async with client.ws_connect("/ws/raspbot") as page, client.ws_connect("/ws/raspbot") as other:
        assert (await status(page, lambda c: True))["date"] == ""
        await page.send_json({"type": "calibrate", "only": "straight"})
        async with asyncio.timeout(5):
            while (m := await page.receive_json())["type"] != "calibration":
                pass
        assert m["message"] == calibrate.NO_CALIBRATION
        await page.send_json({"type": "calibrate"})
        c = await status(other, lambda c: c["running"])
        assert c["step"] == "The camera" and c["part"] == 1
        await other.send_json({"type": "calibrate"})
        async with asyncio.timeout(5):
            while (m := await other.receive_json())["type"] != "calibration":
                pass
        assert m["message"] == "The calibration runs already."
        desk = app[ROBOT_TOOLS][0].desk
        app[teleop.STOP_DESK].stop([desk.name], "")
        c = await status(page, lambda c: not c["running"])
        assert "STOP ended the calibration" in c["message"]
        app[teleop.STOP_DESK].resume([desk.name], "")
        await page.send_json({"type": "calibrate"})
        await status(other, lambda c: c["running"])
        await page.close()  # the page that started it closes
        c = await status(other, lambda c: not c["running"])
        assert "The page that started it closed" in c["message"]


async def test_only_a_screen_that_may_drive_starts_a_calibration(aiohttp_client, monkeypatch):
    class Real(RoomRaspbot):
        is_fake = False

    monkeypatch.setattr("lab_os.teleop.server.is_local", lambda request: False)
    app = make_app(robots={"raspbot": [RaspbotDesk(Real())]})
    client = await aiohttp_client(app)
    calibrator = the_car(app).calibrator
    async with client.ws_connect("/ws/raspbot") as ws:
        await ws.send_json({"type": "calibrate"})
        await asyncio.sleep(0.1)
        assert not calibrator.running
        app[teleop.DRIVE_FROM].add("127.0.0.1")
        await ws.send_json({"type": "calibrate"})
        await until(lambda: calibrator.running)
        app[teleop.DRIVE_FROM].discard("127.0.0.1")  # May drive is taken away
        await teleop.check_drivers(app)
        assert not calibrator.running and "may not drive any more" in calibrator.message
