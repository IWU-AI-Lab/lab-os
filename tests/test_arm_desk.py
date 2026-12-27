# ruff: noqa: F811 (`key` is a fixture from test_voice, used as an argument)
"""The hub's assistant moves the arm (preview 4): "move the arm to home" and "hand me the cube".
As the arm's AI mode permits, on the brain's own computer only; the moves go through the robot
tools on the fake arm; the cube is found by its colour in a test picture. No hardware."""

import asyncio
import io
import json
import math
import threading
from collections import deque
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from aiohttp import web
from PIL import Image, ImageDraw
from test_chat import setup_for
from test_pick_at import CubeInTheJaws
from test_table_map import _plain_map
from test_voice import key  # noqa: F401 (a fixture)

from lab_os import config
from lab_os.ai.assistant import Assistant
from lab_os.ai.chat import Conversation
from lab_os.ai.spend import SpendLog
from lab_os.hub import arm_desk
from lab_os.hub.arm_desk import HAND, LET_GO, MOVE, Actions, ArmDesk
from lab_os.hub.server import BRAIN, TOOLS, create_brain_app
from lab_os.permissions import PERMISSIONS, READ_ONLY
from lab_os.robots.fake import FakeArm
from lab_os.stops import MARKS
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.tools import arm_camera, colour_search, table_map
from lab_os.tools import robot as robot_tools
from lab_os.tools.lens import NORMAL, Lens
from lab_os.tools.robot import RobotTools
from lab_os.venues import Venue, load_venue

SETUP = arm_desk.load()  # the repo's own config/handover.yaml
BLUE, RED = (30, 70, 200), (200, 40, 40)


def picture(*cubes) -> bytes:
    """A grey table seen by `_plain_map`'s camera (10 px = 1 cm, straight down), with squares of
    `colour` standing at (x, y) cm, `size` cm wide."""
    img = Image.new("RGB", (640, 480), (120, 120, 115))
    d = ImageDraw.Draw(img)
    for x, y, colour, size in cubes:
        u, v, half = 320 - y * 10, 460 - x * 10, size * 5
        d.rectangle([u - half, v - half, u + half, v + half], fill=colour)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


def test_the_colour_search_finds_the_cube_where_it_stands():
    """The colour search that "hand me the cube" used before issue #692, now a part of find_object
    (lab_os.tools.colour_search): the patches of a colour, measured on the table."""
    m, colours = _plain_map(), colour_search.load()
    blue = colours.colours["blue"]

    def cubes(jpeg):
        hsv = colour_search.read_hsv(jpeg)
        out = []
        for p in colour_search.patches(hsv, blue, colours.min_area_px):
            on = p.on_table(m)
            if colour_search.is_cube(on, colours.cube_cm):
                out.append((on.x, on.y))
        return out

    [(x, y)] = cubes(picture((20, 3, BLUE, 2.5)))
    assert x == pytest.approx(20, abs=0.6) and y == pytest.approx(3, abs=0.6)
    # red and a blue speck don't count; each blue cube does, the largest first
    found = cubes(picture((25, -5, RED, 3), (18, 8, BLUE, 0.6), (21, -2, BLUE, 2.5)))
    assert found == [pytest.approx((21, -2), abs=0.6)]
    assert cubes(picture((20, 0, RED, 2.5))) == []
    assert cubes(picture((20, 0, BLUE, 0.5))) == []  # too small
    assert cubes(picture((20, 0, BLUE, 6))) == []  # too large


def test_the_setup_and_the_handover_pose():
    assert SETUP.pose == "handover" and SETUP.height_cm == 2.5
    assert SETUP.object == "blue cube"  # find_object's name for it (config/labels.yaml)
    pose = robot_tools.load_poses()["so101"][SETUP.pose]
    assert "gripper" not in pose  # the jaws keep their grip on the way
    with pytest.raises(arm_desk.NoSetup, match="doesn't exist"):
        arm_desk.load(config.DEFAULT_DIR / "nope.yaml")


