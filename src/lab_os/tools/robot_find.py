"""find_object and search_for_object (issue #692): an arm finds an object with all its cameras, as
a part of RobotTools.

- `find_object` looks with every camera of the arm at the same time, and moves nothing
  (lab_os.tools.find_object: the detector, then the colour). A `camera` limits it to one.
- `search_for_object` moves: only when no camera sees the object, the arm turns and looks at the
  other parts of the table with the wrist camera, until a camera sees it. Each move is a move tool's
  call, with its checks (STOP, the soft limits, the floor, one controller at a time).
- `last_look` (pick_at): over the object, the wrist camera looks once more and corrects the place
  before the arm goes down.
"""

import asyncio
import math
import time

import numpy as np

from lab_os.kinematics import IK_JOINTS
from lab_os.object_labels import load_words
from lab_os.tools import arm_camera, colour_search, table_map
from lab_os.tools import find_object as finder
from lab_os.tools.robot_rules import PREVIEW, Refused

SEARCH_S = 75.0  # the search ends after this (a program's call waits 90 s at most)
# The places the wrist camera looks from: (cm out from the base, cm up, tool angle), the arm then
# turned to each side. From 15 cm up, the camera sees about 25 × 30 cm of the table.
LOOKS = ((18.0, 15.0, 150.0), (14.0, 12.0, 165.0), (26.0, 15.0, 135.0))
PAN_STEP_DEG = 20.0
CELL_CM = 3.0  # the table in squares of this size: which ones a camera has seen
MIN_NEW = 4  # a look that shows fewer new squares than this is not worth a move
SEEN_PART = 0.95  # of the picture's height (the corrected one): the wrist camera's jaws are below…
JAWS_PART = finder.JAWS  # …this part, in the middle
MOVE_TRIES = 12  # move_joints calls for one move (each goes max_joint_change_deg at most)
LAST_LOOK_CM = 3.0  # the last look corrects a place by at most this much
LAST_LOOK_MIN_CM = 0.3  # less than this: no new move
NAMED_CM = 3.0  # a pick this near a place that find_object gave: the object of that name
ARM_JOINTS = (*IK_JOINTS, "wrist_roll")  # the joints a look moves (not the gripper)


class ColourOnly:
    """No object detector (its model isn't built): the words of config/labels.yaml, and no
    matches, so only the colour search finds things. `why`: the detector's error."""

    def __init__(self, why: str):
        self.names, self.why = load_words(), why

    def detect(self, jpeg: bytes) -> list[dict]:
        return []


