"""An arm's two measured cameras (issue #691): the lens, and where the camera is. From both comes a
`TableMap` for the corrected picture: pixels → the table's cm, as for `lab-os table-map`.

- The **stand** camera stands still: its place in the arm's frame gives one map.
- The **wrist** camera is fixed to the gripper. With its place there and the joint angles at the
  moment of a picture, each picture gets its own map (`map_at`).

`lab-os arm-cameras` (lab_os.tools.arm_camera_setup) measures both. Units: cm and the arm's frame
(x forward, y left, z up from the table), as everywhere in the robot tools.

**Two corrections of the wrist (measured on so101-white, docs/dev/GOTCHAS.md, 2026-12-08):**
`roll_tilt_deg`: the wrist_roll axis isn't quite where the model has it, which turns the camera. And
`arm_frame`: the model knows the gripper point better than the camera's turn, so the sheet's place
is taken from the gripper point. A place that comes out is where `move_to` brings the gripper.
"""

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

import numpy as np
import yaml

from lab_os import config
from lab_os.tools import table_map
from lab_os.tools.lens import Lens, NoFit, turn
from lab_os.tools.table_map import TableMap

FIXED, WRIST = "fixed", "wrist"
WRIST_FRAME = "wrist_roll"  # the joint whose frame is the gripper's body (kinematics `frames`)
WRIST_JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")
JOINT_DEG = 0.5  # how exact a joint's reading is (play and bending)
TILT_DEG = 4.0  # how much the wrist_roll axis may be off
PIXEL = 1.0
MIN_SHOTS = 8
FLAT_DEG, FLAT_CM, MIN_FLAT = 1.0, 0.35, 8  # sheets that lie flat on something of one height
NORMAL_DEG = 0.15  # how exact the table's direction from those is
# The sheet's axes (x across, y down, z into it) in the arm's: it points away from the arm
SHEET_AXES = np.array([[0.0, -1, 0], [-1, 0, 0], [0, 0, -1]])


@dataclass(frozen=True)
class ArmCamera:
    camera: str
    arm: str
    mount: str  # FIXED (the stand) or WRIST
    lens: Lens
    turn: tuple[float, float, float]  # the camera's axes (x right, y down, z ahead), a rotation
    #   vector in radians: in the arm's frame, or (wrist) in the gripper's
    place_cm: tuple[float, float, float]  # in the same frame
    pictures: int
    error_mm: float  # the usual miss on the table over those pictures
    lens_error_px: float
    when: str
    roll_tilt_deg: tuple[float, float] = (0.0, 0.0)  # wrist only
    arm_frame: tuple[float, float, float] = (0.0, 0.0, 0.0)  # wrist only: x, y (cm), turn (deg)

    def map(self) -> TableMap:
        """The map of a camera that stands still."""
        return self._map(turn(self.turn), np.array(self.place_cm))

    def map_at(self, kin, joints: dict[str, float]) -> TableMap | None:
        """The map of the wrist camera's picture at these joints (`kin`: the arm's kinematics, z
        from the table). None: the camera doesn't look at the table."""
        rot, place = self.pose_at(kin, joints)
        if place[2] <= 0 or (rot @ (0, 0, 1))[2] >= 0:
            return None
        return self._map(rot, place)

    def pose_at(self, kin, joints: dict[str, float]) -> tuple[np.ndarray, np.ndarray]:
        """Where the wrist camera is at these joints: its axes and its place in the arm's frame."""
        rot, place = _pose(_frame(kin, joints), self.turn, self.place_cm, self.roll_tilt_deg)
        x, y, deg = self.arm_frame
        g = about_z(deg)
        return g @ rot, g @ place + (x, y, 0.0)

    def _map(self, rot: np.ndarray, place: np.ndarray) -> TableMap:
        out = rot.T  # the arm's axes → the camera's
        h = np.linalg.inv(
            self.lens.view_matrix() @ np.column_stack([out[:, 0], out[:, 1], -out @ place])
        )
        return TableMap(
            camera=self.camera,
            homography=[[float(v) for v in row] for row in h],
            width_px=self.lens.width_px,
            height_px=self.lens.height_px,
            origin_cm=(0.0, 0.0),
            square_mm=table_map.SQUARE_MM,
            corners=0,
            worst_mm=self.error_mm,
            when=self.when,
            lens=self.lens,
            **{"camera_cm" if self.mount == WRIST else "stand_cm": tuple(map(float, place))},
        )