def test_an_old_file_with_the_removed_setting_starts(tmp_path, monkeypatch, caplog):
    """Issue #777: the arm's AI mode decides. The log says once that the old key is not used."""
    from lab_os import settings

    monkeypatch.setattr(config, "active_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "_old_said", set())
    (tmp_path / "place.yaml").write_text("name: x\nassistant_moves_arm: true\n")
    for _ in range(3):
        assert config.load_place().extra == {}
    said = [r.getMessage() for r in caplog.records if "assistant_moves_arm" in r.getMessage()]
    assert len(said) == 1 and "is not used any more" in said[0]
    with pytest.raises(settings.SettingError):
        settings.find("place:assistant_moves_arm")


# ---------- on the fake arm ----------


STAND, WRIST = "fake-arm-cam-stand", "fake-arm-cam-wrist"


def idle(desk) -> bool:
    """No move runs: no task, or only the search that ended (issue #692 keeps it as the task)."""
    return desk.task is None or desk.task.done()


WRIST_F = 500  # the fake wrist camera's focal length (px): ~65° wide at 640 px
# Where the wrist camera is on the gripper: so101-white's, as measured on 2026-12-08 (issue #691)
WRIST_CAMERA = arm_camera.ArmCamera(
    camera=WRIST,
    arm="fake-arm",
    mount=arm_camera.WRIST,
    lens=Lens(NORMAL, 640, 480, (WRIST_F, WRIST_F), (320.0, 240.0), (0.0, 0.0, 0.0, 0.0, 0.0)),
    turn=(0.025, -3.077, -0.709),
    place_cm=(0.44, -6.78, -0.54),
    pictures=20,
    error_mm=1.0,
    lens_error_px=0.3,
    when="2026-12-08T21:00:00",
)


class NoModel:
    """find_object's detector when its model isn't built: only the colour search finds things."""

    def __call__(self):
        raise FileNotFoundError("the labels model is not built (uv run lab-os labels build)")


@pytest.fixture
async def desk(tmp_path, monkeypatch):
    """An arm desk on a fake arm whose jaws stop on a cube, switched on, with a stand camera that
    sees a blue cube at (18, 10) cm (`shot["jpeg"]`: a picture, or one made from the desk), and
    a measured wrist camera that sees the cube at `shot["wrist"]` (x, y cm), if any. No object
    detector: the cameras find the cube by its colour."""
    from lab_os import devices

    pytest.importorskip("cv2")  # the measured camera's picture is corrected
    monkeypatch.setattr(table_map, "map_path", lambda cam: tmp_path / f"{cam}.yaml")
    table_map.save(_plain_map(STAND))
    arm_camera.save(WRIST_CAMERA)
    monkeypatch.setattr(devices, "camera_device", lambda cam: "/dev/video-fake")
    shot = {"jpeg": picture((18, 10, BLUE, 2.5)), "wrist": None}

    def grab(path, w, cam):
        if cam == WRIST:
            return wrist_picture(d, shot["wrist"])
        return shot["jpeg"](d) if callable(shot["jpeg"]) else shot["jpeg"]

    monkeypatch.setattr(robot_tools, "grab_jpeg", grab)
    probe = FakeArm()
    lo, hi = probe.limits["gripper"].low + 3, probe.limits["gripper"].high - 3
    arm = CubeInTheJaws(stop_deg=lo + (hi - lo) * 0.3)
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState(), speed_scale=1.0)
    task = asyncio.create_task(loop.run())
    venue = Venue("test", ("fake-arm",), True, ai_tools={"deg_per_s": 900})
    d = ArmDesk(RobotTools(loop, venue, {"ws": None}))
    d.robot.cameras = lambda: [STAND, WRIST]
    d.robot.detector = NoModel()

    async def no_pictures(cameras):  # the before and after pictures of each move
        return {}

    d.robot.take_pictures = no_pictures
    d.shot = shot
    yield d
    task.cancel()


def _hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The convex hull of points (Andrew's monotone chain)."""
    pts = sorted(set(points))

    def half(seq):
        out: list = []
        for p in seq:
            while (
                len(out) >= 2
                and (
                    (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])
                )
                <= 0
            ):
                out.pop()
            out.append(p)
        return out[:-1]

    return half(pts) + half(pts[::-1])


def wrist_picture(d, cube, size_cm: float = 2.5) -> bytes:
    """What the measured wrist camera sees of a blue cube standing at `cube` (x, y cm on the table;
    None: no cube), from where the joints put it: a pinhole camera."""
    img = Image.new("RGB", (640, 480), (120, 120, 115))
    if cube is not None:
        rot, place = WRIST_CAMERA.pose_at(d.robot.kin, d.robot.arm.read_joints())
        h = size_cm / 2
        corners = np.array(
            [(cube[0] + i, cube[1] + j, z) for i in (-h, h) for j in (-h, h) for z in (0, size_cm)]
        )
        p = (corners - place) @ rot
        if (p[:, 2] > 1).all():
            px = WRIST_F * p[:, :2] / p[:, 2:] + (320, 240)
            ImageDraw.Draw(img).polygon(_hull([tuple(v) for v in px]), fill=BLUE)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