class FindTools:
    """The find part of RobotTools (it uses the rest of RobotTools: its cameras, kinematics,
    limits and moves)."""

    named: list[tuple[str, float, float]] = []  # what find_object found last: (name, x, y)

    def _wrist(self) -> str | None:
        """The arm's wrist camera, when it is measured (`lab-os arm-cameras`)."""
        for c in self.cameras():
            if self._wrist_camera(c) is not None:
                return c
        return None

    def _reach(self) -> finder.Reach:
        """What the arm reaches, and where its links are now."""
        lim = self.arm.limits.get("shoulder_pan")
        pan = (-180.0, 180.0) if lim is None else (lim.low, lim.high)
        links = []
        if hasattr(self.kin, "frames") and not self._disconnected():
            frames = self.kin.frames(self._joints_now())
            links = [tuple(v * 100 for v in frames[j][0]) for j in ARM_JOINTS if j in frames]
        cm = tuple(self.profile.reach_cm) if getattr(self.profile, "reach_cm", None) else None
        return finder.Reach(cm, pan, links)

    async def _view(self, camera: str) -> finder.View | str:
        """One camera's picture, or why there is none."""
        try:
            shot = await self.camera_snapshot(camera, grid=False)
        except Refused as e:
            return str(e)
        return finder.View(camera, shot["image_jpeg"], self._map_of(camera))

    async def find_object(
        self, label: str, camera: str | None = None, arm: str | None = None
    ) -> dict:
        """Find an object by its name with all the arm's cameras at the same time (issue #692;
        read tier: nothing moves). `camera`: only this camera."""
        self._check_arm(arm)
        try:
            finder.check_label(label)
        except finder.NotFound as e:
            raise Refused(str(e)) from e
        cameras = [camera] if camera else self.cameras()
        if not cameras:
            raise Refused(f"{self.arm.name} has no camera in devices.yaml: give a camera's name")
        got = await asyncio.gather(*(self._view(c) for c in cameras))
        views = [v for v in got if isinstance(v, finder.View)]
        if not views:
            raise Refused("; ".join(f"{c}: {why}" for c, why in zip(cameras, got, strict=True)))
        try:
            detector = await asyncio.to_thread(self.detector)
        except FileNotFoundError as e:
            detector = ColourOnly(str(e))
        colours = colour_search.load()
        try:
            out = await asyncio.to_thread(
                finder.find, detector, views, label, colours, self._reach()
            )
        except finder.NotFound as e:
            raise Refused(str(e)) from e
        if isinstance(detector, ColourOnly):
            if not any(colours.named(w) for w in out["words"]):
                raise Refused(detector.why)
            out["detector"] = f"none ({detector.why}): found by the colour only"
        missing = {c: why for c, why in zip(cameras, got, strict=True) if isinstance(why, str)}
        if missing:
            out["no_picture"] = missing
        if len(views) == 1:
            out |= {"camera": views[0].camera}
        self.named = [
            (f["name"], f["table_cm"]["x"], f["table_cm"]["y"])
            for f in out["found"]
            if f.get("table_cm")
        ]
        return out

    # ---------- the search by movement ----------

    def _look_poses(self) -> list[dict]:
        """The joints of each place the wrist camera looks from."""
        seed = self._joints_now() | {
            j: v for j, v in self.poses.get("ready", {}).items() if j != "gripper"
        }
        seed["shoulder_pan"] = 0.0
        lim = self.arm.limits["shoulder_pan"]
        pans = np.arange(-180.0, 180.1, PAN_STEP_DEG)
        pans = pans[(pans >= lim.low + 3) & (pans <= lim.high - 3)]
        out = []
        for r, z, angle in LOOKS:
            q = self._reaches(seed, (r, 0.0, z), angle)
            if q is not None:
                out += [q | {"shoulder_pan": float(p)} for p in pans]
        return out

    def _cells(self) -> np.ndarray:
        """The middles of the table's squares that the arm reaches (n × 2, cm)."""
        reach = self._reach()
        lo, hi = reach.cm or (4.0, 38.0)
        g = np.arange(-hi, hi + 0.1, CELL_CM)
        xs, ys = np.meshgrid(g, g)
        cells = np.c_[xs.ravel(), ys.ravel()]
        keep = [reach.has(x, y) for x, y in cells]
        return cells[np.array(keep)] if len(cells) else cells

    @staticmethod
    def _visible(m: table_map.TableMap | None, cells: np.ndarray) -> np.ndarray:
        """Which squares a picture with this map shows well: not under the jaws, not at its
        edge."""
        if m is None or not len(cells):
            return np.zeros(len(cells), bool)
        uvw = np.c_[cells, np.ones(len(cells))] @ np.linalg.inv(np.array(m.homography)).T
        ahead = uvw[:, 2] > 1e-9
        px = uvw[:, :2] / np.where(ahead, uvw[:, 2], 1.0)[:, None]
        w, h = m.width_px, m.height_px
        inside = ahead & (px[:, 0] > 0.04 * w) & (px[:, 0] < 0.96 * w) & (px[:, 1] > 0.04 * h)
        inside &= px[:, 1] < SEEN_PART * h
        jaws = (px[:, 1] > JAWS_PART * h) & (np.abs(px[:, 0] - w / 2) < 0.3 * w)
        if m.lens is not None:
            inside &= m.lens.sees(np.where(inside[:, None], px, 0.0))
        return inside & ~jaws

    async def _go_to(self, q: dict) -> dict | None:
        """Move the arm to these joints: first all but shoulder_pan (it lifts and tilts where it
        is), then shoulder_pan (it turns at that height). None when it got there, or the move's
        result when it ended (STOP). Raises Refused when it can't (nothing more moved)."""
        others = {j: v for j, v in q.items() if j in ARM_JOINTS and j != "shoulder_pan"}
        for part in (others, {"shoulder_pan": q["shoulder_pan"]}):
            for _ in range(MOVE_TRIES):
                r = await self.call("move_joints", joints=part)
                if r.get("result") in ("stopped", "disconnected"):
                    return r
                if not any(c.startswith("went") for c in r.get("clipped", [])):
                    break
        return None

    async def search_for_object(self, label: str, arm: str | None = None) -> dict:
        """Find an object; only when no camera sees it, the arm turns and looks at the other parts
        of the table with the wrist camera (issue #692). Every move is a move_joints call."""
        self._check_arm(arm)
        self._need("move_to")
        if PREVIEW.get() is not None:
            raise Refused("search_for_object can't be previewed: it moves until it sees the object")
        first = await self.find_object(label)
        if first["count"] or _sure_far(first):
            return first | {"result": "found" if first["count"] else "out_of_reach", "looks": 0}
        wrist = self._wrist()
        if wrist is None or not self.kin:
            raise Refused(
                f"no camera sees the {label}, and {self.arm.name} has no measured wrist camera to "
                "search with (lab-os arm-cameras). Nothing moved."
            )
        self._check_can_move(arm)
        cam = arm_camera.load(wrist)
        cells = self._cells()
        seen = self._visible(self.wrist_maps.get(wrist), cells)
        poses = self._look_poses()
        shows = [self._visible(cam.map_at(self.kin, q), cells) for q in poses]
        end = time.monotonic() + SEARCH_S
        looks: list[dict] = []
        last = first
        while time.monotonic() < end:
            worth = _worth(poses, shows, seen, cells, self._joints_now(), _hint(last))
            if not worth or max(worth) <= 0:
                break
            best = int(np.argmax(worth))
            q = poses[best]
            shows[best] = np.zeros(len(cells), bool)  # never again from there
            try:
                ended = await self._go_to(q)
            except Refused as e:
                looks.append({"from_pan_deg": round(q["shoulder_pan"]), "refused": str(e)})
                continue
            if ended is not None:
                return {
                    "result": ended["result"],
                    "label": label,
                    "looks": len(looks),
                    "message": f"the search stopped: {ended.get('clipped', [''])[-1]}",
                }
            last = await self.find_object(label)
            seen |= self._visible(self.wrist_maps.get(wrist), cells)
            seen |= self._visible(cam.map_at(self.kin, self._joints_now()), cells)
            looks.append({"from_pan_deg": round(q["shoulder_pan"]), "found": last["count"]})
            if last["count"] or _sure_far(last):
                result = "found" if last["count"] else "out_of_reach"
                return last | {"result": result, "looks": len(looks)}
        part = round(100 * float(seen.mean())) if len(cells) else 0
        timed = time.monotonic() >= end
        return {
            "result": "not_found",
            "label": label,
            "looks": len(looks),
            "looked_at": looks,
            "seen_pct": part,
            "message": (
                f"no camera saw the {label}: the wrist camera looked from {len(looks)} places and "
                f"saw {part} % of the table that the arm reaches"
                + (f" (the search ends after {SEARCH_S:g} s)" if timed else "")
                + f". {finder.LOOK_YOURSELF} If you do not see it either, ask the person where "
                "it is."
            ),
        }

    # ---------- the last look before a pick ----------

    async def last_look(self, x: float, y: float, label: str | None) -> dict:
        """Over the object at (x, y) cm, the wrist camera looks again: {"x_cm", "y_cm"} of the
        object it sees there (its middle), and how far that is from (x, y); or {"note"} why not."""
        wrist = self._wrist()
        if wrist is None:
            return {"note": "no measured wrist camera"}
        name = label or next(
            (n for n, nx, ny in self.named if math.hypot(nx - x, ny - y) <= NAMED_CM), None
        )
        if not name:
            return {"note": "no name for the object (give pick_at its label)"}
        try:
            r = await self.call("find_object", label=name, camera=wrist)
        except Refused as e:
            return {"note": str(e)}
        near = [f["table_cm"] for f in r["found"] if f.get("table_cm")]
        if not near:
            return {"label": name, "note": f"the wrist camera does not see the {name} there"}
        p = min(near, key=lambda p: math.hypot(p["x"] - x, p["y"] - y))
        off = math.hypot(p["x"] - x, p["y"] - y)
        if off > LAST_LOOK_CM:
            return {
                "label": name,
                "note": f"the wrist camera sees a {name} {off:.1f} cm away: not corrected",
            }
        return {"label": name, "x_cm": p["x"], "y_cm": p["y"], "moved_cm": round(off, 1)}