def about_z(deg: float) -> np.ndarray:
    return turn((0.0, 0.0, math.radians(deg)))


def _frame(kin, joints: dict[str, float]) -> tuple[np.ndarray, np.ndarray, float]:
    """The gripper's body at these joints: its axes, its place (cm) and wrist_roll (degrees)."""
    p, r = kin.frames(joints)[WRIST_FRAME]
    return np.array(r), np.array(p) * 100, joints.get(WRIST_FRAME, 0.0)


def _pose(frame, cam_turn, cam_place, tilt_deg) -> tuple[np.ndarray, np.ndarray]:
    """The camera's axes and place, from the gripper's frame and the camera's place on it. The
    tilt is before wrist_roll's own turn (about its z), so it stays with the forearm."""
    r, p, roll = frame
    spin = about_z(roll)
    r = r @ spin.T @ turn(np.radians([*tilt_deg, 0.0])) @ spin
    return r @ turn(cam_turn), p + r @ np.asarray(cam_place, dtype=float)


# ---------- saving: one file per camera in the place's local/ folder (not in git) ----------


def path(camera: str) -> Path:
    return config.local_dir() / "arm-cameras" / f"{camera}.yaml"


def save(c: ArmCamera) -> Path:
    file = path(c.camera)
    file.parent.mkdir(parents=True, exist_ok=True)
    plain = {
        k: list(v) if isinstance(v, tuple) else v
        for k, v in asdict(c).items()
        if c.mount == WRIST or k not in ("roll_tilt_deg", "arm_frame")
    }
    plain["lens"] = {k: list(v) if isinstance(v, tuple) else v for k, v in plain["lens"].items()}
    head = (
        "# The camera's lens and place (lab-os arm-cameras; docs/guides/ai-control.md). Measure\n"
        "# again if the camera moved on its mount, or the arm's joint_offsets_deg or table_z_cm\n"
        "# in devices.yaml changed. Without this file, lab-os uses table-maps/ as before.\n"
    )
    file.write_text(head + yaml.safe_dump(plain, sort_keys=False))
    return file


def load(camera: str) -> ArmCamera | None:
    """The camera's measurement, or None if it has none (or the file is broken)."""
    file = path(camera)
    if not file.exists():
        return None
    try:
        d = yaml.safe_load(file.read_text())
        d = {k: tuple(v) if isinstance(v, list) else v for k, v in d.items()}
        return ArmCamera(**(d | {"lens": Lens(**d["lens"])}))
    except Exception:
        return None


# ---------- measuring ----------


@dataclass(frozen=True)
class Sheet:
    """Where the sheet's "Board origin" corner lies in the arm's frame, and its turn."""

    x_cm: float
    y_cm: float
    turn_deg: float

    def places(self, corners_cm: np.ndarray) -> np.ndarray:
        """The sheet's corners (n × 3, on the sheet, from corner 0) in the arm's frame."""
        return corners_cm @ (about_z(self.turn_deg) @ SHEET_AXES).T + (self.x_cm, self.y_cm, 0)


@dataclass(frozen=True)
class Shot:
    """One wrist picture of the sheet: the joints then, the pixels and the corners' numbers."""

    joints: dict[str, float]
    px: np.ndarray
    ids: np.ndarray


def _minimum(f: Callable[[np.ndarray], np.ndarray], x: np.ndarray, steps: int = 60) -> np.ndarray:
    """The x with the smallest sum of squares of f(x) (Levenberg-Marquardt)."""
    lam, h = 1e-3, 1e-6
    r = f(x)
    for _ in range(steps):
        j = np.stack([(f(x + d) - r) / h for d in np.eye(len(x)) * h], -1)
        a, b = j.T @ j, j.T @ r
        while True:
            dx = -np.linalg.solve(a + lam * np.diag(np.diag(a) + 1e-12), b)
            r2 = f(x + dx)
            if r2 @ r2 < r @ r or lam > 1e9:
                break
            lam *= 5
        if r2 @ r2 >= r @ r:
            break
        done = r @ r - r2 @ r2 < 1e-8 * (r @ r)
        x, r, lam = x + dx, r2, lam / 5
        if done:
            break
    return x