async def settle(d):
    assert d.task is not None
    await asyncio.wait_for(d.task, 30)


def joints_near(d, pose: str) -> bool:
    now = d.robot.arm.read_joints()
    return all(abs(now[j] - v) < 1 for j, v in d.robot.poses[pose].items())


async def test_offered_only_when_on_and_on_the_brains_computer(desk):
    names = [t["function"]["name"] for t in desk.tools(local=True)]
    assert names == [MOVE, HAND, LET_GO]
    pose = desk.tools(True)[0]["function"]["parameters"]["properties"]["pose"]
    assert {"home", "ready", "handover"} <= set(pose["enum"])
    assert desk.tools(local=False) == []
    result, _ = await desk.call(MOVE, False, '{"pose": "home"}')
    assert result.startswith("Error")
    desk.robot.venue = replace(desk.robot.venue, public=True)  # a hallway screen's venue
    assert desk.tools(local=True) == []
    desk.robot.venue = replace(desk.robot.venue, public=False)
    PERMISSIONS.set_mode(desk.robot.name, READ_ONLY)  # the arm's AI mode decides (issue #777)
    result, _ = await desk.call(MOVE, True, '{"pose": "home"}')
    assert "Read-only" in result and desk.task is None  # nothing moved


async def test_move_the_arm_to_home(desk):
    result, _ = await desk.call(MOVE, True, json.dumps({"pose": "home"}))
    assert "moving to home" in result
    again, _ = await desk.call(MOVE, True, '{"pose": "ready"}')
    assert "still moving to home" in again  # one request at a time
    await settle(desk)
    home = {j: v for j, v in desk.robot.poses["home"].items() if j != "gripper"}  # (jaws on a cube)
    now = desk.robot.arm.read_joints()
    soft = {j: (desk.robot.arm.limits[j].low + 3, desk.robot.arm.limits[j].high - 3) for j in home}
    assert all(abs(now[j] - min(max(v, soft[j][0]), soft[j][1])) < 1 for j, v in home.items())
    tools = {e["tool"] for e in desk.robot.calls.entries}
    assert tools == {"go_to_pose"}  # through the robot tools, on the AI Control page
    # ready → home is 77° on shoulder_lift: one move, not 30° steps (quick job 118)
    assert len(desk.robot.calls.entries) == 1
    result, _ = await desk.call(MOVE, True, '{"pose": "dance"}')
    assert "no pose 'dance'" in result


async def test_refused_while_teleop_drives(desk):
    desk.robot.control["ws"] = object()
    result, _ = await desk.call(MOVE, True, '{"pose": "home"}')
    assert "a person has control" in result and desk.task is None


async def test_hand_me_the_cube_then_let_go(desk):
    early, _ = await desk.call(LET_GO, True)
    assert "isn't holding" in early
    result, _ = await desk.call(HAND, True)
    assert "Found the cube with the stand camera, about 21 cm" in result, result
    await settle(desk)
    assert desk.holding and joints_near(desk, SETUP.pose), desk.last
    steps = [e["tool"] for e in desk.robot.calls.entries]
    assert steps[0] == "find_object" and "pick_at" in steps
    assert "search_for_object" not in steps  # a camera saw it: the arm did not search
    pct = desk.robot._gripper_pct(desk.robot.arm.read_joints()["gripper"])
    assert pct > 15  # still holding at the hand-over pose
    result, _ = await desk.call(LET_GO, True)
    assert "gripper is open" in result and not desk.holding
    assert desk.robot._gripper_pct(desk.robot.arm.read_joints()["gripper"]) > 90


class BlueCubes:
    """A stand-in for the object detector: each blue patch is a "blue cube" (0.9)."""

    names = ["blue cube", "red cube", "green cube", "cup", "pen"]

    def detect(self, jpeg: bytes) -> list[dict]:
        colours = colour_search.load()
        hsv = colour_search.read_hsv(jpeg)
        h, w = hsv.shape[:2]
        out = []
        for p in colour_search.patches(hsv, colours.colours["blue"], colours.min_area_px):
            b = p.box
            box = {"x": b["x"] / w, "y": b["y"] / h, "w": b["w"] / w, "h": b["h"] / h}
            out.append({"name": "blue cube", "score": 0.9, "box": box})
        return out


