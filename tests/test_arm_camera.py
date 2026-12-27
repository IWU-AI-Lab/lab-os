"""The arm cameras' lens and place (issue #691), with calculated pictures: a known lens and a known
camera position, and the places that come back. No camera and no arm."""

import functools
import io
import json

import numpy as np
import pytest
from PIL import Image

from lab_os.kinematics import on_table, so101_kinematics
from lab_os.motion_rules import MotionRules
from lab_os.robots.fake import FakeArm
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.tools import arm_camera, arm_camera_setup, table_map
from lab_os.tools import find_object as finder
from lab_os.tools import lens as lenses
from lab_os.tools import robot as robot_tools
from lab_os.tools.arm_camera import ArmCamera, Sheet, Shot
from lab_os.tools.lens import FISHEYE, NORMAL, Lens, NoFit
from lab_os.tools.robot import Refused, RobotTools

SIZE = (1280, 960)
LENS = Lens(FISHEYE, *SIZE, (1100.0, 1100.0), (690.0, 475.0), (-0.16, 0.34, -1.09, 1.18))
BENT = Lens(NORMAL, *SIZE, (1105.0, 1105.0), (650.0, 485.0), (-0.4, 0.25, 0.0, 0.0, -0.08))
SHEET = Sheet(27.0, 7.0, 3.0)
KIN = on_table(so101_kinematics(), -1.6)
JOINTS = arm_camera.WRIST_JOINTS
# so101-white over the sheet, as measured on 2026-12-08
POSES = [
    (-9.6, -52.3, 34.2, 80.8, 119.6),
    (-9.7, -52.3, 33.5, 80.7, 87.7),
    (-22.6, -47.8, 31.5, 78.8, 71.0),
    (-2.5, -25.7, -1.3, 90.2, 109.4),
    (12.6, -41.4, 20.5, 79.9, 119.6),
    (17.2, -41.1, 27.3, 79.9, 100.5),
    (4.7, -43.9, 28.9, 85.2, 75.6),
    (-13.5, -37.8, 25.5, 87.6, 51.4),
    (-25.8, -33.5, 22.5, 85.5, 109.4),
    (-18.8, -39.6, 24.7, 91.6, 134.5),
    (8.8, -42.0, 26.5, 91.6, 120.3),
    (-6.9, -40.4, 27.4, 91.5, 87.7),
    (-1.9, -46.5, 29.4, 88.4, 31.4),
    (-10.8, -35.0, 22.3, 86.2, 11.7),
    (-8.3, -18.9, 8.8, 86.4, 39.6),
    (3.8, -27.5, 10.8, 86.5, 139.4),
]


def _corners():
    pytest.importorskip("cv2")
    return table_map.corners_cm()


def _camera(mount, lens=LENS, arm="fake-arm", **more):
    where = {
        "turn": (0.025, -3.077, -0.709),
        "place_cm": (0.44, -6.78, -0.54),
    }
    if mount == arm_camera.FIXED:  # 54 cm up behind the arm, looking forward and down
        where = {"turn": (-2.055, 1.894, -0.376), "place_cm": (2.5, 11.4, 53.7)}
    return ArmCamera(
        camera=f"{arm}-cam-{'wrist' if mount == arm_camera.WRIST else 'stand'}",
        arm=arm,
        mount=mount,
        lens=lens,
        pictures=20,
        error_mm=1.0,
        lens_error_px=0.3,
        when="2026-12-08T21:00:00",
        **(where | more),
    )


def _joints(pose):
    return dict(zip(JOINTS, pose, strict=True)) | {"gripper": 16.0}


def _seen(lens, rot, place, points):
    """Places (n × 3) in the camera's own picture: pixels, and which are in it."""
    p = (points - place) @ rot
    px = lens.pixels(p[:, :2] / p[:, 2:])
    inside = (px > 0).all(1) & (px < SIZE).all(1) & (p[:, 2] > 0)
    return px, np.flatnonzero(inside)


