"""pick_at (lab_os.tools.robot, quick job 117): the plan and the five steps of one
pick, as a part of RobotTools. Over the object, the wrist camera looks once more and corrects the
place before the arm goes down (issue #692, `FindTools.last_look`).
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
            why = "every step can go; whether it holds the object shows only after the move"
            return ended(why, r) | {"result": "would_pick", "tool_angle_deg": angle}
        held = r.get("gripper_open_pct", 0.0) > g.held_pct
        out = ended(
            f"holding something: the gripper stopped at {r['gripper_open_pct']:.0f} % open. "
            "Check with the wrist camera."
            if held
            else "closed on nothing (the gripper shut all the way): missed. Look with the "
            "cameras before trying again.",
            r,
        )
        out["result"] = "holding" if held else "missed"
        out["tool_angle_deg"] = angle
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