async def test_out_of_reach_moves_nothing(desk):
    desk.robot.detector = BlueCubes  # the detector itself sees the cube there
    desk.shot["jpeg"] = picture((44, 25, BLUE, 2.5))
    result, _ = await desk.call(HAND, True)
    assert "can't pick it up" in result and idle(desk)
    moves = [e for e in desk.robot.calls.entries if e["tool"] != "find_object"]
    assert moves == []


async def test_a_blue_patch_out_of_reach_is_searched_for_first(desk):
    """Only the colour sees something blue out of reach (it may be a sleeve, issue #692): the
    arm searches first, and says where the blue thing is when it finds no cube."""
    desk.shot["jpeg"] = picture((40, 20, BLUE, 2.5))
    result, _ = await desk.call(HAND, True)
    assert "can't pick it up" in result and "(40, 20)" in result, result
    assert "search_for_object" in steps(desk) and "pick_at" not in steps(desk)


def steps(d) -> list[str]:
    return [e["tool"] for e in d.robot.calls.entries]


async def test_a_cube_to_the_side_is_picked_with_a_tilted_gripper(desk):
    """Out of a straight-down pick's reach (quick job 117, lab check H.2): the gripper tilts."""
    assert desk.robot.pick_plan(30, 15, 2.5)[0] < 180
    desk.shot["jpeg"] = picture((30, 15, BLUE, 2.5))
    result, _ = await desk.call(HAND, True)
    assert "Found the cube with the stand camera" in result, result
    await settle(desk)
    assert desk.holding, desk.last
    pick = [e for e in desk.robot.calls.entries if e["tool"] == "pick_at"][-1]
    assert pick["result"]["tool_angle_deg"] < 180


def look_pose(d, r=18.0, z=15.0, angle=150.0) -> dict:
    """Joints with the wrist camera looking at the table in front of the arm, as the search's."""
    seed = d.robot.arm.read_joints() | {"shoulder_pan": 0.0}
    q = d.robot._reaches(seed, (r, 0.0, z), angle)
    assert q is not None
    return q


async def test_a_cube_that_both_cameras_see_is_one_cube(desk):
    """Both cameras see it at about the same place: one cube, with both cameras' names. The arm
    does not fold away first (issue #692)."""
    desk.robot.arm.joints = desk.robot.arm.read_joints() | look_pose(desk)
    desk.shot["jpeg"] = picture((24, 4, BLUE, 2.5))
    desk.shot["wrist"] = (24.0, 4.0)
    result, _ = await desk.call(HAND, True)
    assert "Found the cube with the stand camera and the wrist camera" in result, result
    assert steps(desk) == ["find_object"]
    r = desk.robot.calls.entries[0]["result"]
    assert r["count"] == 1 and r["found"][0]["cameras"] == [STAND, WRIST], r
    assert r["found"][0]["how"] == "colour" and "colour only" in r["detector"]
    await settle(desk)
    assert desk.holding, desk.last


async def test_the_wrist_camera_finds_what_the_stand_camera_cant(desk):
    desk.shot["jpeg"] = picture((20, 0, RED, 2.5))  # no blue cube for the stand camera
    desk.shot["wrist"] = (21.0, -13.0)
    result, _ = await desk.call(HAND, True)
    assert "Found the cube with the wrist camera" in result, result
    await settle(desk)
    assert desk.holding, desk.last
    pick = [e for e in desk.robot.calls.entries if e["tool"] == "pick_at"][-1]
    x, y = pick["args"]["x_cm"], pick["args"]["y_cm"]
    assert math.dist((x, y), desk.shot["wrist"]) < 1.0, (x, y)


async def test_no_camera_sees_it(desk):
    desk.shot["jpeg"] = picture((20, 0, RED, 2.5))
    result, _ = await desk.call(HAND, True)
    assert "can't see the blue cube" in result and "the arm looked from" in result, result
    assert "pick_at" not in steps(desk) and not desk.holding
    search = [e for e in desk.robot.calls.entries if e["tool"] == "search_for_object"][-1]
    assert search["result"]["result"] == "not_found" and search["result"]["looks"] > 1
    moves = {e["tool"] for e in desk.robot.calls.entries} - {"find_object", "search_for_object"}
    assert moves == {"move_joints"}  # each look is a move tool's call, with its checks