def _shots(cam, sheet=SHEET, noise=0.1):
    rng = np.random.default_rng(1)
    corners = _corners()
    points = sheet.places(corners - corners[0])
    out = []
    for pose in POSES:
        joints = _joints(pose)
        px, ids = _seen(cam.lens, *cam.pose_at(KIN, joints), points)
        if len(ids) >= table_map.MIN_CORNERS:
            out.append(Shot(joints, px[ids] + rng.normal(0, noise, (len(ids), 2)), ids))
    return out


# ---------- the lens ----------


@pytest.mark.parametrize("lens", [LENS, BENT])
def test_pixels_and_rays_round_trip_to_the_pictures_edge(lens):
    px = np.array([[640, 480], [3, 4], [1277, 5], [2, 955], [1275, 950], [100, 500]], float)
    assert lens.pixels(lens.rays(px)) == pytest.approx(px, abs=0.01)
    assert lens.works()


def test_the_corrected_picture_keeps_every_pixel_and_makes_lines_straight():
    edge = np.array([[0, 0], [1280, 0], [0, 960], [1280, 960], [640, 0], [0, 480]], float)
    at = LENS.to_corrected(edge)
    assert (at > -0.5).all() and (at[:, 0] < 1280.5).all() and (at[:, 1] < 960.5).all()
    line = np.stack([np.linspace(-0.5, 0.45, 30), np.linspace(0.3, 0.35, 30)], -1)  # straight rays
    bent, straight = LENS.pixels(line), LENS.to_corrected(LENS.pixels(line))

    def off(p):
        return np.abs(p[:, 1] - np.polyval(np.polyfit(p[:, 0], p[:, 1], 1), p[:, 0])).max()

    assert off(bent) > 3 and off(straight) < 0.05


def test_a_lens_that_folds_the_picture_does_not_work():
    folds = Lens(NORMAL, *SIZE, (900.0, 900.0), (640.0, 480.0), (-1.2, 0.0, 0.0, 0.0, 0.0))
    assert not folds.works()


def _views(lens, bend_cm, n=40):
    """Pictures of the sheet held by hand all over the picture, bent by up to `bend_cm`."""
    rng = np.random.default_rng(2)
    corners = _corners()
    mid, half = corners.mean(0), np.ptp(corners, axis=0)[:2] / 2
    x, y = ((corners - mid)[:, :2] / half).T
    views = []
    while len(views) < n:
        a, b = rng.uniform(0, bend_cm, 2)
        sheet = corners - mid
        sheet[:, 2] = -a * x * x - b * y * y
        rot = lenses.turn(rng.uniform(-0.6, 0.6, 3))
        z = rng.uniform(40, 58)
        place = np.array([rng.uniform(-0.5, 0.5) * z, rng.uniform(-0.35, 0.35) * z, z])
        px, ids = _seen(lens, np.eye(3), np.zeros(3), sheet @ rot.T + place)
        if len(ids) >= lenses.MIN_VIEW_CORNERS:
            views.append((px[ids] + rng.normal(0, 0.1, (len(ids), 2)), ids))
    return lenses.pick_views(views)


def test_the_lens_comes_back_from_pictures_of_a_bent_sheet():
    got = lenses.fit(_views(LENS, 0.25), _corners(), SIZE)
    assert got.lens.focal_px == pytest.approx(LENS.focal_px, rel=0.015)
    # a fit for a flat sheet puts the centre far off here: the real stand camera's by 140 pixels
    assert got.lens.centre_px == pytest.approx(LENS.centre_px, abs=15)
    assert got.error_px < 0.3 and set(got.errors_px) == {NORMAL, FISHEYE}


def test_too_few_pictures_for_a_lens():
    with pytest.raises(NoFit, match="need 8"):
        lenses.fit(_views(LENS, 0.0, n=5), _corners(), SIZE)


