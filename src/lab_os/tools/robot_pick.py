"""pick_at (lab_os.tools.robot, quick job 117): the plan and the five steps of one
pick, as a part of RobotTools. Over the object, the wrist camera looks once more and corrects the
place before the arm goes down (issue #692, `FindTools.last_look`).

place_at (issue #709), its partner: the held object goes down at a place on the table or on a thing
there. The same distance from the gripper point to the object's middle as pick_at, the other way
round; the gripper opens only after the arm is at the place. Issue #733: the wrist turns only when
asked (`keep_direction` or `turn_deg`), by the shortest turn (the jaws look the same after 180°),
and turns back after the place; when the arm stops high above the place, the gripper stays closed.
"""

import math

from lab_os.kinematics import solve_ik
from lab_os.robots.base import JointLimit
from lab_os.teleop.mapping import soft_bounds
from lab_os.tools.robot_rules import (
    ANGLE_TOLERANCE_DEG,
    DOWN_DEG,
    LIMIT_MARGIN_DEG,
    PREVIEW,
    REACH_TOLERANCE_CM,
    Refused,
    angle_diff,
    check_finite,
)

PLACE_BELOW_MAX_CM = 15.0  # place_at: the tallest thing to put an object on
PLACE_ABOVE_MIN_CM = 2.0  # place_at: the lowest point above the place (the object's bottom clear)
TURN_CALLS_MAX = 12  # place_at: wrist turns, each within the per-call limit (12 × 30° = 360°)
TURNED_SAY_DEG = 5.0  # place_at: an object turned more than this from its direction: say so


def _axis_diff(a: float, b: float) -> float:
    """a - b for directions that look the same after 180° (the jaws), in -90..90."""
    return (a - b + 90.0) % 180.0 - 90.0


def _brief(r: dict) -> dict:
    """What a pick step's own result says that matters afterwards."""
    keep = ("off_by_cm", "message", "gripper_open_pct", "gripper_point_cm")
    return {k: r[k] for k in keep if k in r}