async def test_the_last_look_corrects_the_place_before_the_arm_goes_down(desk):
    """Above the cube, the wrist camera sees it 1.5 cm from where pick_at was told: the arm goes
    above the place it sees, then down (issue #692)."""
    robot = desk.robot
    desk.shot["wrist"] = (21.5, 2.0)
    await robot.call("go_to_pose", name="ready", one_move=True)
    angle, above, _ = robot.pick_plan(20.0, 2.0, 2.5)
    assert await desk._go(*above, angle)
    r = await robot.call("pick_at", x_cm=20.0, y_cm=2.0, label="blue cube")
    assert r["result"] == "holding", r
    assert r["last_look"]["moved_cm"] == pytest.approx(1.5, abs=0.6), r["last_look"]
    assert r["last_look"]["x_cm"] == pytest.approx(21.5, abs=0.6)
    assert [s["step"].split(" ")[0] for s in r["steps"]] == [
        "1/5",
        "2/5",
        "2/5",
        "3/5",
        "4/5",
        "5/5",
    ]
    assert "again" in r["steps"][2]["step"]
    # no name for the object, and none from find_object: no last look
    r = await robot.call("pick_at", x_cm=24.0, y_cm=-3.0)
    assert "no name" in r["last_look"]["note"]


async def test_stop_ends_the_search(desk):
    """STOP during the search by movement: no later move (issue #692)."""
    robot = desk.robot
    desk.shot["jpeg"] = picture((20, 0, RED, 2.5))  # no camera sees the cube
    write, after = robot.calls.write, {}

    def stop_after_the_first_move(tool, args, outcome, *a, **kw):
        out = write(tool, args, outcome, *a, **kw)
        if tool == "move_joints" and not after:
            after.update(robot.arm.read_joints())
            robot.loop.stop()  # STOP on a page
        return out

    robot.calls.write = stop_after_the_first_move
    r = await robot.call("search_for_object", label="blue cube")
    assert r["result"] == "stopped", r
    moves = [e for e in robot.calls.entries if e["tool"] == "move_joints"]
    assert len(moves) == 2 and moves[-1]["outcome"] == "stopped"
    assert robot.arm.read_joints() == after  # nothing moved after the STOP


async def test_stop_ends_the_hand_over(desk):
    result, _ = await desk.call(HAND, True)
    assert "Found the cube" in result
    for _ in range(200):  # STOP as soon as the arm moves
        if any(e["tool"] == "go_to_pose" for e in desk.robot.calls.entries):
            break
        await asyncio.sleep(0.005)
    await desk.robot.call("stop")
    await settle(desk)
    assert not desk.holding and "stopped" in desk.last
    assert not any(e["tool"] == "pick_at" for e in desk.robot.calls.entries)


# ---------- STOP ends the whole request (issue #625) ----------


@pytest.fixture
async def slow_camera(desk, monkeypatch):
    """The desk's cameras give their picture only when `go` is set. `waiting(n)`: until the n-th
    picture of `camera` is asked for."""
    grab = robot_tools.grab_jpeg
    go, asked = threading.Event(), []

    def slow(path, w, cam):
        asked.append(cam)
        if cam == slow_cam["name"]:
            assert go.wait(10)
        return grab(path, w, cam)

    slow_cam = {"name": STAND}
    monkeypatch.setattr(robot_tools, "grab_jpeg", slow)

    async def waiting(camera: str, n: int = 1):
        for _ in range(2000):
            if asked.count(camera) >= n:
                return
            await asyncio.sleep(0.005)
        raise AssertionError(f"no picture {n} of {camera} was asked for")

    yield SimpleNamespace(go=go, waiting=waiting, slow=slow_cam)
    go.set()


def commands(d) -> list:
    """Every joint command the arm gets from now on."""
    sent = []
    send = d.robot.arm.move_joints

    def spy(joints, *a, **kw):
        sent.append(joints)
        return send(joints, *a, **kw)

    d.robot.arm.move_joints = spy
    return sent


async def test_stop_during_the_picture_wait_then_nothing_moves(desk, slow_camera):
    sent = commands(desk)
    ask = asyncio.create_task(desk.call(HAND, True))
    await slow_camera.waiting(STAND)
    desk.robot.loop.stop()  # STOP on a page: no move runs now
    slow_camera.go.set()  # the picture comes, with the cube in it
    result, _ = await asyncio.wait_for(ask, 5)
    assert "STOP was pressed" in result and "request stopped" in result
    await asyncio.sleep(0.2)
    assert sent == [] and steps(desk) == ["find_object"] and idle(desk)
    # a new request works again
    result, _ = await desk.call(HAND, True)
    assert "Found the cube" in result
    await settle(desk)
    assert desk.holding, desk.last