def _sheet_from_camera(corners: np.ndarray, rays: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The sheet's axes and corner 0 as the camera sees them (OpenCV's solvePnP)."""
    import cv2

    ok, r, t = cv2.solvePnP(corners, rays.reshape(-1, 1, 2).copy(), np.eye(3), None)
    if not ok:
        raise NoFit("a picture of the sheet doesn't fit a flat sheet")
    return turn(r.ravel()), t.ravel()


def fit_wrist(
    camera: str,
    arm: str,
    lens: Lens,
    kin,
    shots: list[Shot],
    corners_cm: np.ndarray,
    lens_error_px: float = 0.0,
) -> tuple[ArmCamera, Sheet]:
    """Where the wrist camera is on the gripper, and where the sheet lies, from pictures of the
    sheet at one place and the joint angles (measured, the arm standing still)."""
    if len(shots) < MIN_SHOTS:
        raise NoFit(
            f"{len(shots)} wrist pictures with the arm still show the sheet well enough (need "
            f"{MIN_SHOTS}, better 20)"
        )
    corners = corners_cm - corners_cm[0]
    frames = [_frame(kin, s.joints) for s in shots]
    seen = [_sheet_from_camera(corners[s.ids], lens.rays(s.px)) for s in shots]

    # A start: the sheet points straight away from the arm; the rest is then a linear problem.
    turns = [r.T @ SHEET_AXES @ c.T for (r, _, _), (c, _) in zip(frames, seen, strict=True)]
    u, _, vt = np.linalg.svd(np.mean(turns, 0))
    a = [np.hstack([r, -np.eye(3)]) for r, _, _ in frames]
    b = [-SHEET_AXES @ c.T @ t - p for (_, p, _), (c, t) in zip(frames, seen, strict=True)]
    start = np.linalg.lstsq(np.vstack(a), np.concatenate(b), rcond=None)[0]
    x = np.r_[rotation_vector(u @ vt), start[:3], start[3:5], 0.0, 0.0, 0.0]

    def misses(x: np.ndarray, frame, shot: Shot) -> np.ndarray:
        rot, place = _pose(frame, x[:3], x[3:6], x[9:11])
        p = (Sheet(*x[6:9]).places(corners[shot.ids]) - place) @ rot
        return (lens.pixels(p[:, :2] / p[:, 2:]) - shot.px).ravel()

    # A joint's error moves all corners of a picture together: weigh each picture by that.
    nudged = [
        [_frame(kin, s.joints | {j: s.joints.get(j, 0.0) + 0.1}) for j in WRIST_JOINTS]
        for s in shots
    ]
    for _ in range(3):
        weights = []
        for f, s, near in zip(frames, shots, nudged, strict=True):
            e = misses(x, f, s)
            j = np.stack([(misses(x, n, s) - e) / 0.1 for n in near], -1)
            cov = PIXEL**2 * np.eye(len(e)) + JOINT_DEG**2 * j @ j.T
            weights.append(np.linalg.inv(np.linalg.cholesky(cov)))

        def all_misses(x, weights=weights):
            each = zip(weights, frames, shots, strict=True)
            return np.concatenate([*(w @ misses(x, f, s) for w, f, s in each), x[9:11] / TILT_DEG])

        x = _minimum(all_misses, x)

    # The sheet's place by the gripper point: where the model has it, against where it really was
    # over the sheet (the point is at a fixed place in the camera's picture).
    tip_p, _ = kin.frames(shots[0].joints)["tip"]
    r0, p0, _ = frames[0]
    tip = (np.array(tip_p) * 100 - p0) @ r0  # on the gripper: the same for every pose
    tip_seen = (tip - x[3:6]) @ turn(x[:3])
    real = np.array([SHEET_AXES @ c.T @ (tip_seen - t) for c, t in seen])[:, :2]
    model = np.array([kin.fk(s.joints)[0] for s in shots])[:, :2] * 100
    m = (real - real.mean(0)).T @ (model - model.mean(0))
    deg = math.degrees(math.atan2(m[0, 1] - m[1, 0], m[0, 0] + m[1, 1]))
    if np.linalg.norm(real - real.mean(0), axis=1).max() < 2:  # one spot: the turn can't be told
        deg = float(x[8])
    at = model.mean(0) - about_z(deg)[:2, :2] @ real.mean(0)
    sheet = Sheet(float(at[0]), float(at[1]), deg)

    g = deg - float(x[8])
    shift = at - about_z(g)[:2, :2] @ x[6:8]
    got = ArmCamera(
        camera=camera,
        arm=arm,
        mount=WRIST,
        lens=lens,
        turn=tuple(float(v) for v in x[:3]),
        place_cm=tuple(float(v) for v in x[3:6]),
        pictures=len(shots),
        error_mm=0.0,
        lens_error_px=round(lens_error_px, 2),
        when=datetime.now().isoformat(timespec="seconds"),
        roll_tilt_deg=(float(x[9]), float(x[10])),
        arm_frame=(float(shift[0]), float(shift[1]), g),
    )
    errors = wrist_errors_mm(got, kin, shots, sheet, corners_cm)
    return replace(got, error_mm=round(rms(errors), 1)), sheet


def wrist_errors_mm(
    cam: ArmCamera, kin, shots: list[Shot], sheet: Sheet, corners_cm: np.ndarray
) -> list[float]:
    """How far the corners' places come out from where they lie, for each picture (mm)."""
    out = []
    for s in shots:
        m = cam.map_at(kin, s.joints)
        if m is None:
            out.append(math.inf)
            continue
        got = np.array([m.to_table(*p) for p in cam.lens.to_corrected(s.px)])
        want = sheet.places((corners_cm - corners_cm[0])[s.ids])[:, :2]
        out.append(rms(np.linalg.norm(got - want, axis=1)) * 10)
    return out