def _worth(poses, shows, seen, cells, now: dict, hint) -> list[float]:
    """How much each place to look from shows that no picture showed yet, for the turn it takes."""
    out = []
    for q, show in zip(poses, shows, strict=True):
        new = int((show & ~seen).sum())
        if hint is not None and _shows(show, cells, hint):
            new += len(cells)  # a part of it was at the picture's edge: look there first
        turn = max(abs(q[j] - now.get(j, 0.0)) for j in ARM_JOINTS if j in q)
        out.append(new / (1 + turn / 60) if new >= MIN_NEW else 0.0)
    return out


def _sure_far(r: dict) -> bool:
    """The detector itself saw it out of the arm's reach (a colour patch alone can be anything:
    then the arm searches)."""
    return any(f["how"] == "detector" for f in r.get("out_of_reach", []))


def _hint(r: dict) -> tuple[float, float] | None:
    """A place where a match was cut off by the picture's edge: a look there tells."""
    for f in r.get("ignored", []):
        if f.get("cut_off") and f.get("table_cm"):
            return f["table_cm"]["x"], f["table_cm"]["y"]
    return None


def _shows(visible: np.ndarray, cells: np.ndarray, at: tuple[float, float]) -> bool:
    near = np.hypot(cells[:, 0] - at[0], cells[:, 1] - at[1]) < CELL_CM
    return bool((visible & near).any())