async def test_stop_while_the_wrist_camera_looks(desk, slow_camera):
    desk.shot["jpeg"] = picture((20, 0, RED, 2.5))  # no blue cube for the stand camera
    desk.shot["wrist"] = (21.0, -13.0)
    slow_camera.slow["name"] = WRIST
    ask = asyncio.create_task(desk.call(HAND, True))
    await slow_camera.waiting(WRIST)
    desk.robot.loop.stop()
    sent = commands(desk)
    slow_camera.go.set()
    result, _ = await asyncio.wait_for(ask, 5)
    assert "STOP was pressed" in result
    await asyncio.sleep(0.2)
    assert sent == [] and "pick_at" not in steps(desk)


async def test_stop_after_the_answer_is_said_aloud(desk):
    said = []

    async def say(text):
        said.append(text)

    desk.say = say
    result, _ = await desk.call(HAND, True)
    assert "Found the cube" in result and said == []
    desk.robot.loop.stop()  # before the first move of the pick starts
    sent = commands(desk)
    await settle(desk)
    assert said == [arm_desk.STOPPED_SAY] and sent == [] and not desk.holding


async def test_stop_while_a_moves_pictures_are_taken(desk):
    """Each move tool takes a picture before and after its move: a STOP then counts too."""
    robot, pictures = desk.robot, []
    robot.cameras = lambda: ["cam"]

    async def take(cameras):
        pictures.append(1)
        if len(pictures) == stop_at:
            robot.loop.stop()
        return {}

    robot.take_pictures = take
    stop_at, sent = 1, commands(desk)
    r = await robot.call("move_joints", joints={"shoulder_pan": 5}, relative=True)
    assert r["result"] == "stopped" and sent == []
    stop_at = 4  # the picture after the second call's move
    r = await robot.call("move_joints", joints={"shoulder_pan": 5}, relative=True)
    assert r["result"] == "stopped" and sent
    r = await robot.call("move_joints", joints={"shoulder_pan": 5}, relative=True)
    assert r["result"] == "arrived"


async def test_stop_between_two_steps_of_a_pick(desk):
    robot = desk.robot
    await robot.call("go_to_pose", name="ready", one_move=True)
    angle, above, _ = robot.pick_plan(20, 0, 2.5)
    assert await desk._go(*above, angle)
    write = robot.calls.write

    def stop_at_step_3(tool, args, *a, **kw):
        if str(args.get("step", "")).startswith("3/5"):
            robot.loop.stop()  # no move runs between two steps
        return write(tool, args, *a, **kw)

    robot.calls.write = stop_at_step_3
    r = await robot.call("pick_at", x_cm=20, y_cm=0)
    assert r["result"] == "stopped" and len(r["steps"]) == 3


async def test_actions_join_the_desks():
    class Other:
        def tools(self, local):
            return [arm_desk._tool("wave", "")]

        async def call(self, name, local, arguments="{}"):
            return f"ran {name} {arguments}", []

    a = Actions(Other())
    assert [t["function"]["name"] for t in a.tools(True)] == ["wave"]
    assert (await a.call("wave", True, "{}"))[0] == "ran wave {}"
    assert (await a.call("nope", True))[0].startswith("Error")
    # the screen that asked goes only to a desk that wants it (the arm's)
    seen = []

    class Wants(Other):
        wants_screen = True

        async def call(self, name, local, arguments="{}", screen=None):
            seen.append(screen)
            return "ok", []

    await Actions(Wants()).call("wave", True, "{}", screen="the hub")
    assert seen == ["the hub"]


# ---------- the hand-over says only what is true (issue #693) ----------

SCREEN = "the screen that asked"


def told(desk) -> list:
    """What the brain shows and says on the screen that asked, after the answer."""
    out = []

    async def tell(text, screen):
        out.append((text, screen))

    desk.tell = tell
    return out


def answer(desk, monkeypatch, **results):
    """The robot tools answer `results[tool]` (a dict, or a function of the arguments)."""
    real = desk.robot.call

    async def call(tool, **args):
        if tool in results:
            r = results[tool]
            return r(args) if callable(r) else r
        return await real(tool, **args)

    monkeypatch.setattr(desk.robot, "call", call)


async def hand_over(desk) -> str:
    result, _ = await desk.call(HAND, True, screen=SCREEN)
    assert "begins to bring it" in result
    await settle(desk)
    return result