def test_the_same_picture_twice_counts_once():
    v = _views(LENS, 0.0, n=3)
    assert len(lenses.pick_views([*v, (v[0][0] + 0.2, v[0][1])])) == len(v)
    one_line = (np.zeros((8, 2)), np.arange(0, 32, 4) % 24)  # every corner in one column
    assert lenses.pick_views([one_line]) == []


# ---------- where the cameras are ----------


def test_the_wrist_cameras_place_comes_back():
    real = _camera(arm_camera.WRIST)
    got, sheet = arm_camera.fit_wrist("w", "fake-arm", LENS, KIN, _shots(real), _corners())
    assert got.mount == arm_camera.WRIST and got.error_mm < 1.5
    assert (sheet.x_cm, sheet.y_cm) == pytest.approx((27.0, 7.0), abs=0.3)
    assert sheet.turn_deg == pytest.approx(3.0, abs=1.5)
    # at a pose and a place that the pictures did not have: a cube's place, 2.5 cm off the sheet's
    joints = _joints((0.4, 15.1, -15.5, 91.6, 87.4))
    at = np.array([[27.0, 2.0, 0.0]])
    px, inside = _seen(LENS, *real.pose_at(KIN, joints), at)
    assert len(inside) == 1
    m = got.map_at(KIN, joints)
    assert m.to_table(*LENS.to_corrected(px)[0]) == pytest.approx((27.0, 2.0), abs=0.5)


def test_a_tilted_wrist_is_measured_and_the_places_are_the_gripper_points():
    real = _camera(arm_camera.WRIST, roll_tilt_deg=(-4.0, 0.0))
    shots = _shots(real)
    got, sheet = arm_camera.fit_wrist("w", "fake-arm", LENS, KIN, shots, _corners())
    assert got.roll_tilt_deg[0] == pytest.approx(-4.0, abs=1.0)
    errors = arm_camera.wrist_errors_mm(got, KIN, shots, sheet, _corners())
    assert arm_camera.rms(errors) < 3.0


def test_too_few_wrist_pictures():
    with pytest.raises(NoFit, match="need 8"):
        shots = _shots(_camera(arm_camera.WRIST))[:4]
        arm_camera.fit_wrist("w", "fake-arm", LENS, KIN, shots, _corners())


def test_the_stand_cameras_place_comes_back_also_far_from_the_sheet():
    real, corners = _camera(arm_camera.FIXED), _corners()
    rot, place = lenses.turn(real.turn), np.array(real.place_cm)
    px, ids = _seen(LENS, rot, place, SHEET.places(corners - corners[0]))
    got = arm_camera.fit_fixed("s", "fake-arm", LENS, px[ids], ids, SHEET, corners)
    assert got.error_mm < 0.5 and got.place_cm == pytest.approx(real.place_cm, abs=0.3)
    m = got.map()
    for x, y in ((25.0, 0.0), (40.0, 20.0), (25.0, 30.0)):
        at, inside = _seen(LENS, rot, place, np.array([[x, y, 0.0]]))
        assert len(inside) == 1
        u, v = LENS.to_corrected(at)[0]
        assert m.to_table(u, v) == pytest.approx((x, y), abs=0.2)
        assert m.to_table(u / 2, v / 2, 640) == pytest.approx((x, y), abs=0.2)
        assert m.to_pixels(x, y) == pytest.approx((u, v), abs=2)


def test_save_and_load_and_the_old_map_without_a_measurement():
    for mount in (arm_camera.FIXED, arm_camera.WRIST):
        c = _camera(mount, **({"roll_tilt_deg": (1.0, 2.0)} if mount == arm_camera.WRIST else {}))
        assert arm_camera.load(c.camera) is None
        arm_camera.save(c)
        assert arm_camera.load(c.camera) == c
    stand, wrist = "fake-arm-cam-stand", "fake-arm-cam-wrist"
    assert table_map.load(stand).lens == LENS
    assert table_map.load(wrist) is None  # a new map for each picture
    old = table_map.TableMap(
        stand, np.eye(3).tolist(), 640, 480, (29.0, 5.25), 35.0, 24, 0.4, "2026-11-24T16:09:42"
    )
    table_map.save(old)
    assert table_map.load(stand).lens == LENS  # the measured one comes first
    arm_camera.path(stand).write_text("not: [a camera")
    assert table_map.load(stand) == old and old.corrected(b"as it is") == b"as it is"