class PickTools:
    """The pick part of RobotTools (it uses the rest of RobotTools: its arm, kinematics,
    gripper, limits and moves)."""

    def _reaches(self, seed: dict, point_cm: tuple, angle: float) -> dict | None:
        """The joints that put the gripper point at `point_cm` with `angle`, or None."""
        bounds = {
            j: JointLimit(lo, hi)
            for j, (lo, hi) in soft_bounds(self.arm.limits, seed, LIMIT_MARGIN_DEG).items()
        }
        q = solve_ik(self.kin, seed, tuple(v / 100 for v in point_cm), angle, bounds, 120)
        (rx, ry, rz), ra = self.kin.fk(q)
        miss = math.dist(point_cm, (rx * 100, ry * 100, rz * 100))
        if miss > REACH_TOLERANCE_CM or abs(angle_diff(ra, angle)) > ANGLE_TOLERANCE_DEG:
            return None
        return q

    def _fixed_jaw_beside(
        self, current: dict, x_cm: float, y_cm: float, z_cm: float, angle: float = DOWN_DEG
    ):
        """Where the gripper point goes so the object at (x, y) stands between the open jaws: the
        profile's jaw_side_cm from it, against the moving jaw's opening direction (open_dir), at
        tool angle `angle`. Only grippers with open_dir on kinematics with frames (the SO-101's
        gripper point is on its fixed jaw); others aim at (x, y)."""
        side, open_dir = self.grip.jaw_side_cm, self.grip.open_dir
        if not hasattr(self.kin, "frames") or open_dir is None or not side:
            return x_cm, y_cm
        gx, gy = x_cm, y_cm
        for _ in range(3):  # the direction turns with shoulder_pan: settle it
            q = self._reaches(current, (gx, gy, z_cm), angle)
            if q is None:
                return gx, gy  # the checks below refuse it with their own sentence
            rot = self.kin.frames(q)["wrist_roll"][1]
            dx, dy = (sum(rot[i][k] * open_dir[k] for k in range(3)) for i in range(2))
            n = math.hypot(dx, dy)
            if n < 1e-6:
                return gx, gy
            gx = x_cm - side * dx / n
            gy = y_cm - side * dy / n
        return gx, gy

    def pick_plan(
        self, x_cm: float, y_cm: float, height_cm: float, seed: dict | None = None
    ) -> tuple[float, tuple, tuple] | None:
        """How pick_at takes the object at (x, y), starting from the joints `seed` (default: where
        the arm is): (tool angle, the point above it, the grip point), with the steepest of the
        profile's pick_angles_deg that reaches both points and keeps the arm above the floor.
        None: out of reach (quick job 117)."""
        current = seed or self._joints_now()
        g = self.grip
        for angle in g.pick_angles_deg:
            z_above = height_cm + g.pick_above_cm
            gx, gy = self._fixed_jaw_beside(current, x_cm, y_cm, z_above, angle)
            above = (gx, gy, z_above)
            grip = (gx, gy, max(height_cm - g.jaw_depth_cm, self.limits.min_z_cm))
            q_above = self._reaches(current, above, angle)
            q_grip = q_above and self._reaches(q_above, grip, angle)
            if q_grip and self._lowest_z_cm(q_grip) >= self.limits.min_z_cm - REACH_TOLERANCE_CM:
                return angle, above, grip
        return None

    async def pick_at(
        self,
        x_cm: float,
        y_cm: float,
        height_cm: float = 2.5,
        open_pct: float = 100.0,
        arm: str | None = None,
        label: str | None = None,
    ) -> dict:
        """Pick up the object standing at (x, y) on the table: open, go above it pointing
        down (tilted up to 60° when straight down can't reach it: `pick_plan`), go straight
        down as deep as the jaws reach (the profile's jaw_depth_cm below its top, never below
        the floor), close, lift. Every point is checked before anything moves; each step is logged
        (and shown on AI Control) before it moves. Above it, the wrist camera looks for the object
        (`label`, or the name find_object gave for that place) and corrects the place."""
        self._check_arm(arm)
        self._need("pick_at")
        self._check_can_move(arm)
        if not self.kin:
            raise Refused(f"no kinematics for the {self.arm.model} model; pick with move_joints")
        check_finite(x_cm=x_cm, y_cm=y_cm, height_cm=height_cm, open_pct=open_pct)
        g = self.grip
        lo_h, hi_h = g.pick_height_cm
        if not lo_h <= height_cm <= hi_h:
            raise Refused(
                f"height_cm {height_cm:g}: pick_at takes objects {lo_h:g}–{hi_h:g} cm tall"
            )
        plan = self.pick_plan(x_cm, y_cm, height_cm)
        if plan is None:
            tilt = DOWN_DEG - min(g.pick_angles_deg)
            raise Refused(
                f"can't reach ({x_cm:g}, {y_cm:g}) with the gripper pointing down or tilted up to "
                f"{tilt:g}°; nothing moved. Too near the base or too far out: pick something else "
                "or move it."
            )
        angle, above, grip = plan
        current = self._joints_now()
        (tx, ty, tz), _ = self.kin.fk(current)
        here = (tx * 100, ty * 100, tz * 100)
        far = math.dist(here, above)
        if far > self.limits.max_move_cm:
            raise Refused(
                f"the point above the object ({above[0]:.1f}, {above[1]:.1f}, {above[2]:.1f}) cm "
                f"is {far:.1f} cm from the gripper; pick_at starts within "
                f"{self.limits.max_move_cm:g} cm of it. Nothing moved: move_to near it first "
                f"(tool angle {angle:g}), then pick_at."
            )
        steps: list[dict] = []

        preview = PREVIEW.get() is not None
        if not preview:
            self.held = None  # a new pick: what it held before is gone

        async def step(n: int, say: str, tool: str, **args) -> dict:
            if not preview:
                self.calls.write("pick_at", {"step": f"{n}/5 {say}"}, "next", say)
            r = await self.call(tool, **args)
            steps.append({"step": f"{n}/5 {say}", "result": r.get("result")} | _brief(r))
            return r

        def ended(why: str, r: dict) -> dict:
            out = {"result": r.get("result"), "steps": steps, "message": why}
            if preview:
                return out | self._where(self._joints_now())
            return out | (r if self._disconnected() else self._where())

        r = await step(1, "open the gripper", "gripper", open_pct=open_pct)
        if r["result"] in ("stopped", "disconnected"):
            return ended(f"{r['result']} at step 1. Don't move again until the user says so.", r)
        looked: dict = {}
        moves = [(2, f"go above it, tool angle {angle:g}°", above), (3, "go straight down", grip)]
        while moves:
            n, say, (x, y, z) = moves.pop(0)
            r = await step(n, say, "move_to", x_cm=x, y_cm=y, z_cm=z, tool_angle_deg=angle)
            if r["result"] in ("stopped", "disconnected"):
                why = f"{r['result']} at step {n}. Don't move again until the user says so."
                return ended(why, r) | ({"last_look": looked} if looked else {})
            if r.get("off_by_cm", 0.0) > g.pick_off_cm:
                return ended(
                    f"step {n} ended {r['off_by_cm']} cm off, so the pick stopped there with the "
                    "gripper open. Look (wrist camera), then move_to and pick_at again.",
                    r,
                )
            if n == 2 and not preview and not looked:
                looked = await self.last_look(x_cm, y_cm, label)
                plan = self._corrected(looked, height_cm)
                if plan is not None:
                    angle, above, grip = plan
                    again = (
                        f"go above it again: the wrist camera saw it {looked['moved_cm']} cm off"
                    )
                    moves = [(2, again, above), (3, "go straight down", grip)]
        r = await step(4, "close the gripper", "gripper", open_pct=0)
        if r["result"] in ("stopped", "disconnected"):
            return ended(f"{r['result']} at step 4. Don't move again until the user says so.", r)
        x, y, z = above
        r = await step(5, "lift", "move_to", x_cm=x, y_cm=y, z_cm=z, tool_angle_deg=angle)
        if r["result"] in ("stopped", "disconnected"):
            return ended(f"{r['result']} at step 5. Don't move again until the user says so.", r)
        if preview:
            sim = PREVIEW.get()
            sim["held"] = self._holds(height_cm, grip[2], angle, self._joints_now())
            why = "every step can go; whether it holds the object shows only after the move"
            return ended(why, r) | {"result": "would_pick", "tool_angle_deg": angle}
        pct = r.get("gripper_open_pct", 0.0)
        held = pct > g.empty_close_pct  # issue #734: a thin object (a pen) stops just above it
        out = ended(
            f"holding something: the gripper stopped at {pct:.1f} % open (closed on nothing "
            f"reads {g.empty_close_pct:g} % or less). A thin object shows as a thin line between "
            "the jaws in the wrist picture; the stand camera shows if it left its place."
            if held
            else f"closed on nothing: the gripper shut all the way ({pct:.1f} % open): missed. "
            "Look with the cameras before trying again.",
            r,
        )
        out["result"] = "holding" if held else "missed"
        out["tool_angle_deg"] = angle
        if held:  # for place_at: how it holds the object
            self.held = self._holds(height_cm, grip[2], angle, self._joints_now())
        if looked:
            out["last_look"] = looked
        return out

    def _corrected(self, looked: dict, height_cm: float) -> tuple | None:
        """The plan for the place that the last look saw, when it moved enough and still
        reaches."""
        from lab_os.tools.robot_find import LAST_LOOK_MIN_CM

        if looked.get("moved_cm", 0.0) < LAST_LOOK_MIN_CM:
            return None
        plan = self.pick_plan(looked["x_cm"], looked["y_cm"], height_cm)
        if plan is None:
            looked["note"] = "the corrected place is out of reach: not used"
        return plan

    # ---------- putting down: place_at (issue #709) ----------

    def _yaw(self, joints: dict) -> float | None:
        """The direction the moving jaw opens, seen from above (degrees: 0 = x forward, 90 = y to
        the left). The held object turns with it. None without frames or open_dir, or when the
        jaws open straight up or down."""
        open_dir = self.grip.open_dir
        if not hasattr(self.kin, "frames") or open_dir is None:
            return None
        rot = self.kin.frames(joints)["wrist_roll"][1]
        dx, dy = (sum(rot[i][k] * open_dir[k] for k in range(3)) for i in range(2))
        if math.hypot(dx, dy) < 0.2:
            return None
        return math.degrees(math.atan2(dy, dx))

    def _holds(self, height_cm: float, hold_cm: float, angle: float, joints: dict) -> dict:
        """How the gripper holds an object, for place_at: its height, the gripper point's height
        above the object's bottom, the tool angle and the jaws' direction on the table."""
        return {
            "height_cm": height_cm,
            "hold_cm": hold_cm,
            "tool_angle_deg": angle,
            "yaw_deg": self._yaw(joints),
        }

    def _roll_for(self, joints: dict, want: float) -> float:
        """The wrist_roll that turns the jaws to `want` (degrees, seen from above) with the other
        joints as in `joints`: the shortest turn, as the jaws look the same after 180° (issue
        #733). Inside the soft limits; when it can't be, the nearest it can."""
        now = roll = joints["wrist_roll"]
        for _ in range(4):
            y0 = self._yaw(joints | {"wrist_roll": roll})
            y1 = self._yaw(joints | {"wrist_roll": roll + 1.0})
            if y0 is None or y1 is None:
                return now
            slope = angle_diff(y1, y0)  # about ±1: how the jaws turn with the wrist
            if abs(slope) < 0.2:
                return now
            step = _axis_diff(want, y0) / slope
            roll += step
            if abs(step) < 0.1:
                break
        lo, hi = soft_bounds(self.arm.limits, joints, LIMIT_MARGIN_DEG)["wrist_roll"]
        options = [roll + half * 180.0 for half in (-2, -1, 0, 1, 2)]
        inside = [r for r in options if lo <= r <= hi]
        if inside:
            return min(inside, key=lambda r: abs(r - now))
        nearest = min(options, key=lambda r: (abs(r - min(max(r, lo), hi)), abs(r - now)))
        return min(max(nearest, lo), hi)

    def place_plan(
        self,
        x_cm: float,
        y_cm: float,
        below_cm: float,
        hold: dict,
        turn_deg: float = 0.0,
        seed: dict | None = None,
    ) -> dict | None:
        """How place_at puts the held object down at (x, y) on a thing `below_cm` tall, starting
        from the joints `seed` (default: where the arm is): the wrist_roll (unchanged when `hold`
        has no "yaw_deg"; else the one that keeps the object's direction, plus `turn_deg`), the
        point above and the point to let go, at the tool angle it was picked at. The object's
        middle is the profile's jaw_side_cm from the gripper point, as in pick_at. The point above
        is the profile's pick_above_cm higher, or less (down to PLACE_ABOVE_MIN_CM) where that is
        out of reach: pointing straight down, an SO-101 reaches only about 9 cm high.
        None: out of reach."""
        current = seed or self._joints_now()
        angle = hold["tool_angle_deg"]
        z_down = below_cm + hold["hold_cm"]
        want = None if hold.get("yaw_deg") is None else hold["yaw_deg"] + turn_deg
        above_cm = self.grip.pick_above_cm
        while above_cm >= PLACE_ABOVE_MIN_CM - 1e-9:
            z_above = z_down + above_cm
            roll = current["wrist_roll"]
            for i in range(4):  # the wrist's turn and the arm's place depend on each other
                start = current | {"wrist_roll": roll}
                gx, gy = self._fixed_jaw_beside(start, x_cm, y_cm, z_above, angle)
                q_above = self._reaches(start, (gx, gy, z_above), angle)
                if q_above is None or want is None or i == 3:
                    break
                new = self._roll_for(q_above, want)
                if abs(new - roll) < 0.5:
                    break
                roll = new
            q_down = q_above and self._reaches(q_above, (gx, gy, z_down), angle)
            low = q_down and self._lowest_z_cm(q_down) < self.limits.min_z_cm - REACH_TOLERANCE_CM
            if q_down and not low:
                yaw = self._yaw(q_down)
                turned = None if want is None or yaw is None else round(_axis_diff(yaw, want), 1)
                return {
                    "roll": roll,
                    "above": (gx, gy, z_above),
                    "down": (gx, gy, z_down),
                    "turned_deg": turned,
                    "want_yaw": want,
                }
            above_cm -= 1.0
        return None

    def _placed_cm(self, r: dict) -> tuple[float, float] | None:
        """Where the object's middle is after a step, from the step's measured joints: the
        profile's jaw_side_cm from the gripper point, along the moving jaw's opening."""
        if "joints_deg" not in r or "gripper_point_cm" not in r:
            return None
        p = r["gripper_point_cm"]
        side, open_dir = self.grip.jaw_side_cm, self.grip.open_dir
        if not hasattr(self.kin, "frames") or open_dir is None or not side:
            return p["x"], p["y"]
        rot = self.kin.frames(r["joints_deg"])["wrist_roll"][1]
        dx, dy = (sum(rot[i][k] * open_dir[k] for k in range(3)) for i in range(2))
        n = math.hypot(dx, dy)
        if n < 1e-6:
            return p["x"], p["y"]
        return p["x"] + side * dx / n, p["y"] + side * dy / n

    async def place_at(
        self,
        x_cm: float,
        y_cm: float,
        below_cm: float = 0.0,
        turn_deg: float = 0.0,
        height_cm: float | None = None,
        arm: str | None = None,
        keep_direction: bool = False,
    ) -> dict:
        """Put the held object down with its middle at (x, y), on a thing `below_cm` tall (0 =
        the table): the partner of pick_at. Only with `keep_direction` or a `turn_deg` (issue
        #733): turn the wrist so the object keeps its direction on the table from the pick (plus
        `turn_deg`), by the shortest turn. Then go above the place at the pick's tool angle,
        straight down until the object's bottom is on the thing below, open the gripper only as
        far as needed (the profile's place_open_pct more than it holds), go straight up, and turn
        the wrist back. Every point is checked before anything moves; each step is logged (and
        shown on AI Control) before it moves. When a step ends further off than the profile's
        pick_off_cm, or the way down stops more than place_high_cm above the place, the gripper
        stays closed. `height_cm`: the object's height, when no pick_at took it."""
        self._check_arm(arm)
        self._need("place_at")
        self._check_can_move(arm)
        if not self.kin:
            raise Refused(f"no kinematics for the {self.arm.model} model; place with move_joints")
        check_finite(x_cm=x_cm, y_cm=y_cm, below_cm=below_cm, turn_deg=turn_deg)
        if not 0.0 <= below_cm <= PLACE_BELOW_MAX_CM:
            raise Refused(
                f"below_cm {below_cm:g}: the thing below must be 0–{PLACE_BELOW_MAX_CM:g} cm "
                "tall (0 = the table)"
            )
        g = self.grip
        sim = PREVIEW.get()
        preview = sim is not None
        hold = dict((sim.get("held") if preview else None) or self.held or {})
        now_pct = None
        if not (preview and sim.get("held")):  # after a previewed pick_at, it holds
            now_pct = self._gripper_pct(self._measured()["gripper"])
            if now_pct <= g.empty_close_pct:
                raise Refused(
                    f"nothing in the gripper: it is {now_pct:.1f} % open (closed on nothing "
                    f"reads {g.empty_close_pct:g} % or less). Nothing moved: pick something up "
                    "first (pick_at)."
                )
        if height_cm is not None:
            check_finite(height_cm=height_cm)
            lo_h, hi_h = g.pick_height_cm
            if not lo_h <= height_cm <= hi_h:
                raise Refused(
                    f"height_cm {height_cm:g}: place_at takes objects {lo_h:g}–{hi_h:g} cm tall"
                )
            jaws = max(height_cm - g.jaw_depth_cm, self.limits.min_z_cm, 0.0)
            hold |= {"height_cm": height_cm, "hold_cm": jaws}
        if "hold_cm" not in hold:
            raise Refused(
                "place_at doesn't know how the gripper holds the object: no pick_at took it. "
                "Give height_cm, the object's height. Nothing moved."
            )
        current = self._joints_now()
        _, angle_now = self.kin.fk(current)
        hold.setdefault("tool_angle_deg", angle_now)
        hold.setdefault("yaw_deg", self._yaw(current))
        if not keep_direction and not turn_deg:
            hold["yaw_deg"] = None  # no direction asked: the wrist does not turn (issue #733)
        angle = hold["tool_angle_deg"]
        plan = self.place_plan(x_cm, y_cm, below_cm, hold, turn_deg, current)
        if plan is None:
            raise Refused(
                f"can't put it down at ({x_cm:g}, {y_cm:g}) on a thing {below_cm:g} cm tall with "
                f"the gripper at tool angle {angle:.0f}° (the angle it holds the object at); "
                "nothing moved. Choose a nearer place."
            )
        turned_q = current | {"wrist_roll": plan["roll"]}
        self._check_floor(current, self._line(current, turned_q))
        (tx, ty, tz), _ = self.kin.fk(turned_q)
        above, down = plan["above"], plan["down"]
        far = math.dist((tx * 100, ty * 100, tz * 100), above)
        if far > self.limits.max_move_cm:
            raise Refused(
                f"the point above the place ({above[0]:.1f}, {above[1]:.1f}, {above[2]:.1f}) cm "
                f"is {far:.1f} cm from the gripper; place_at starts within "
                f"{self.limits.max_move_cm:g} cm of it. Nothing moved: move_to near it first "
                f"(tool angle {angle:.0f}), then place_at."
            )
        steps: list[dict] = []
        roll_before = current["wrist_roll"]
        turn = plan["roll"] - roll_before
        turns = abs(turn) >= 1.0
        last = 6 if turns else 5  # step 6: turn the wrist back

        async def step(n: int, say: str, tool: str, **args) -> dict:
            if not preview:
                self.calls.write("place_at", {"step": f"{n}/{last} {say}"}, "next", say)
            r = await self.call(tool, **args)
            steps.append({"step": f"{n}/{last} {say}", "result": r.get("result")} | _brief(r))
            return r

        async def turn_wrist(n: int, say: str, roll: float) -> dict:
            """The per-call limit may need more than one call."""
            for _ in range(TURN_CALLS_MAX):
                r = await step(n, say, "move_joints", joints={"wrist_roll": roll})
                if r["result"] in ("stopped", "disconnected"):
                    break
                if not any("went" in c for c in r.get("clipped", [])):
                    break
            return r

        def ended(why: str, r: dict, result: str | None = None) -> dict:
            out = {"result": result or r.get("result"), "steps": steps, "message": why}
            if preview:
                return out | self._where(self._joints_now())
            return out | (r if self._disconnected() else self._where())

        def stopped(n: int, r: dict) -> dict:
            still = " The object may still be in the gripper." if n < 5 else ""
            why = f"{r['result']} at step {n}.{still} Don't move again until the user says so."
            return ended(why, r)

        if turns:
            say = f"turn the wrist {turn:+.0f}° for the object's direction"
            r = await turn_wrist(1, say, plan["roll"])
            if r["result"] in ("stopped", "disconnected"):
                return stopped(1, r)
        moves = [
            (2, f"go above the place, tool angle {angle:.0f}°", above),
            (3, "go straight down", down),
        ]
        for n, say, (x, y, z) in moves:
            r = await step(n, say, "move_to", x_cm=x, y_cm=y, z_cm=z, tool_angle_deg=angle)
            if r["result"] in ("stopped", "disconnected"):
                return stopped(n, r)
            if r.get("off_by_cm", 0.0) > g.pick_off_cm:
                return ended(
                    f"step {n} ended {r['off_by_cm']} cm off, so the arm stopped there and did "
                    "not open the gripper: the object is still in it. Look (wrist camera), then "
                    "move_to and place_at again.",
                    r,
                    "not_placed",
                )
        high = r["gripper_point_cm"]["z"] - down[2] if "gripper_point_cm" in r else 0.0
        if high > g.place_high_cm:  # the height on its own: 1 cm high is a small off_by_cm
            return ended(
                f"step 3 stopped {high:.1f} cm above the place: something under the gripper or "
                "the wrist camera's holder stopped the arm. The arm did not open the gripper: "
                "the object is still in it. Look (wrist camera), then move_to and place_at again "
                "at a place with more room.",
                r,
                "not_placed",
            )
        placed = (x_cm, y_cm) if preview else self._placed_cm(r)
        turned = plan["turned_deg"]
        if plan["want_yaw"] is not None and not preview and "joints_deg" in r:
            yaw = self._yaw(r["joints_deg"])  # where the wrist really is
            turned = None if yaw is None else round(_axis_diff(yaw, plan["want_yaw"]), 1)
        held_now = g.empty_close_pct if now_pct is None else now_pct
        open_to = min(100.0, held_now + g.place_open_pct)
        r = await step(4, f"open the gripper to {open_to:.0f} %", "gripper", open_pct=open_to)
        if r["result"] in ("stopped", "disconnected"):
            return stopped(4, r)
        let_go = r.get("message", "")
        x, y, z = above
        r = await step(5, "go straight up", "move_to", x_cm=x, y_cm=y, z_cm=z, tool_angle_deg=angle)
        if r["result"] in ("stopped", "disconnected"):
            return stopped(5, r)
        back = ""
        if turns:  # the next pick starts with the wrist as it was (issue #733)
            try:
                r6 = await turn_wrist(6, f"turn the wrist back {-turn:+.0f}°", roll_before)
            except Refused as e:
                back = f"the wrist did not turn back: {e}"
            else:
                if r6["result"] in ("stopped", "disconnected"):
                    return stopped(6, r6)
                r = r6
        out: dict = {"tool_angle_deg": angle, "turned_deg": turned}
        said: list[str] = []
        if placed is not None:
            off = math.dist(placed, (x_cm, y_cm))
            out |= {
                "placed_cm": {"x": round(placed[0], 1), "y": round(placed[1], 1)},
                "off_by_place_cm": round(off, 1),
            }
            said.append(
                f"the object's middle is at about ({placed[0]:.1f}, {placed[1]:.1f}) cm, "
                f"{off:.1f} cm from the place"
            )
        if turned is not None and abs(turned) > TURNED_SAY_DEG:
            said.append(
                f"it is turned {turned:+.0f}° from its direction at the pick: the wrist can't "
                "turn further"
            )
        if let_go:
            said.append(f"the gripper: {let_go}")
        if back:
            said.append(back)
        if preview:
            sim["held"] = None
            why = "every step can go; where the object ends shows only after the move"
            return ended(why, r, "would_place") | out
        return (
            ended("placed: " + "; ".join(said) + ". Check with the wrist camera.", r, "placed")
            | out
        )
