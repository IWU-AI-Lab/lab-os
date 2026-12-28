"""The robot tools for AI (docs/plan/current-focus.md step 2): read the arm, move it, stop it.

Plain logic with no MCP in it; lab_os.tools.mcp_server offers these as MCP tools. Every move runs
through the teleop loop (`Motion`), so it takes the same path to the arm as teleop: the driver's
limits, the arm's Speed and its limit, a capped speed per tick. On top of that the brain clips and
refuses; it never trusts the numbers it's given:

- **refused** (nothing moves, the message says why): Robots May Move is off; the arm is
  disconnected (its USB was unplugged; the brain reconnects when it's back); teleop has control;
  another move is running; lab-os is shutting down (quick job 44); an unknown arm, joint or
  pose; a target below the floor (`min_z_cm`) or out of reach; a path that needs a sudden big
  joint swing.
- **replaced** (a simulated arm only, issue #779): move_joints, gripper, go_to_pose and move_to go
  through the motion executor there (lab_os.teleop.executor). A new one of the same AI during its
  move changes the target at once, and the earlier call returns "replaced". A real arm refuses the
  new move, as above.
- **clipped** (it moves, and says so): targets past the soft limits (3° inside the real ones, like
  teleop); more than `max_joint_change_deg` per call (all joints go the same fraction of the way;
  the gripper is exempt); more than `max_move_cm` per call for move_to.
- **pick_at**: one call for a whole pick (open, above, straight down, close, lift), built from
  the same moves, the gripper pointing down or tilted up to 60° where that reaches (quick job
  117); it checks every point first and says each step on the AI Control page before it moves
  (decision 2026-11-16, docs/dev/existing-work-teleop-ai.md).
- **place_at** (issue #709): the partner of pick_at (above, straight down, open as far as needed,
  straight up); it turns the wrist only when asked, then back (issue #733).
- **stop**: always allowed. A STOP button (Stop AI, Stop All, or this arm's own; issue #750) also
  ends a move ("stopped"), and the whole request that the move is part of (`request`, issue #625):
  after a STOP between two moves, for example while a picture is taken, no later move of the
  request starts. The same when May drive is taken away from the screen that started the request
  (lab_os.asker, issue #653), and when a real arm took the place of the fake arm that the request
  began on (lab_os.new_arm, issue #728).
- **preview_move** (issue #566): the same checks for a move or a path of moves, with nothing
  moved: each move is planned from where the one before would end, and the answer says what
  would be refused or clipped, where the arm would end, how low it would go and the biggest
  joint change.
- **pictures** (issue #566): each move tool's call takes a picture from each of the robot's
  cameras before and after the move; the AI tool log keeps them (lab_os.tools.calllog).
- **finding** (issue #692, robot_find): find_object looks with all the arm's cameras at the same
  time and moves nothing; search_for_object moves the arm to look, with move_joints calls.
- **checked**: after a move, the motors' real position is compared with the target; further than
  the robot profile's `short_cm` / `short_deg` away = "stopped_short" with how far and which
  joints, never "arrived". `short_deg` allows for a joint's steady sag (so101-white: 2.3-3.5°,
  mostly the elbow), so a pose that looks right says "arrived" (quick job 77).
- **the hanging arm** (issue #693): after a move the arm holds the move's target (the teleop
  loop's `held_goal`), and the next move starts from it, not from the measured joints that hang
  low. When the arm then stands more than the profile's `trim.over_cm` from where it was sent, one
  small correction follows (`_trim`): each joint a part of its miss, at most `trim.max_deg`,
  through the same soft limits, floor, speed, STOP and one controller. None when a joint's load
  says that something is in the way.
- **skills**: the robot profile (config/robots/, lab_os.robots.profiles, issue #565) says what the
  robot is: its kinematics, 3D model, gripper and pick numbers, allowances and skills. A move or
  draw tool the robot has no skill for is refused; arm_status lists the skills. Nothing here names
  one robot.

The parts (issue #590): the numbers, the refusal and the limits are in robot_rules, pick_at and
place_at in robot_pick, the pictures in robot_pictures, find_object and search_for_object in
robot_find.

Positions: cm from the arm's base (origin on the table under the base's turning axis), x forward
(where the arm faces at shoulder_pan 0), y to the arm's left, z up from the table: an arm standing
on a plate has `table_z_cm` in devices.yaml (so101-white: -1.6), and every height here (move_to,
pick_at, the floor, arm_status, pose_view) is measured from the table (quick job 28). Tool angle:
the gripper's tilt in degrees, 0 = pointing up, 90 = forward, 180 = straight down.
"""

import asyncio
import contextlib
import itertools
import logging
import math
import time
from collections.abc import Awaitable, Callable

from lab_os.asker import AI_TOOL, ASKER, which_ai
from lab_os.kinematics import IK_JOINTS, on_table, solve_ik
from lab_os.motion_rules import MotionRules
from lab_os.new_arm import NEW_ARM, START_ARM, StartArm, started_on
from lab_os.object_labels import shared_detector
from lab_os.permissions import PERMISSIONS
from lab_os.robots.base import JointLimit
from lab_os.robots.profiles import ARM_SKILLS, Gripper, profile_for
from lab_os.robots.simulated import SimulatedArm
from lab_os.speeds import LIMITS
from lab_os.stops import MARKS
from lab_os.teleop.arms import AnotherArmMoves, one_at_a_time
from lab_os.teleop.executor import BelowFloor, Goal, can_use
from lab_os.teleop.loop import RAMP_S, Motion, TeleopLoop
from lab_os.teleop.mapping import soft_bounds
from lab_os.tools import arm_camera, table_map, tic_tac_toe
from lab_os.tools import pose_view as pv
from lab_os.tools.calllog import CallLog
from lab_os.tools.robot_find import FindTools
from lab_os.tools.robot_pick import PickTools
from lab_os.tools.robot_pictures import frame_jpeg, grab_jpeg, take_pictures
from lab_os.tools.robot_rules import (
    ANGLE_TOLERANCE_DEG,
    BIG_SWING_DEG,
    ENDED,
    FAST_DAMPING,
    FAST_STEPS,
    FLOOR_SAMPLES,
    HOLD_S,
    IN_MOVE,
    LIMIT_MARGIN_DEG,
    LINE_STEP_CM,
    MAX_WAYPOINT_JUMP_DEG,
    MOVE_CALL,
    MOVE_TOOLS,
    PREVIEW,
    PREVIEW_MAX,
    REACH_TOLERANCE_CM,
    REPLACED_NOTE,
    REPLACING,
    SETTLE_S,
    SHORT_PCT,
    STILL_LOOK_S,
    STILL_MOVED_DEG,
    STILL_WAIT_S,
    SUBSTEP_DEG,
    AiLimits,
    Refused,
    angle_diff,
    check_finite,
    check_marks,
    load_gestures,
    load_poses,
)

log = logging.getLogger(__name__)

WAIT_STEP_S = 0.25  # a move's time limit follows the arm's Speed this often
STILL_DEG = 0.5  # a joint that turned more during a wrist picture: the arm moved
SEARCH = "search_for_object"  # it moves too: pictures before and after (issue #692)
STOPPED_NOTE = "STOP was pressed. Don't move again until the user says so."
ENDED_NOTE = "Don't move again, and tell the user why."  # after another reason than STOP