# ---------- the tools ----------


def _dot(px, size=SIZE):
    """The camera's own picture: grey, with a white dot at a pixel."""
    u, v = np.meshgrid(np.arange(size[0]), np.arange(size[1]))
    on = (u - px[0]) ** 2 + (v - px[1]) ** 2 < 36
    out = io.BytesIO()
    Image.fromarray(np.where(on, 255, 60).astype(np.uint8)).convert("RGB").save(out, "JPEG")
    return out.getvalue()


def _find_dot(jpeg):
    a = np.asarray(Image.open(io.BytesIO(jpeg)).convert("L"), dtype=float)
    v, u = np.nonzero(a > 160)
    return float(u.mean()), float(v.mean()), a.shape[1]


@pytest.fixture
def tools(monkeypatch):
    pytest.importorskip("cv2")
    from lab_os import devices

    arm = FakeArm()
    arm.connect()
    arm.joints = _joints(POSES[1])
    loop = TeleopLoop(arm=arm, inputs=InputState())
    t = RobotTools(loop, MotionRules((), True), {"ws": None}, poses={}, table_z_cm=-1.6)
    monkeypatch.setattr(devices, "camera_device", lambda cam: "/dev/video-fake")
    for mount in (arm_camera.FIXED, arm_camera.WRIST):
        arm_camera.save(_camera(mount))
    return t


@pytest.mark.parametrize("width_px", [640, 1280])
async def test_a_pixel_of_the_stand_picture_that_the_ai_got(tools, monkeypatch, width_px):
    cam = _camera(arm_camera.FIXED)
    rot, place = lenses.turn(cam.turn), np.array(cam.place_cm)
    px, _ = _seen(LENS, rot, place, np.array([[40.0, 20.0, 0.0]]))
    monkeypatch.setattr(robot_tools, "grab_jpeg", lambda path, w, name: _dot(px[0]))
    shot = await tools.camera_snapshot(cam.camera, width_px=width_px, grid=False)
    u, v, w = _find_dot(shot["image_jpeg"])
    assert w == width_px
    r = await tools.table_point(cam.camera, u, v, width_px)
    assert (r["table_cm"]["x"], r["table_cm"]["y"]) == pytest.approx((40.0, 20.0), abs=0.3)
    grid = await tools.camera_snapshot(cam.camera, width_px=width_px)
    assert "yellow lines = x" in grid["table_grid"] and "each labelled" not in grid["table_grid"]


async def test_the_wrist_picture_keeps_its_places_when_the_arm_moves_on(tools, monkeypatch):
    cam = _camera(arm_camera.WRIST)
    at = np.array([[22.0, 3.0, 0.0]])
    px, inside = _seen(LENS, *cam.pose_at(KIN, tools.arm.read_joints()), at)
    assert len(inside) == 1
    monkeypatch.setattr(robot_tools, "grab_jpeg", lambda path, w, name: _dot(px[0]))
    with pytest.raises(Refused, match="take a picture"):
        await tools.table_point(cam.camera, 300, 200)
    shot = await tools.camera_snapshot(cam.camera, grid=False)
    u, v, _ = _find_dot(shot["image_jpeg"])
    tools.arm.joints = _joints(POSES[4])  # the picture is of the pose before
    r = await tools.table_point(cam.camera, u, v)
    assert (r["table_cm"]["x"], r["table_cm"]["y"]) == pytest.approx((22.0, 3.0), abs=0.3)
    grid = await tools.camera_snapshot(cam.camera)
    assert "each labelled" in grid["table_grid"] and "this picture only" in grid["table_grid"]