async def test_the_hand_over_says_the_cube_is_held_out_only_at_the_end(desk):
    said = told(desk)
    result, _ = await desk.call(HAND, True, screen=SCREEN)
    assert "begins to bring it" in result and "Do not say that the arm holds" in result
    assert said == []  # nothing is held out yet
    await settle(desk)
    assert said == [(arm_desk.HELD_OUT, SCREEN)] and desk.holding


async def test_the_hand_over_says_why_when_the_ready_pose_fails(desk, monkeypatch):
    said = told(desk)
    answer(desk, monkeypatch, go_to_pose={"result": "disconnected"})
    await hand_over(desk)
    assert said == [
        (
            "I could not bring the cube: the arm did not get to its ready pose "
            "(disconnected on the way to ready).",
            SCREEN,
        )
    ]
    assert not desk.holding


async def test_the_hand_over_says_why_when_the_arm_stays_too_far_above_it(desk, monkeypatch):
    said = told(desk)

    def low(args):  # hangs 2 cm low, each time
        p = {"x": args["x_cm"], "y": args["y_cm"], "z": args["z_cm"] - 2.0}
        return {"result": "stopped_short", "gripper_point_cm": p}

    answer(desk, monkeypatch, move_to=low)
    await hand_over(desk)
    assert said == [
        (
            "I could not bring the cube: the arm stopped 2.0 cm from the place above the "
            "cube, too far to pick.",
            SCREEN,
        )
    ]
    assert not any(e["tool"] == "pick_at" for e in desk.robot.calls.entries)


async def test_the_hand_over_says_why_when_the_pick_misses(desk, monkeypatch):
    said = told(desk)
    answer(desk, monkeypatch, pick_at={"result": "missed", "message": "closed on nothing"})
    await hand_over(desk)
    assert said == [("I could not bring the cube: the gripper closed on nothing.", SCREEN)]
    assert not desk.holding
    early, _ = await desk.call(LET_GO, True)
    assert "isn't holding" in early


async def test_the_hand_over_says_why_when_a_pick_step_ends_too_far_off(desk, monkeypatch):
    said = told(desk)
    off = {"result": "stopped_short", "steps": [{"step": "2/5", "off_by_cm": 1.7}]}
    answer(desk, monkeypatch, pick_at=off)
    await hand_over(desk)
    assert said == [
        (
            "I could not bring the cube: the arm stopped 1.7 cm from where the pick needs it, "
            "so it did not go on.",
            SCREEN,
        )
    ]


async def test_the_hand_over_offers_let_go_when_it_holds_the_cube_short_of_the_pose(
    desk, monkeypatch
):
    said = told(desk)
    real = desk.robot.call

    async def call(tool, **args):
        if tool == "go_to_pose" and args.get("name") == SETUP.pose:
            return {"result": "disconnected"}
        return await real(tool, **args)

    monkeypatch.setattr(desk.robot, "call", call)
    await hand_over(desk)
    ((text, screen),) = said
    assert text.startswith("The arm holds the cube, but it did not get to the hand-over pose")
    assert "Say 'let go'" in text and desk.holding


async def test_the_hand_over_says_when_a_move_is_refused(desk, monkeypatch):
    said = told(desk)

    async def refuse(tool, **args):
        if tool == "pick_at":
            raise robot_tools.Refused("can't reach it")
        return await real(tool, **args)

    real = desk.robot.call
    monkeypatch.setattr(desk.robot, "call", refuse)
    await hand_over(desk)
    assert said == [
        ("I could not bring the cube: the arm refused a move (can't reach it).", SCREEN)
    ]


async def test_the_hand_over_says_when_stop_ended_it(desk):
    said = told(desk)
    result, _ = await desk.call(HAND, True, screen=SCREEN)
    desk.robot.loop.stop()
    await settle(desk)
    assert said == [(arm_desk.STOPPED_SAY, SCREEN)] and not desk.holding


async def test_a_move_that_brings_it_no_nearer_is_not_repeated(desk, monkeypatch):
    tries, offs = [], []

    def hanging(args):
        tries.append(args)
        p = {"x": args["x_cm"], "y": args["y_cm"], "z": args["z_cm"] - offs[len(tries) - 1]}
        return {"result": "stopped_short", "gripper_point_cm": p}

    answer(desk, monkeypatch, move_to=hanging)
    offs[:] = [1.1, 1.1, 1.2, 1.3, 1.5]  # the lab, 2026-12-08: each try worse or equal
    assert await desk._go(20, 0, 10, 180)  # 1.1 cm: near enough for the pick
    assert len(tries) == 2
    tries.clear()
    offs[:] = [2.4, 2.0, 1.96]  # nearer, then nearer by too little: ends
    assert not await desk._go(20, 0, 10, 180)
    assert len(tries) == 3 and "2.0 cm" in desk.last
    tries.clear()
    offs[:] = [3.0, 1.0, 0.4]  # nearer each time: it goes on until it's there
    assert await desk._go(20, 0, 10, 180)
    assert len(tries) == 3