def fit_fixed(
    camera: str,
    arm: str,
    lens: Lens,
    px: np.ndarray,
    ids: np.ndarray,
    sheet: Sheet,
    corners_cm: np.ndarray,
    others: np.ndarray | None = None,
    lens_error_px: float = 0.0,
) -> ArmCamera:
    """Where a camera that stands still is, from one picture of the sheet on the table. `others`:
    the sheet's places in the pictures that measured the lens (`LensFit.poses`). Those that lay
    flat on one book give the table's direction better than the one sheet."""
    corners = corners_cm - corners_cm[0]
    rays = lens.rays(px)
    c, t = _sheet_from_camera(corners[ids], rays)
    flat = None if others is None else _flat_direction(c, t, others, corners_cm)
    want = sheet.places(corners[ids])
    down = about_z(sheet.turn_deg) @ SHEET_AXES  # the sheet's axes in the arm's frame
    rot = down @ c.T
    x = np.r_[rotation_vector(rot), np.array([sheet.x_cm, sheet.y_cm, 0]) - rot @ t]

    def misses(x: np.ndarray) -> np.ndarray:
        r = turn(x[:3])
        p = (want - x[3:]) @ r
        e = (lens.pixels(p[:, :2] / p[:, 2:]) - px).ravel() / 0.3
        if flat is None:
            return e
        return np.r_[e, (r @ flat - (0, 0, -1)) / math.radians(NORMAL_DEG)]

    x = _minimum(misses, x)
    got = ArmCamera(
        camera=camera,
        arm=arm,
        mount=FIXED,
        lens=lens,
        turn=tuple(float(v) for v in x[:3]),
        place_cm=tuple(float(v) for v in x[3:]),
        pictures=1 if others is None else 1 + len(others),
        error_mm=0.0,
        lens_error_px=round(lens_error_px, 2),
        when=datetime.now().isoformat(timespec="seconds"),
    )
    m = got.map()
    at = np.array([m.to_table(*p) for p in lens.to_corrected(px)])
    miss = rms(np.linalg.norm(at - want[:, :2], axis=1)) * 10
    return replace(got, error_mm=round(miss, 1))


def _flat_direction(
    c: np.ndarray, t: np.ndarray, others: np.ndarray, corners_cm: np.ndarray
) -> np.ndarray | None:
    """The table's "down" as the camera sees it, from the middles of the sheets that lay flat at
    one height (a plane through them). None: too few, or too near each other."""
    down = c[:, 2]
    axes = turn(others[:, :3])
    level = axes[:, :, 2] @ down > math.cos(math.radians(FLAT_DEG))
    middles = (axes @ corners_cm.mean(0) + others[:, 3:6])[level]
    if len(middles) < MIN_FLAT:
        return None
    depth = middles @ down
    middles = middles[np.abs(depth - np.median(depth)) < FLAT_CM]
    if len(middles) < MIN_FLAT:
        return None
    _, size, axes = np.linalg.svd(middles - middles.mean(0))
    if size[1] / math.sqrt(len(middles)) < 5:  # all on one line: it can still tip about it
        return None
    return axes[2] * np.sign(axes[2] @ down)


def rotation_vector(m: np.ndarray) -> np.ndarray:
    import cv2

    return cv2.Rodrigues(np.asarray(m, dtype=float))[0].ravel()


def rms(values) -> float:
    return float(np.sqrt(np.mean(np.square(values))))