async def test_no_places_when_the_arm_moves_during_the_picture(tools, monkeypatch):
    def grab(path, w, name):
        tools.arm.joints = _joints(POSES[4])
        return _dot((640, 480))

    monkeypatch.setattr(robot_tools, "grab_jpeg", grab)
    shot = await tools.camera_snapshot("fake-arm-cam-wrist")
    assert shot["image_jpeg"] and "the arm moved" in shot["table_grid"]
    with pytest.raises(Refused, match="take another one"):
        await tools.table_point("fake-arm-cam-wrist", 300, 200)


async def test_another_arms_wrist_camera_has_no_places(tools, monkeypatch):
    arm_camera.save(_camera(arm_camera.WRIST, arm="other-arm"))
    monkeypatch.setattr(robot_tools, "grab_jpeg", lambda path, w, name: _dot((640, 480)))
    shot = await tools.camera_snapshot("other-arm-cam-wrist")
    assert "no table map" in shot["table_grid"]
    with pytest.raises(Refused, match="no table map"):
        await tools.table_point("other-arm-cam-wrist", 300, 200)


def test_an_object_in_the_wrist_picture_is_placed_by_its_middle():
    """A 2.5 cm cube, seen from above and beside it: its whole outline's box."""
    cam, joints = _camera(arm_camera.WRIST), _joints((0.4, 15.1, -15.5, 91.6, 87.4))
    s = 1.25
    cube = [(27 + a, 2 + b, z) for a in (-s, s) for b in (-s, s) for z in (0.0, 2.5)]
    px, inside = _seen(LENS, *cam.pose_at(KIN, joints), np.array(cube))
    assert len(inside) == 8
    at = LENS.to_corrected(px)
    (x1, y1), (x2, y2) = at.min(0), at.max(0)
    box = {"x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1}
    place = finder.table_place(box, cam.map_at(KIN, joints), 1280)
    assert (place["x"], place["y"]) == pytest.approx((27.0, 2.0), abs=0.8)
    assert 2.0 < place["width_cm"] < 4.5


# ---------- the guided command ----------


@functools.cache
def _all_rays(lens):
    u, v = np.meshgrid(np.arange(SIZE[0]), np.arange(SIZE[1]))
    rays = lens.rays(np.stack([u, v], -1).reshape(-1, 2).astype(float))
    return np.c_[rays, np.ones(len(rays))]


def _picture(lens, rot, place, sheet=None):
    """A calculated JPEG of the sheet on the table, in the camera's own picture."""
    import cv2

    per_cm, margin = 20, 70  # the drawn sheet: 20 pixels for each cm
    board = table_map.board_image(int(3.5 * per_cm), margin)
    sheet = sheet or SHEET
    d = _all_rays(lens) @ rot.T
    t = np.where(d[:, 2] < -1e-6, -place[2] / np.minimum(d[:, 2], -1e-6), 1e6)
    at = place + d * t[:, None] - (sheet.x_cm, sheet.y_cm, 0)
    on = at @ (arm_camera.about_z(sheet.turn_deg) @ arm_camera.SHEET_AXES)  # cm from corner 0
    px = ((on[:, :2] + 3.5) * per_cm + margin - 0.5).reshape(SIZE[1], SIZE[0], 2)
    px = np.clip(px, -100, 5000).astype(np.float32)
    image = cv2.remap(board, px[..., 0], px[..., 1], cv2.INTER_LINEAR, borderValue=230)
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()


def test_the_guided_command_takes_the_pictures_and_measures_the_wrist(tmp_path, monkeypatch):
    """The builder's part is a list of poses and places; a pose with the arm moving, and the same
    pose again, take no picture. Then the wrist camera comes back from the folder."""
    pytest.importorskip("cv2")
    n = 9
    monkeypatch.setattr(arm_camera_setup, "WRIST_PICTURES", n)
    monkeypatch.setattr(arm_camera_setup, "STAND_PICTURES", 2)
    wrist, stand = _camera(arm_camera.WRIST), _camera(arm_camera.FIXED)
    rot, place = lenses.turn(stand.turn), np.array(stand.place_cm)
    poses = [p for p in POSES if p[4] > 60]
    reads: list[dict] = []
    for p in poses:
        moving = _joints(p) | {"shoulder_pan": p[0] + 2}
        reads += [_joints(p), moving, _joints(p), _joints(p), _joints(p), _joints(p)]
    now = {"joints": reads[0], "places": [SHEET, Sheet(35.0, 15.0, 3.0), Sheet(35.0, 15.0, 3.0)]}

    def joints():
        now["joints"] = reads.pop(0)
        return now["joints"]

    def picture(camera):
        if camera.endswith("wrist"):
            return _picture(LENS, *wrist.pose_at(KIN, now["joints"]))
        return _picture(LENS, rot, place, now["places"][0])

    waits = []

    def wait(s):
        waits.append(s)
        if s == 0.7 and len(now["places"]) > 1:  # after a stand picture: the next place
            now["places"].pop(0)

    said: list[str] = []
    arm_camera_setup.take_pictures(
        tmp_path, "fake-arm", joints, picture, 35.0, lambda q: "", said.append, wait
    )
    rows = (tmp_path / "wrist" / "joints.jsonl").read_text().splitlines()
    assert len(rows) == n == len(list((tmp_path / "wrist").glob("*.jpg")))
    assert all(json.loads(r)["after"]["held"] for r in rows)
    assert "  The arm moves. Hold it still." in said
    assert "  Good. Move the arm to another place." in said
    assert f"Picture {n} of {n} is good" in "\n".join(said)
    assert (tmp_path / arm_camera_setup.TABLE_PICTURE).exists()
    assert len(list((tmp_path / "stand").glob("*.jpg"))) == 2
    shots, views, size = arm_camera_setup.read_wrist(tmp_path / "wrist", 35.0)
    assert len(shots) == n and size == SIZE and len(views) == n
    got, sheet = arm_camera.fit_wrist("w", "fake-arm", LENS, KIN, shots, _corners())
    assert got.error_mm < 3 and (sheet.x_cm, sheet.y_cm) == pytest.approx((27, 7), abs=0.6)


def test_only_measured_joints_count(tmp_path):
    """While the brain drives, its numbers are the angles it told the motors: not `held`."""
    pytest.importorskip("cv2")
    cam, joints = _camera(arm_camera.WRIST), _joints(POSES[1])
    (tmp_path / "a.jpg").write_bytes(_picture(LENS, *cam.pose_at(KIN, joints)))
    rows = [
        {"picture": "a.jpg", "before": {"joints": joints, "held": h}, "after": s}
        for h, s in (
            (False, {"joints": joints, "held": False}),
            (True, {"joints": joints | {"elbow_flex": 40.0}, "held": True}),
            (True, {"joints": joints, "held": True}),
        )
    ]
    (tmp_path / "joints.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    shots, views, _ = arm_camera_setup.read_wrist(tmp_path, 35.0)
    assert len(shots) == 1 and len(views) == 1


def test_the_table_map_command_keeps_the_lens():
    import cv2

    cam = _camera(arm_camera.FIXED)
    here = Sheet(27.0, 7.0, 0.0)
    jpeg = _picture(LENS, lenses.turn(cam.turn), np.array(cam.place_cm), here)
    frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    moved = arm_camera_setup.locate_again(cam, frame, (28.0, 7.0), 35.0)  # the sheet's new place
    assert moved.lens == cam.lens
    assert moved.place_cm == pytest.approx(np.array(cam.place_cm) + (1, 0, 0), abs=0.6)


def test_the_green_arm_is_refused(capsys):
    assert arm_camera_setup.run("so101-green") == 1
    assert "training set" in capsys.readouterr().out
    assert arm_camera_setup.run("xarm1") == 1