# ---------- through the hub's chat, with a stand-in for the AI ----------


def ai_service(script: deque, seen: list):
    """Each request gets the next reply: ("tool", name, arguments) or ("words", text)."""

    async def completions(request):
        seen.append(await request.json())
        reply = script.popleft()
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        if reply[0] == "tool":
            call = {"index": 0, "id": f"c{len(seen)}", "type": "function"}
            call["function"] = {"name": reply[1], "arguments": json.dumps(reply[2])}
            delta, end = {"tool_calls": [call]}, "tool_calls"
        else:
            delta, end = {"content": reply[1]}, "stop"
        chunks = [{"choices": [{"index": 0, "delta": delta}]}]
        chunks.append({"choices": [{"index": 0, "delta": {}, "finish_reason": end}]})
        chunks.append({"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 10}})
        for c in chunks:
            await resp.write(f"data: {json.dumps(c)}\n\n".encode())
        await resp.write(b"data: [DONE]\n\n")
        return resp

    app = web.Application()
    app.router.add_post("/v1/chat/completions", completions)

    async def models(request):
        return web.json_response({"data": []})

    app.router.add_get("/v1/models", models)
    return app


async def test_the_assistant_moves_the_arm_home_only_when_its_mode_permits(
    aiohttp_server,
    aiohttp_client,
    tmp_path,
    key,
    monkeypatch,
):
    script, seen = deque(), []
    setup = setup_for(await aiohttp_server(ai_service(script, seen)))
    chat = Conversation(Assistant(), SpendLog(tmp_path / "spend"), setups=lambda: {"main": setup})
    arm = FakeArm()
    arm.connect()
    app = create_brain_app(
        TeleopLoop(arm=arm, inputs=InputState()), load_venue("lab"), internet=None, chat=chat
    )
    client = await aiohttp_client(app)

    async def ask(text):
        resp = await client.post("/api/chat", json={"text": text})
        return [json.loads(line) for line in (await resp.text()).splitlines() if line]

    def offered(request) -> set[str]:
        return {t["function"]["name"] for t in request.get("tools") or []}

    PERMISSIONS.set_mode(arm.name, READ_ONLY)
    script.extend([("tool", MOVE, {"pose": "home"}), ("words", "I can't move the arm.")])
    await ask("move the arm to home")
    result = next(m["content"] for m in reversed(seen[-1]["messages"]) if m["role"] == "tool")
    assert "Read-only" in result and not app[TOOLS].right.calls.entries
    PERMISSIONS.set_mode(arm.name, "default")
    script.extend([("tool", MOVE, {"pose": "home"}), ("words", "Going home.")])
    await ask("Hey Jarvis, move the arm to home")
    assert offered(seen[-2]) >= {MOVE, HAND, LET_GO}
    result = next(m["content"] for m in reversed(seen[-1]["messages"]) if m["role"] == "tool")
    assert "moving to home" in result
    desk = app[BRAIN].chat.actions.desks[1]
    await asyncio.wait_for(desk.task, 30)
    assert desk.last == "at home"
    assert app[TOOLS].right.calls.entries[-1]["tool"] == "go_to_pose"
    # STOP while the AI thinks: no later move of the same question starts (issue #625)
    before = len(app[TOOLS].right.calls.entries)
    script.extend([("tool", MOVE, {"pose": "ready"}), ("words", "It stopped.")])
    began = MARKS.snapshot

    def then_stop():  # a STOP and its Resume between the question and its first tool
        before = began()
        MARKS.press(arm.name)
        MARKS.resume(arm.name)
        return before

    monkeypatch.setattr(MARKS, "snapshot", then_stop)
    await ask("move the arm to ready")
    monkeypatch.setattr(MARKS, "snapshot", began)
    result = next(m["content"] for m in reversed(seen[-1]["messages"]) if m["role"] == "tool")
    assert "STOP was pressed" in result and len(app[TOOLS].right.calls.entries) == before