class RobotTools(PickTools, FindTools):
    """The tools for one arm, driven through `loop`. `control` is the teleop server's CONTROL dict
    (`{"ws": the driving page or None}`), so the tools know when teleop has the arm."""

    def __init__(
        self,
        loop: TeleopLoop,
        rules: MotionRules,
        control: dict,
        poses: dict | None = None,
        calls: CallLog | None = None,
        table_z_cm: float | None = None,
        gestures: dict | None = None,
    ):
        self.loop = loop
        self.use_rules(rules)
        self.control = control
        self._poses, self._gestures = poses, gestures
        self._numbers = itertools.count(1)  # the move tools' calls
        self._last_goal: tuple[tuple, int] | None = None  # the executor's newest: (AI, call)
        self.moving = 0  # the move tools' calls that run now, also between two moves
        # the AI tools (AI_TOOL) that used the brain, and those that must still hear that a real
        # arm took the fake one's place: their next move is refused once (issue #728)
        self.mcp_sessions: set[str] = set()
        self._not_told: set[str] = set()
        self.use_arm(table_z_cm)
        self.calls = calls or CallLog()
        # the before and after pictures: {camera: JPEG} from these cameras (tests replace it)
        self.take_pictures: Callable[[list[str]], Awaitable[dict[str, bytes]]] = take_pictures
        # find_object's detector, loaded at its first use (tests replace it)
        self.detector: Callable[[], object] = shared_detector
        self.named: list[tuple[str, float, float]] = []  # what find_object found last
        # ends the programs that move this arm past the loop, as its STOP button does; gives the
        # pages' warning (the brain sets it)
        self.end_programs: Callable[[str], str] = lambda _arm: ""

    @property
    def name(self) -> str:
        """The robot's lab-os name (a program picks a robot by it)."""
        return self.arm.name

    @property
    def connected(self) -> bool:
        return self.loop.arm_connected

    def use_rules(self, rules: MotionRules) -> None:
        """If the robot may move, and the limits of each call: at the start, and after a switch of
        the venue (issue #806)."""
        self.rules = rules
        self.limits = AiLimits.from_rules(rules)

    def use_arm(self, table_z_cm: float | None = None) -> None:
        """Take the loop's arm: its height above the table, kinematics, poses and gestures. At
        the start, and when the brain takes an arm plugged in after the start (quick job 73)."""
        self.arm = self.loop.arm
        self._not_told = set(self.mcp_sessions)
        if table_z_cm is None:  # the arm's setting in devices.yaml (0 for the software arms)
            from lab_os.devices import table_z_cm as setting

            table_z_cm = setting(self.arm.name)
        self.table_z_cm = table_z_cm
        self.profile = profile_for(self.arm.model)  # what this robot is and can do (#565)
        self.kin = on_table(self.profile.make_kinematics(), table_z_cm)
        poses = load_poses() if self._poses is None else self._poses
        gestures = load_gestures() if self._gestures is None else self._gestures
        self.poses = poses.get(self.arm.model, {})
        self.gestures = gestures.get(self.arm.model, {})
        self.last_target: tuple[tuple[float, float, float], float] | None = None  # move_to's
        # what pick_at holds, for place_at (issue #709): None after the gripper opens
        self.held: dict | None = None
        # the wrist camera's newest picture: its table map, or None (the arm moved meanwhile)
        self.wrist_maps: dict[str, table_map.TableMap | None] = {}

    # ---------- reading ----------

    def who_has_control(self) -> str:
        """Of all the arms: nobody moves this one while a person or an AI has another one."""
        if self.loop.motion_active or self._other_arm():
            return "ai"
        return "teleop" if self.control.get("ws") is not None else "free"

    def _other_arm(self) -> str:
        """The other arm that an AI moves now, or "" (issue #784: one arm at a time)."""
        group = self.loop.group
        return group.moves_another(self.arm.name) if group is not None else ""

    def _claim(self):
        """This move call has its arm until it ends: no other arm moves for an AI meanwhile."""
        group = self.loop.group
        return group.claim(self.arm.name) if group is not None else contextlib.nullcontext()

    def _gripper_range(self) -> tuple[float, float]:
        lim = self.arm.limits["gripper"]
        return lim.low + LIMIT_MARGIN_DEG, lim.high - LIMIT_MARGIN_DEG

    def _gripper_pct(self, deg: float) -> float:
        lo, hi = self._gripper_range()
        return round((deg - lo) / (hi - lo) * 100, 1)

    def _lowest_z_cm(self, joints: dict[str, float]) -> float:
        """The lowest point of the arm we know of (joint frames and the gripper point)."""
        frames = getattr(self.kin, "frames", None)
        if frames:
            return min(p[2] for p, _ in frames(joints).values()) * 100
        return self.kin.fk(joints)[0][2] * 100

    def _joints_now(self) -> dict[str, float]:
        """Where the joints are: in a preview, where the moves before it would end. While the arm
        holds the last move's target, that target (issue #693): the measured joints hang low, and
        a move planned from them never gives the lost height back."""
        sim = PREVIEW.get()
        if sim is not None:
            return dict(sim["joints"])
        moving = self.loop.executor.commanded() if self.loop.executor else None
        return moving or self.arm.read_joints() | (self.loop.held_goal or {})

    def _measured(self) -> dict[str, float]:
        """Where the motors really are. Drivers report where they were told to be while driving
        (`read_joints`), so after a move ask the motors (`read_measured`) where there's a way."""
        read = getattr(self.arm, "read_measured", None)
        if read is not None:
            try:
                return read()
            except Exception as e:  # a dropped packet: the driver's own idea is next best
                log.warning("%s: measured read failed (%s)", self.arm.name, e)
        return self.arm.read_joints()

    def _where(self, joints: dict[str, float] | None = None) -> dict:
        joints = self.arm.read_joints() if joints is None else joints
        out = {"joints_deg": {j: round(v, 1) for j, v in joints.items()}}
        if "gripper" in joints:
            out["gripper_open_pct"] = self._gripper_pct(joints["gripper"])
        if self.kin:
            (x, y, z), angle = self.kin.fk(joints)
            out["gripper_point_cm"] = {
                "x": round(x * 100, 1),
                "y": round(y * 100, 1),
                "z": round(z * 100, 1),
            }
            out["tool_angle_deg"] = round(angle, 1)
        return out

    def position(self) -> dict:
        """Joints, gripper opening and gripper point (cm) right now, for the hub's pages."""
        if self._disconnected():
            raise RuntimeError(self._disconnected())
        return self._where()

    def _check_arm(self, arm: str | None) -> None:
        if arm not in (None, "", self.arm.name):
            raise Refused(
                f"no arm called {arm!r} is connected; the connected arm is {self.arm.name!r}"
            )

    def _need(self, skill: str) -> None:
        """Refuse a tool this robot has no skill for (its profile, config/robots/)."""
        if not self.profile.has(skill):
            have = [s for s in self.profile.skills if s in ARM_SKILLS]
            raise Refused(
                f"{self.arm.name} ({self.profile.title}) has no {skill} skill; its skills are "
                f"{', '.join(have) or 'none'}. Nothing moved."
            )

    # The AI tools (MCP names) that take this robot by the argument `arm` (issue #567)
    robot_arg = "arm"
    # The tools that only look (nothing moves): an AI task's recovery doesn't check them (#569)
    look_tools = frozenset(
        ("arm_status", "list_poses", "camera_snapshot", "table_point", "find_object")
        + ("preview_move", "pose_view")
    )

    def ai_tools(self) -> list[str]:
        """The MCP tools for this arm: the read tools, and one for each of its skills (its
        profile). An AI task offers only these (stop is the person's: STOP)."""
        read = [
            "arm_status",
            "list_poses",
            "camera_snapshot",
            "table_point",
            "find_object",
            "preview_move",
        ]
        out = read + [s for s in ARM_SKILLS if self.profile.has(s)]
        if self.profile.has("move_to") and "wrist" in self.profile.cameras:
            out.append("search_for_object")  # it moves (issue #692)
        return out

    def look_now(self) -> list[tuple[str, dict]]:
        """The tool calls for a new picture from each camera: for an AI that takes over a task
        (issue #711)."""
        return [("camera_snapshot", {"camera": c}) for c in self.cameras()]

    @property
    def grip(self) -> Gripper:
        """The gripper's numbers from the profile (the defaults for a robot without one)."""
        return self.profile.gripper or Gripper()

    def cameras(self) -> list[str]:
        """The cameras in devices.yaml for this robot's camera roles: <robot>-cam-<role>."""
        from lab_os import devices

        names = [f"{self.arm.name}-cam-{role}" for role in self.profile.cameras]
        if not names:
            return []
        try:
            known = devices.load_registry().devices
        except Exception:  # no devices.yaml for this place: no cameras known
            return []
        return [n for n in names if n in known]

    def _disconnected(self) -> str | None:
        """Why the arm can't be reached (its USB was unplugged), or None."""
        if self.loop.arm_connected:
            return None
        why = self.loop.arm_problem or "its USB was unplugged"
        return f"{self.arm.name} is disconnected ({why}); the brain reconnects when it's back"

    async def arm_status(self, arm: str | None = None) -> dict:
        self._check_arm(arm)
        status = (
            {"arm": self.arm.name, "model": self.arm.model}
            | self.profile.summary()
            | {"cameras": self.cameras()}
        )
        if self._disconnected():
            return status | {"connected": False, "problem": self._disconnected()}
        try:
            where = self._where()
        except Exception as e:  # e.g. the arm stopped answering
            return status | {"connected": False, "problem": str(e)}
        return (
            status
            | {"connected": True}
            | where
            | {
                "limits_deg": {
                    j: [round(lim.low, 1), round(lim.high, 1)] for j, lim in self.arm.limits.items()
                },
                "control": self.who_has_control(),
                "held_still": self.loop.frozen and not self.loop.stop_failed,
                "stop_failed": self.loop.stop_failed,
                "motion_allowed": self.rules.motion_allowed,
                "speed_scale": self.loop.speed_scale,
                "per_call": self.limits.per_call(),
            }
            | LIMITS.for_ai(self.arm.name)
            | {
                "frame": "cm from the arm's base: x forward, y left, z up from the table "
                "(0 = the table" + self._plate() + "); "
                "tool angle 0 = up, 90 = forward, 180 = straight down",
                "table_z_cm": self.table_z_cm,
            }
        )

    def _plate(self) -> str:
        if not self.table_z_cm:
            return ""
        return f"; this arm's base stands {-self.table_z_cm:g} cm above it"

    async def list_poses(self, arm: str | None = None) -> dict:
        self._check_arm(arm)
        return {"arm": self.arm.name, "poses": self.poses}

    async def pose_view(self, marks: list[dict] | None = None, arm: str | None = None) -> dict:
        """A picture of the arm's 3D model where the motors are now (side + top, grid in cm),
        with the last move_to target and the caller's `marks`. The PNG is under "image_png"."""
        self._check_arm(arm)
        if not self.profile.has("pose_view") or not self.kin:
            raise Refused(
                f"no 3D model to draw for the {self.arm.model} model ({self.arm.name} has no "
                "pose_view skill)"
            )
        marks = check_marks(marks or [])
        joints = self._measured()
        where = self._where(joints)
        p = where["gripper_point_cm"]
        png = await asyncio.to_thread(  # ~0.2 s (~1 s the first time): keep the loop running
            pv.render,
            self.profile.urdf,
            joints,
            (p["x"], p["y"], p["z"]),
            where["tool_angle_deg"],
            self.last_target,
            marks,
            self.table_z_cm,
        )
        out = {"arm": self.arm.name} | where
        if self.last_target:
            (x, y, z), a = self.last_target
            out["last_target_cm"] = {"x": round(x, 1), "y": round(y, 1), "z": round(z, 1)}
        return out | {
            "views": "left: side, in the arm's plane (across = reach from the base axis, up = "
            "height); right: top, from above with forward up and the arm's left on the left. "
            "Red dot = gripper point, magenta x = last move_to target, blue = your marks. Drawn "
            "from the joint readings, not a camera: objects other than your marks aren't in it.",
            "image_png": png,
        }

    async def camera_snapshot(
        self, camera: str, width_px: int = 640, grid: bool = True, board: bool = False
    ) -> dict:
        """One picture from a camera in devices.yaml (read tier): opens it, grabs a frame, closes
        it. A camera another program has open is refused. The JPEG is under "image_jpeg". A
        camera with a table map (`lab-os table-map`) gets the table's cm grid drawn on it unless
        `grid` is false. A camera with a measured lens (`lab-os arm-cameras`, issue #691) gives the
        corrected picture, with and without the grid; the wrist camera's map comes from the joints
        at that moment. `board`: the tic-tac-toe board's cells and start spots drawn on it too
        (config/games/tic-tac-toe.yaml), with their positions and the steps under "board"; those
        come even without a picture (the fake arm has no camera), with "picture" saying why."""
        from lab_os import devices

        width_px = max(160, min(int(width_px), 1280))
        m = table_map.load(camera)
        lens = m.lens if m is not None else None
        wrist = self._wrist_camera(camera)
        self.wrist_maps.pop(camera, None)  # the picture before this one counts no more
        if wrist is not None:
            lens = wrist.lens
            before = self._measured()
        full_px = lens.width_px if lens is not None else width_px  # shrunk after the correction
        game = None
        if board:
            try:
                game = tic_tac_toe.load()
            except tic_tac_toe.NoGame as e:
                raise Refused(str(e)) from e
        from lab_os.camera_feed import FEEDS

        try:
            # open for a page under any of its names: its newest frame (quick jobs 63 and 116)
            live = FEEDS.frame(camera)
            if live is not None:
                jpeg = await asyncio.to_thread(frame_jpeg, live, full_px)
            else:
                path = devices.camera_device(camera)  # nobody else has it (one program per camera)
                jpeg = await asyncio.to_thread(grab_jpeg, path, full_px, camera)
        except (KeyError, LookupError, devices.InUse, devices.PortNotAllowed, Refused) as e:
            if game is None and isinstance(e, Refused):
                raise
            if game is None:
                raise Refused(str(e)) from e
            return {
                "camera": camera,
                "picture": f"none ({e}): ask the person where the pieces are",
                "board": game.summary(),
            }
        why = "this camera has no table map"
        if wrist is not None:
            after = self._measured()
            m = wrist.map_at(self.kin, after)
            if any(abs(after[j] - before[j]) > STILL_DEG for j in arm_camera.WRIST_JOINTS):
                m, why = None, "the arm moved while the camera took the picture: take another one"
            elif m is None:
                why = "the wrist camera does not look down at the table"
        if lens is not None:
            fixed = await asyncio.to_thread(lens.correct_jpeg, jpeg, width_px)
            if fixed is None:
                m, why = None, "the picture has another shape than the measured lens's"
            jpeg = fixed or jpeg
        if wrist is not None:
            self.wrist_maps[camera] = m
        out = {"camera": camera, "width_px": width_px, "image_jpeg": jpeg}
        if m is not None and grid:
            out["image_jpeg"] = await asyncio.to_thread(table_map.draw_grid, jpeg, m)
            out["table_grid"] = table_map.describe(m)
        elif m is None:
            out["table_grid"] = f"none: {why}, so no cm grid"
        if game is not None:
            if m is not None:
                out["image_jpeg"] = await asyncio.to_thread(
                    tic_tac_toe.draw, out["image_jpeg"], m, game
                )
                read = tic_tac_toe.describe(game)
            else:
                read = f"not drawn: {camera} has no table map (use {game.camera})"
            out["board"] = {"how_to_read": read} | game.summary()
        return out

    def _wrist_camera(self, camera: str) -> arm_camera.ArmCamera | None:
        """The camera's measurement, when it is on this arm's wrist and the joints can be read."""
        c = arm_camera.load(camera)
        if c is None or c.mount != arm_camera.WRIST or c.arm != self.arm.name:
            return None
        return c if hasattr(self.kin, "frames") and not self._disconnected() else None

    def _map_of(self, camera: str) -> table_map.TableMap | None:
        """The table map of the camera's newest picture."""
        return table_map.load(camera) or self.wrist_maps.get(camera)

    async def table_point(self, camera: str, x_px: float, y_px: float, width_px: int = 640) -> dict:
        """A pixel of a `camera_snapshot` picture `width_px` wide → where that is on the table, in
        cm from the middle of the arm's base (read tier). Needs the camera's table map. The wrist
        camera moves: the pixel is of its newest picture."""
        m = self._map_of(camera)
        if m is None and camera in self.wrist_maps:
            raise Refused(
                f"{camera}'s newest picture has no places on the table (its table_grid says why): "
                "take another one with camera_snapshot"
            )
        if m is None and self._wrist_camera(camera) is not None:
            raise Refused(f"take a picture with camera_snapshot first: {camera} moves with the arm")
        if m is None:
            raise Refused(f"{camera} has no table map (lab-os table-map {camera})")
        check_finite(x_px=x_px, y_px=y_px, width_px=width_px)
        try:
            x, y = m.to_table(float(x_px), float(y_px), int(width_px))
        except ValueError as e:
            raise Refused(str(e)) from e
        return {
            "camera": camera,
            "table_cm": {"x": round(x, 1), "y": round(y, 1)},
            "note": "on the table's plane: give the pixel where the object touches the table",
        }

    # ---------- one request, and its STOP ----------

    @contextlib.contextmanager
    def request(self):
        """Everything in this block, and every task started in it, is one request: after a STOP,
        none of its later moves starts (issue #625). Inside another request: part of that one.
        The same after another arm took this one's place (issue #728)."""
        start = START_ARM.get()  # an AI task on this arm began before this request
        if start is None or start.robot is not self:
            start = StartArm(self)
        with MARKS.request(), started_on(start):
            yield

    def stopped(self) -> bool:
        """STOP of this arm or of the AI came since this request began, also when nothing moved at
        that moment; or its screen lost this arm, a person made it Read-only, or a real arm took the
        fake one's place."""
        return bool(self._why_ended()) or MARKS.ended(self.arm.name)

    def arm_replaced(self) -> bool:
        """This request began on the arm that this one replaced (issue #728)."""
        start = START_ARM.get()
        return start is not None and start.robot is self and start.replaced

    def _why_ended(self) -> str:
        """Why this request ended, when it was no STOP; or ""."""
        why = PERMISSIONS.why_ended(self.arm.name)
        return why or (NEW_ARM if self.arm_replaced() else "")

    def _stopped_note(self) -> str:
        why = PERMISSIONS.why_ended(self.arm.name)
        return f"{why} {ENDED_NOTE}" if why else NEW_ARM if self.arm_replaced() else STOPPED_NOTE

    # ---------- checks shared by every move ----------

    def _check_can_move(self, arm: str | None, asked: bool = True) -> None:
        """`asked=False`: before the question of the AI mode Ask."""
        self._check_arm(arm)
        sim = PREVIEW.get()
        if sim is not None:  # a preview: say why it can't move now, and check the rest
            try:
                self._check_now(asked=False)  # nothing moves: it does not wait for the question
            except Refused as e:
                sim["now"] = str(e)
            return
        self._check_now(asked)

    def _check_now(self, asked: bool = True) -> None:
        """What stops any move right now: the shutdown, a STOP, Robots May Move, the USB, who
        drives."""
        if self.loop.shutting_down:  # quick job 44: from the shutdown on, nothing moves
            raise Refused(f"{self.loop.shutting_down}: nothing moves any more")
        if why := PERMISSIONS.why_not(self.arm.name, ai=True, asked=asked):
            raise Refused(why)
        if not self.rules.motion_allowed:
            raise Refused(
                "Robots May Move is off (Settings → Robots; motion_allowed: false): no robot moves"
            )
        if self._disconnected():
            raise Refused(self._disconnected())
        who = self.who_has_control()
        if other := self._other_arm():
            raise Refused(f"{one_at_a_time(other)}; wait for it to finish")
        if who == "teleop":
            raise Refused(
                "a person has control: an Arm Control page is driving the arm. Ask the user; "
                "the move tools work again once that page lets go."
            )
        if who == "ai" and not self._may_replace():
            raise Refused("another move is still running; wait for it to finish")
        # last: the AI tool hears it only for a move that would run now
        if (tool := AI_TOOL.get()) in self._not_told and not self.arm_replaced():
            if PREVIEW.get() is None:
                self._not_told.discard(tool)
            raise Refused(f"{NEW_ARM} Nothing moved. The arm is {self.arm.name} now")

    def _may_replace(self) -> bool:
        """This move may change the target of the one that runs (issue #779): a simulated arm, the
        same AI, and one of the four tools that go through the executor. A step of an older
        pick_at may not: `_follow_goal` tells it that it was replaced."""
        goal = self.loop.executor.goal if self.loop.executor else None
        call = MOVE_CALL.get()
        return (
            goal is not None
            and goal.mover == which_ai()
            and call is not None
            and (call[1] in REPLACING or call[0] <= goal.call)
        )

    def _clip_to_limits(self, current: dict, target: dict, notes: list[str]) -> dict:
        bounds = soft_bounds(self.arm.limits, current, LIMIT_MARGIN_DEG)
        out = {}
        for j, v in target.items():
            lo, hi = bounds[j]
            out[j] = min(max(v, lo), hi)
            if abs(out[j] - v) > 1e-6:
                notes.append(f"{j}: {v:.1f}° → {out[j]:.1f}° (joint limit)")
        return out

    def _limit_change(self, current: dict, target: dict, notes: list[str]) -> dict:
        """At most max_joint_change_deg per call (gripper exempt): all joints the same fraction."""
        far = max((abs(v - current[j]) for j, v in target.items() if j != "gripper"), default=0.0)
        cap = self.limits.max_joint_change_deg
        if far <= cap:
            return target
        k = cap / far
        notes.append(
            f"went {k:.0%} of the way: at most {cap:g}° per joint per call; call again to continue"
        )
        return {j: current[j] + (v - current[j]) * k for j, v in target.items()}

    def _check_floor(self, start: dict, points: list[dict]) -> None:
        """Nothing may go below min_z_cm, unless it's already lower (then: never lower still)."""
        if not self.kin:
            return
        floor = min(self.limits.min_z_cm, self._lowest_z_cm(start) - 0.1)
        for q in points:
            z = self._lowest_z_cm(q)
            if z < floor:
                raise Refused(
                    f"that would take the arm to {z:.1f} cm above the table, below the "
                    f"{self.limits.min_z_cm:g} cm floor; nothing moved"
                )

    def _line(self, start: dict, target: dict) -> list[dict]:
        return [
            start | {j: start[j] + (v - start[j]) * i / FLOOR_SAMPLES for j, v in target.items()}
            for i in range(1, FLOOR_SAMPLES + 1)
        ]

    async def _run(
        self,
        path: list[dict],
        notes: list[str],
        aim: tuple[tuple, float] | None = None,
        smooth: bool = False,
        pendulum: bool = False,
    ) -> dict:
        """Follow `path`, then report where the arm really ended up. `aim` (move_to only) is
        the gripper point (cm) and tool angle the move was aiming for. `smooth`: start slowly,
        speed up and slow down at the end (moves to a named pose, quick job 118). `pendulum`: each
        step between two waypoints starts and ends gently (the wave, issue #455). In a preview,
        nothing moves: it says where the arm would end."""
        if (sim := PREVIEW.get()) is not None:
            return self._would_run(sim, path, notes, aim)
        if self.stopped():
            notes.append(f"nothing moved: {self._stopped_note()}")
            return {"result": "stopped", "clipped": notes} | self._where()
        ended = await self._follow(path, notes, smooth, pendulum)
        if ended is not None:
            return ended
        await self._settle()
        if self._is_replaced():
            return self._replaced(notes)
        joints = self._measured()
        trimmed = await self._trim(path[-1], joints, aim)
        if trimmed is not None and "result" in trimmed:  # STOP or the USB during the correction
            return trimmed | {"clipped": notes + trimmed["clipped"]}
        if trimmed is not None:
            joints = trimmed.pop("joints")
        where = self._where(joints)
        off = self._off_target(path[-1], joints, where, aim)
        result = "stopped_short" if off.pop("short") else "arrived"
        return {"result": result, "clipped": notes} | (trimmed or {}) | off | where

    async def _follow(
        self, path: list[dict], notes: list[str], smooth: bool = False, pendulum: bool = False
    ) -> dict | None:
        """Run one Motion along `path`. None when it arrived, else the result (stopped, the USB).
        On a simulated arm, the executor's goal instead (the wave stays a Motion)."""
        if can_use(self.arm) and not pendulum:
            return await self._follow_goal(path, notes)
        motion = Motion(
            path=path,
            deg_per_s=self.limits.deg_per_s,
            hold_s=HOLD_S,
            smooth=smooth,
            pendulum=pendulum,
            asker=ASKER.get(),
        )
        self.loop.start_motion(motion)
        ramps = RAMP_S if smooth else 0.0  # a smooth move takes RAMP_S longer
        swing = math.pi / 2 if pendulum else 1.0  # a pendulum move takes π/2 times as long
        try:
            await self._until_done(motion, swing * motion.travel_deg, ramps + 5.0)
        except TimeoutError:
            self.loop.stop()
            notes.append("took far longer than expected, so it was stopped")
        except asyncio.CancelledError:
            if motion.result is None:  # the AI tool went away mid-move: freeze (dead-man)
                self.loop.stop()
            raise
        return self._ended_so(motion.result, notes)

    def _ended_so(self, result: str | None, notes: list[str]) -> dict | None:
        """A move that ended before its target: the tool's result. None: it arrived."""
        if result == "disconnected":
            notes.append(
                "the arm was disconnected during the move (its USB was unplugged). Don't move "
                "again until the user says so."
            )
            return {"result": "disconnected", "clipped": notes, "problem": self._disconnected()}
        if result != "arrived":
            notes.append(
                f"stopped before arriving: {self.loop.shutting_down}. Nothing moves now."
                if self.loop.shutting_down
                else f"stopped before arriving: {self._stopped_note()}"
                if PERMISSIONS.why_ended(self.arm.name)
                else "stopped before arriving (STOP was pressed, or the arm was frozen). Don't "
                "move again until the user says so."
            )
            return {"result": "stopped", "clipped": notes} | self._where()
        return None

    # ---------- a simulated arm's moves: the executor (issue #779) ----------

    def _is_replaced(self) -> bool:
        """A newer call of the same AI took the arm since this call began."""
        call = MOVE_CALL.get()
        if call is None or self._last_goal is None:
            return False
        ai, number = self._last_goal
        return ai == which_ai() and number > call[0]

    def _replaced(self, notes: list[str]) -> dict:
        return {"result": "replaced", "clipped": notes, "message": REPLACED_NOTE} | self._where()

    async def _follow_goal(self, path: list[dict], notes: list[str]) -> dict | None:
        """Run one goal of the executor along `path`, in place of the same AI's goal that runs."""
        if self._is_replaced():  # a later step of a pick_at, after a newer move
            return self._replaced(notes)
        start = self._joints_now()
        call = MOVE_CALL.get()
        number = call[0] if call is not None else next(self._numbers)
        goal = Goal(
            path=path,
            deg_per_s=self.limits.deg_per_s,
            bounds=soft_bounds(self.arm.limits, start, LIMIT_MARGIN_DEG),
            mover=which_ai(),
            call=number,
            asker=ASKER.get(),
        )
        if self.kin:
            goal.lowest_cm = self._lowest_z_cm
            goal.floor_cm = min(self.limits.min_z_cm, self._lowest_z_cm(start) - 0.1)
        try:
            self.loop.start_goal(goal)
        except BelowFloor as e:
            raise Refused(
                f"the way there would take the arm to {e.z_cm:.1f} cm above the table, below the "
                f"{self.limits.min_z_cm:g} cm floor; nothing moved"
            ) from None
        self._last_goal = (goal.mover, number)
        way_deg = goal.planned_s * goal.deg_per_s * self.loop.speed_scale
        try:
            await self._until_done(goal, way_deg, 5.0)
        except TimeoutError:
            self.loop.stop()
            notes.append("took far longer than expected, so it was stopped")
        except asyncio.CancelledError:
            if goal.result is None:  # the AI tool went away mid-move: freeze (dead-man)
                self.loop.stop()
            raise
        if goal.result == "replaced":
            return self._replaced(notes)
        if goal.result == "braked":
            return {"result": "braked", "clipped": notes} | self._where()
        return self._ended_so(goal.result, notes)

    async def _settle(self) -> None:
        """Wait until the motors are still, before the reading of where the arm is. A simulated
        arm says it (its servos are late); a real one gets a fixed time."""
        if not can_use(self.arm):
            await asyncio.sleep(SETTLE_S)
            return
        before = None
        for _ in range(round(STILL_WAIT_S / STILL_LOOK_S)):
            await asyncio.sleep(STILL_LOOK_S)
            now = self._measured()
            if before and all(abs(now[j] - before[j]) < STILL_MOVED_DEG for j in now):
                return
            before = now

    async def _until_done(self, motion: Motion | Goal, travel_deg: float, spare_s: float) -> None:
        """Wait for the move's end. TimeoutError when it takes `spare_s` longer than its way needs
        at the arm's Speed, which can go down during the move (issue #776)."""
        before = time.monotonic()
        while not motion.done.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(motion.done.wait(), WAIT_STEP_S)
            now = time.monotonic()
            if travel_deg > 0:
                travel_deg -= motion.deg_per_s * max(self.loop.speed_scale, 0.01) * (now - before)
            else:
                spare_s -= now - before
            before = now
            if spare_s <= 0 and not motion.done.is_set():
                raise TimeoutError

    async def _trim(self, target: dict, joints: dict, aim: tuple | None) -> dict | None:
        """One small correction when the arm stands still off target (issue #693; the profile's
        `trim`): each joint of the move (not the gripper) gets `gain` times its miss more, at most
        `max_deg`. None when there's nothing to correct, or a check says no. Else {"sag_trim": what
        it did, "joints": where the arm is now}, or the result of a correction that STOP ended."""
        t, kin = self.profile.trim, self.kin
        moved = [j for j in target if j != "gripper" and j in joints]
        # a driver that can't read the load can't tell that something is in the way: none
        reads_load = hasattr(self.arm, "read_health") or isinstance(self.arm, SimulatedArm)
        if t is None or not kin or not moved or not reads_load:
            return None
        commanded = self._joints_now() | target  # where it was sent (the held target)
        sent = tuple(v / 100 for v in aim[0]) if aim is not None else kin.fk(commanded)[0]
        # only the move's own joints count: another joint's sag is not this move's to correct
        hung = commanded | {j: joints[j] for j in moved}
        off_cm = math.dist(sent, kin.fk(hung)[0]) * 100
        if off_cm <= t.over_cm or off_cm > t.max_off_cm:
            return None
        why = self._no_trim(moved, t.max_load_pct)
        if why is None:
            fix = {
                j: target[j] + max(-t.max_deg, min(t.max_deg, t.gain * (target[j] - joints[j])))
                for j in moved
            }
            notes: list[str] = []
            fix = self._clip_to_limits(commanded, fix, notes)
            line = self._line(commanded, fix)
            if any(self._lowest_z_cm(q) < self.limits.min_z_cm for q in line):
                why = "it would go below the floor"
        if why is not None:
            log.info("%s: no correction of %.1f cm: %s", self.arm.name, off_cm, why)
            return {"sag_trim": f"{off_cm:.1f} cm off; not corrected: {why}", "joints": joints}
        ended = await self._follow([fix], notes)
        if ended is not None:
            return ended
        await self._settle()
        now = self._measured()
        after = math.dist(sent, kin.fk(commanded | {j: now[j] for j in moved})[0]) * 100
        log.info("%s: corrected the sag: %.1f cm → %.1f cm", self.arm.name, off_cm, after)
        return {
            "sag_trim": f"corrected once: {off_cm:.1f} cm off, then {after:.1f} cm",
            "joints": now,
        }

    def _no_trim(self, moved: list[str], max_load_pct: float) -> str | None:
        """Why no correction may run now, or None. A joint's load over `max_load_pct` says that
        something is in the way."""
        if self.stopped():
            return "STOP was pressed"
        try:
            self._check_now()  # one controller at a time, Robots May Move, the USB
        except Refused as e:
            return str(e)
        if isinstance(self.arm, SimulatedArm):  # it has no load to read: nothing is in the way
            return None
        try:
            health = self.arm.read_health()
        except Exception as e:  # a dropped packet: no load, no correction
            return f"the load read failed ({e})"
        load = {j: abs(health.get(j, {}).get("load_pct", 0.0)) for j in moved}
        high = {j: v for j, v in load.items() if v > max_load_pct}
        if high:
            said = ", ".join(f"{j} {v:.0f} %" for j, v in high.items())
            return f"the load is high ({said}): something may be in the way"
        return None

    def _would_run(self, sim: dict, path: list[dict], notes: list[str], aim) -> dict:
        """A preview's move: the joints end at the path's end (as commanded, no sag)."""
        start = sim["joints"]
        end = start | path[-1]
        lowest = min(self._lowest_z_cm(start | wp) for wp in path) if self.kin else None
        change = {j: round(abs(end[j] - start[j]), 1) for j in path[-1] if j != "gripper"}
        sim["joints"] = end
        out: dict = {"result": "would_arrive", "clipped": notes}
        if change:
            j = max(change, key=change.get)
            out["largest_change_deg"] = {j: change[j]}
            if change[j] > BIG_SWING_DEG:
                out["warning"] = (
                    f"{j} would turn {change[j]:g}° in one move: a big swing. Check that nothing "
                    "is in the way."
                )
        if lowest is not None:
            out["lowest_cm"] = round(lowest, 1)
        if aim is not None:
            (x, y, z), _ = aim
            out["target_cm"] = {"x": round(x, 1), "y": round(y, 1), "z": round(z, 1)}
        return out | self._where(end)

    def _off_target(self, target: dict, joints: dict, where: dict, aim: tuple | None) -> dict:
        """Compare where the arm ended with where it was sent. Never a plain "arrived" when it
        isn't there: a blind AI can't tell otherwise (GOTCHAS 2026-11-10)."""
        out: dict = {"short": False}
        said: list[str] = []
        joint_short = {
            j: round(v - joints[j], 1)
            for j, v in target.items()
            if j != "gripper" and j in joints and abs(v - joints[j]) > self.profile.short_deg
        }
        if aim is not None and "gripper_point_cm" in where:
            (gx, gy, gz), angle = aim
            p = where["gripper_point_cm"]
            off_cm = math.dist((gx, gy, gz), (p["x"], p["y"], p["z"]))
            out |= {
                "target_cm": {"x": round(gx, 1), "y": round(gy, 1), "z": round(gz, 1)},
                "target_tool_angle_deg": round(angle, 1),
                "off_by_cm": round(off_cm, 1),
            }
            if off_cm > self.profile.short_cm:
                out["short"] = True
                said.append(
                    f"stopped {off_cm:.1f} cm from the target ({gx:.1f}, {gy:.1f}, {gz:.1f}) cm: "
                    f"the gripper point is at ({p['x']:.1f}, {p['y']:.1f}, {p['z']:.1f}) cm, "
                    f"tool angle {where['tool_angle_deg']:.0f}° (asked {angle:.0f}°)"
                )
        if joint_short:
            out["short"] = True
            out["joints_short_deg"] = joint_short
            said.append(
                "short of the command: "
                + ", ".join(f"{j} by {abs(d):.1f}°" for j, d in joint_short.items())
            )
        if "gripper" in target and "gripper" in joints:
            want, got = self._gripper_pct(target["gripper"]), self._gripper_pct(joints["gripper"])
            if abs(want - got) > SHORT_PCT:
                out["short"] = True
                said.append(
                    f"the gripper stopped at {got:.0f} % open instead of {want:.0f} %"
                    + (" (it may be holding something)" if got > want else "")
                )
        if out["short"]:
            why = (
                ". Likely load, a joint near its limit, or something in the way. Check before "
                "gripping or moving on."
                if joint_short or out.get("off_by_cm", 0) > self.profile.short_cm
                else "."
            )
            out["message"] = "; ".join(said) + why
        return out

    # ---------- moving ----------

    async def move_joints(
        self, joints: dict[str, float], relative: bool = False, arm: str | None = None
    ) -> dict:
        self._check_arm(arm)
        self._need("move_joints")
        self._check_can_move(arm)
        if not joints:
            raise Refused("no joints given")
        unknown = set(joints) - set(self.arm.joint_names)
        if unknown:
            raise Refused(
                f"unknown joints {sorted(unknown)}; this arm has {list(self.arm.joint_names)}"
            )
        check_finite(**joints)
        current = self._joints_now()
        notes: list[str] = []
        target = {j: current[j] + v if relative else v for j, v in joints.items()}
        target = self._clip_to_limits(current, target, notes)
        target = self._limit_change(current, target, notes)
        self._check_floor(current, self._line(current, target))
        return await self._run([target], notes)

    async def gripper(self, open_pct: float, arm: str | None = None) -> dict:
        self._check_arm(arm)
        self._need("gripper")
        self._check_can_move(arm)
        check_finite(open_pct=open_pct)
        notes: list[str] = []
        pct = min(max(open_pct, 0.0), 100.0)
        if pct != open_pct:
            notes.append(f"open_pct {open_pct:g} → {pct:g} (0–100)")
        lo, hi = self._gripper_range()
        opens = self.held is not None and PREVIEW.get() is None
        if opens and pct > self._gripper_pct(self._measured()["gripper"]):  # it lets go
            self.held = None
        return await self._run([{"gripper": lo + (hi - lo) * pct / 100}], notes)

    async def go_to_pose(self, name: str, arm: str | None = None, one_move: bool = False) -> dict:
        """A named pose. `one_move`: all the way in one smooth move, without the per-call limit
        (the hub's chat only, quick job 118; the AI tools and programs keep the limit)."""
        self._check_arm(arm)
        self._need("go_to_pose")
        self._check_can_move(arm)
        if name not in self.poses:
            raise Refused(f"no pose called {name!r}; poses for this arm: {sorted(self.poses)}")
        current = self._joints_now()
        notes: list[str] = []
        pose = {j: v for j, v in self.poses[name].items() if j in current}
        target = self._clip_to_limits(current, pose, notes)
        if not one_move:
            target = self._limit_change(current, target, notes)
        self._check_floor(current, self._line(current, target))
        return await self._run([target], notes, smooth=True)

    async def move_to(
        self,
        x_cm: float,
        y_cm: float,
        z_cm: float,
        tool_angle_deg: float | None = None,
        arm: str | None = None,
    ) -> dict:
        self._check_arm(arm)
        self._need("move_to")
        self._check_can_move(arm)
        if not self.kin:
            raise Refused(f"no kinematics for the {self.arm.model} model; use move_joints")
        check_finite(x_cm=x_cm, y_cm=y_cm, z_cm=z_cm)
        if tool_angle_deg is not None:
            check_finite(tool_angle_deg=tool_angle_deg)
        if z_cm < self.limits.min_z_cm:
            raise Refused(
                f"z {z_cm:g} cm is below the {self.limits.min_z_cm:g} cm floor; nothing moved"
            )
        current = self._joints_now()
        (tx, ty, tz), angle0 = self.kin.fk(current)
        start = (tx * 100, ty * 100, tz * 100)
        goal = (x_cm, y_cm, z_cm)
        angle1 = angle0 if tool_angle_deg is None else tool_angle_deg
        d_angle = angle_diff(angle1, angle0)
        dist = math.dist(start, goal)
        notes: list[str] = []
        k = min(
            1.0,
            self.limits.max_move_cm / dist if dist > 1e-9 else 1.0,
            self.limits.max_joint_change_deg / abs(d_angle) if abs(d_angle) > 1e-9 else 1.0,
        )
        if k < 1.0:
            notes.append(
                f"went {k:.0%} of the way: at most {self.limits.max_move_cm:g} cm and "
                f"{self.limits.max_joint_change_deg:g}° of tilt per call; call again to continue"
            )
        end = tuple(s + (g - s) * k for s, g in zip(start, goal, strict=True))
        exact = can_use(self.arm)  # a new target during a move must not wait for the plan
        apart = FAST_STEPS if exact else 1.0
        steps = max(
            1,
            math.ceil(math.dist(start, end) / (LINE_STEP_CM * apart)),
            math.ceil(abs(d_angle * k) / (5 * apart)),
        )
        bounds = {
            j: JointLimit(lo, hi)
            for j, (lo, hi) in soft_bounds(self.arm.limits, current, LIMIT_MARGIN_DEG).items()
        }
        path, seed = [], dict(current)

        def solve(f: float) -> tuple[dict, tuple]:
            p_cm = tuple(s + (e - s) * f for s, e in zip(start, end, strict=True))
            a = angle0 + d_angle * k * f
            at = tuple(v / 100 for v in p_cm)
            fast = {"exact": True, "damping": FAST_DAMPING} if exact else {}
            q = solve_ik(self.kin, seed, at, a, bounds, iterations=80, **fast)
            (rx, ry, rz), ra = self.kin.fk(q)
            miss = math.dist(p_cm, (rx * 100, ry * 100, rz * 100))
            if miss > REACH_TOLERANCE_CM or abs(angle_diff(ra, a)) > ANGLE_TOLERANCE_DEG:
                on_the_way = "" if k == 1.0 and f == 1.0 else f" (on the way to {goal} cm)"
                raise Refused(
                    f"can't reach ({p_cm[0]:.1f}, {p_cm[1]:.1f}, {p_cm[2]:.1f}) cm with tool angle "
                    f"{a:.0f}°{on_the_way}: the closest the arm gets is ({rx * 100:.1f}, "
                    f"{ry * 100:.1f}, {rz * 100:.1f}) cm at {ra:.0f}°. Nothing moved. Try a nearer "
                    "point or another tool angle."
                )
            return q, max(abs(q[j] - seed[j]) for j in IK_JOINTS)

        for i in range(1, steps + 1):
            q, jump = solve(i / steps)
            if jump > MAX_WAYPOINT_JUMP_DEG * apart:
                raise Refused(
                    "that path needs a sudden big joint swing (the arm would flip); nothing "
                    "moved. Try another tool angle or a nearer point."
                )
            n = math.ceil(jump / (SUBSTEP_DEG * apart))
            for sub in range(1, n):  # extra waypoints on the line, solved from the previous one
                q_sub, _ = solve((i - 1 + sub / n) / steps)
                path.append({j: q_sub[j] for j in IK_JOINTS})
                seed = q_sub
            if n > 1:
                q, _ = solve(i / steps)
            path.append({j: q[j] for j in IK_JOINTS})
            seed = q
        self._check_floor(current, [current | wp for wp in path])
        aim = (end, angle0 + d_angle * k)
        if PREVIEW.get() is None:
            self.last_target = aim
        return await self._run(path, notes, aim=aim)

    def gesture_path(self, name: str) -> tuple[list[dict], list[str]]:
        """A fixed move's waypoints (gestures.yaml): the start pose, each step, the start pose
        again; clipped to the soft limits and checked against the floor all the way, like a
        move tool's. Raises Refused (nothing moved) when the arm can't move or it would go below
        the floor. Not limited per call like an AI tool's move: no AI chooses it."""
        self._check_can_move(None)
        gesture = self.gestures.get(name)
        if gesture is None:
            raise Refused(f"no {name} for the {self.arm.model} model (gestures.yaml)")
        if gesture["from"] not in self.poses:
            raise Refused(f"{name} starts from {gesture['from']!r}, which isn't in poses.yaml")
        current = self.arm.read_joints()
        base = {j: v for j, v in self.poses[gesture["from"]].items() if j in current}
        points = [
            base,
            *(
                {**base, **{j: base[j] + d for j, d in step.items() if j in base}}
                for step in gesture["steps"]
            ),
            base,
        ]
        notes: list[str] = []
        path = [self._clip_to_limits(current, p, notes) for p in points]
        prev = current
        for wp in path:
            self._check_floor(current, self._line(prev, prev | wp))
            prev = prev | wp
        return path, sorted(set(notes))

    async def wave(self, arm: str | None = None) -> dict:
        """The wave (quick job 35): gestures.yaml's fixed poses around `ready`, at the arm's
        speed. Each swing starts and ends gently, like a pendulum (issue #455; before, it turned
        back at once at each end). Logged like a tool call. The hub's assistant may start it in
        visitor mode; it never chooses the motion, and it isn't one of the MCP tools."""
        self._check_arm(arm)
        path, notes = self.gesture_path("wave")
        return await self._run(path, notes, pendulum=True)

    async def stop(self, arm: str | None = None) -> dict:
        """Always allowed: freeze this arm now, whoever has control. Also ends LeRobot Control, the
        trained policy and LeLab's movement when they move this arm (issue #651): "warning" says
        what that does. It sets no mark: the arm's own requests end, and the next one may move."""
        self.loop.stop()
        warning = self.end_programs(self.arm.name)
        return self._stop_result() | ({"warning": warning} if warning else {})

    def _stop_result(self) -> dict:
        if self._disconnected():
            return {"result": "stopped", "problem": self._disconnected()}
        if self.loop.stop_failed:
            return {
                "result": "stop_not_confirmed",
                "problem": "the stop command failed, so the arm may still move. Call stop again, "
                "and tell the user.",
            }
        return {"result": "stopped"} | self._where()

    # ---------- a move, checked first ----------

    async def preview_move(self, moves: list[dict], arm: str | None = None) -> dict:
        """Check a move or a path of moves with the move tools' own checks, and move nothing.
        `moves`: [{"tool": "move_to", "x_cm": .., ...}, ...]; each is planned from where the one
        before would end. Stops at the first refusal (the moves after it depend on it)."""
        self._check_arm(arm)
        if not isinstance(moves, list) or not moves:
            raise Refused('moves must be a list like [{"tool": "move_to", "x_cm": 20, ...}]')
        if len(moves) > PREVIEW_MAX:
            raise Refused(f"at most {PREVIEW_MAX} moves in one preview")
        if self._disconnected():
            raise Refused(self._disconnected())
        sim = {"joints": self.arm.read_joints(), "now": None}
        token = PREVIEW.set(sim)
        out: list[dict] = []
        result = "ok"
        try:
            for i, move in enumerate(moves, 1):
                if not isinstance(move, dict) or move.get("tool") not in MOVE_TOOLS:
                    raise Refused(f"move {i}: give its tool, one of {', '.join(MOVE_TOOLS)}")
                args = {k: v for k, v in move.items() if k not in ("tool", "arm")}
                try:
                    r = await getattr(self, move["tool"])(**args)
                except Refused as e:
                    out.append(
                        {"move": i, "tool": move["tool"], "result": "refused", "why": str(e)}
                    )
                    result = "refused"
                    break
                except TypeError as e:  # a wrong argument's name
                    raise Refused(f"move {i} ({move['tool']}): {e}") from None
                if r.get("clipped") and result == "ok":
                    result = "clipped"
                out.append({"move": i, "tool": move["tool"]} | r)
        finally:
            PREVIEW.reset(token)
        if len(out) < len(moves):
            out.append({"not_checked": f"moves {len(out) + 1} to {len(moves)}: after a refusal"})
        return {
            "result": result,
            "moves": out,
            "can_move_now": sim["now"] is None,
            "now": sim["now"] or "the arm can move now",
            "note": "Nothing moved. Planned as commanded: a real move can stop short (load, sag).",
        }

    # ---------- every call, logged ----------

    async def call(self, tool: str, **args) -> dict:
        """Run a tool by name and log it. Refusals raise `Refused` after logging. A move tool
        takes a picture from each of the robot's cameras before and after (in the log)."""
        if PREVIEW.get() is not None:  # a preview's own steps (pick_at): no log, no pictures
            return await getattr(self, tool)(**args)
        moves = tool in MOVE_TOOLS or tool == SEARCH
        with self.request():
            self.moving += moves
            token = None
            if moves and MOVE_CALL.get() is None:
                token = MOVE_CALL.set((next(self._numbers), tool))
            try:
                with self._claim() if moves or tool == "wave" else contextlib.nullcontext():
                    return await self._call(tool, args)
            except AnotherArmMoves as e:  # raised by the claim: nothing began
                why = f"{e}; wait for it to finish"
                self.calls.write(tool, args, "refused", why)
                raise Refused(why) from None
            finally:
                self.moving -= moves
                if token is not None:
                    MOVE_CALL.reset(token)

    async def _pictures(self) -> dict[str, bytes] | None:
        """A picture from each of the robot's cameras; None when it has none."""
        cameras = self.cameras()
        return await self.take_pictures(cameras) if cameras else None

    async def _call(self, tool: str, args: dict) -> dict:
        pictures: dict = {}
        result: dict = {}
        moves = tool in MOVE_TOOLS or tool == SEARCH
        before = None
        if moves and not IN_MOVE.get():
            before = asyncio.create_task(self._pictures())
            if not self.loop.goal_active:  # a new target for a moving arm must not wait for them
                await before
        token = IN_MOVE.set(True) if before else None
        try:
            result = await getattr(self, tool)(**args)
        except Refused as e:
            goal = self.loop.executor.goal if self.loop.executor else None
            if goal is not None and goal.mover == which_ai():
                e = Refused(f"{str(e).rstrip('.')}. The arm goes on to your last target")
            self.calls.write(tool, args, "refused", str(e))
            raise e from None
        except asyncio.CancelledError:  # a STOP cut it off, or the AI tool went away
            self.calls.write(tool, args, "stopped", "The call ended before its result.")
            raise
        except Exception as e:
            self.calls.write(tool, args, "error", repr(e))
            raise
        finally:
            if token is not None:
                IN_MOVE.reset(token)
            if before is not None and not (result and result.get("result") != "replaced"):
                before.cancel()  # refused, or replaced: that one returns at once
        if before is not None and result.get("result") != "replaced" and await before is not None:
            after = await self._pictures() or {}
            pictures = {
                "before": self.calls.save_pictures("before", await before),
                "after": self.calls.save_pictures("after", after),
            }
            result = result | {
                "pictures": {
                    when: [self.calls.picture_path(n) for n in names.values()]
                    for when, names in pictures.items()
                }
            }
        if moves and self.stopped() and result.get("result") not in ENDED:
            # STOP after the move, while it settled or its pictures were taken
            notes = [*result.get("clipped", []), f"the move ended, then {self._stopped_note()}"]
            result = result | {"result": "stopped", "clipped": notes}
        if tool != "stop" and result.get("result") == "stopped" and (why := self._why_ended()):
            result = result | {"message": f"{result.get('message', '')} {why}".strip()}
        outcome = (
            "stopped"
            if result.get("result") == "stopped" and tool != "stop"
            else "error"
            if result.get("result") == "stop_not_confirmed"
            else "short"
            if result.get("result") == "stopped_short"
            else "replaced"
            if result.get("result") == "replaced"
            else "clipped"
            if result.get("clipped")
            else "ok"
        )
        logged = dict(result)
        for key in ("image_png", "image_jpeg"):
            if key in logged:
                logged[key] = f"{len(logged[key])} bytes"
        logged.pop("pictures", None)  # the entry's own "pictures" names them
        self.calls.write(tool, args, outcome, logged, pictures)
        return result
